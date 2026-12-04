#!/usr/bin/env python3
"""Generate ONE full voiceover in ONE model call with the cloned voice.

No chunking: the whole script goes to Qwen3-TTS 1.7B Base in a single
generate_voice_clone() call, so the voice stays consistent from the first
word to the last. One runner = one complete script = one finished WAV.

Usage (run from the repo root):
    python voiceovers/generate.py \
        --script voiceovers/scripts/jinn-possessed-killer.txt \
        --ref-audio voiceovers/voice/sharjah_ref.mp3 \
        --ref-text voiceovers/voice/ref_text.txt \
        --out out/jinn-possessed-killer.wav \
        [--model 1.7B]

Requirements: pip install qwen-tts (pulls torch, transformers, soundfile).
On CPU runners install the CPU torch wheel first:
    pip install torch --index-url https://download.pytorch.org/whl/cpu
    pip install qwen-tts
Model weights (~4.3 GB) download from HuggingFace on first run and are cached
in ~/.cache/huggingface — cache that directory between runs.
"""

import argparse
import os
import sys
import time

import soundfile as sf
import torch


def main() -> int:
    ap = argparse.ArgumentParser(description="Single-call cloned-voice voiceover")
    ap.add_argument("--script", required=True, help="Plain-text script file (whole script, one file)")
    ap.add_argument("--ref-audio", required=True, help="Reference voice clip (mp3/wav)")
    ap.add_argument("--ref-text", required=True, help="Exact transcript of the reference clip")
    ap.add_argument("--out", required=True, help="Output WAV path")
    ap.add_argument("--model", default="1.7B", choices=["1.7B", "0.6B"],
                    help="Qwen3-TTS Base size (default 1.7B, highest quality)")
    ap.add_argument("--language", default="English")
    args = ap.parse_args()

    torch.set_num_threads(os.cpu_count() or 4)

    with open(args.script, encoding="utf-8") as f:
        text = f.read().strip()
    with open(args.ref_text, encoding="utf-8") as f:
        ref_text = f.read().strip()
    if not text:
        print("ERROR: script file is empty", file=sys.stderr)
        return 2
    print(f"script: {args.script} ({len(text)} chars, {len(text.split())} words)")
    print(f"ref audio: {args.ref_audio}")
    print(f"model: Qwen/Qwen3-TTS-12Hz-{args.model}-Base (bf16, CPU)")

    from qwen_tts import Qwen3TTSModel

    t0 = time.time()
    model = Qwen3TTSModel.from_pretrained(
        f"Qwen/Qwen3-TTS-12Hz-{args.model}-Base",
        device_map="cpu",
        dtype=torch.bfloat16,
    )
    print(f"model loaded in {time.time() - t0:.0f}s")

    # Build the voice-clone prompt ONCE from the reference clip. The same
    # prompt conditions the whole generation, which is what keeps one long
    # voiceover consistent instead of drifting between chunks.
    prompt = model.create_voice_clone_prompt(
        ref_audio=args.ref_audio,
        ref_text=ref_text,
        x_vector_only_mode=False,
    )
    print("voice-clone prompt built")

    t1 = time.time()
    # max_new_tokens is deliberately high: one call has to cover the whole
    # script (a ~7 min voiceover is tens of thousands of speech tokens).
    # Generation still stops at the model's end-of-speech token.
    wavs, sr = model.generate_voice_clone(
        text=text,
        language=args.language,
        voice_clone_prompt=prompt,
        max_new_tokens=150000,
    )
    print(f"generated in {time.time() - t1:.0f}s wall")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    sf.write(args.out, wavs[0], sr)
    info = sf.info(args.out)
    print(f"WROTE {args.out}: {info.duration:.2f}s, {sr} Hz, "
          f"{os.path.getsize(args.out) / 1e6:.1f} MB")
    if info.duration < 10:
        print("ERROR: output suspiciously short, failing the job", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
