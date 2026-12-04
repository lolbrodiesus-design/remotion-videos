#!/usr/bin/env python3
"""Generate a voiceover on a GitHub runner through the FULL Voicebox backend.

Mirrors the local driver (gen_mimic_shed_local.py) exactly so the output is
as close to the local run as possible:
  - same backend code (Voicebox v0.6.1), same Qwen3-TTS 1.7B engine
  - same cloned voice: profile "Sharjah Narrator" recreated here from the
    same reference audio + transcript that live in voiceovers/voice/
  - same single POST /generate call for the whole script, same defaults
    (no max_chunk_chars override, no seed) -- whatever Voicebox does
    internally on the VM, it does the same here.

Stdlib only. Usage:
  python3 voicebox_generate.py --script voiceovers/scripts/mimic-and-shed.txt \
      --ref voiceovers/voice/sharjah_ref.mp3 \
      --ref-text voiceovers/voice/ref_text.txt \
      --out voiceovers/output/mimic-and-shed-voicebox.wav [--model 1.7B]
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:17493"
PROFILE_NAME = "Sharjah Narrator"


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)


def api(method, path, payload=None, timeout=120):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def api_file(method, path, fields, fname, fbytes, timeout=300):
    boundary = "----voicebox-boundary"
    body = b""
    for name, value in fields:
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        body += f"{value}\r\n".encode()
    body += f"--{boundary}\r\n".encode()
    body += (f'Content-Disposition: form-data; name="file"; filename="{fname}"\r\n'
             "Content-Type: application/octet-stream\r\n\r\n").encode()
    body += fbytes + b"\r\n" + f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        BASE + path, data=body, method=method,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def wait_health(timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            h = api("GET", "/health", timeout=10)
            if h.get("status") == "healthy":
                log("backend healthy")
                return True
        except Exception:
            pass
        time.sleep(5)
    raise RuntimeError("backend did not become healthy")


def get_or_create_profile(ref_path, ref_text):
    profiles = api("GET", "/profiles")
    for p in profiles:
        if p.get("name") == PROFILE_NAME:
            log(f"reusing profile '{PROFILE_NAME}' ({p['id']})")
            return p["id"]
    p = api("POST", "/profiles", {"name": PROFILE_NAME, "language": "en",
                                  "voice_type": "cloned",
                                  "default_engine": "qwen"})
    pid = p["id"]
    log(f"created profile '{PROFILE_NAME}' ({pid})")
    samples = api("GET", f"/profiles/{pid}/samples")
    if not samples:
        with open(ref_path, "rb") as f:
            data = f.read()
        api_file("POST", f"/profiles/{pid}/samples",
                 [("reference_text", ref_text)],
                 os.path.basename(ref_path), data)
        log(f"reference sample uploaded ({len(data) / 1024:.0f} KB)")
    return pid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--ref-text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="1.7B")
    args = ap.parse_args()

    if os.path.exists(args.out) and os.path.getsize(args.out) > 10000:
        log(f"already done: {args.out} exists, exiting")
        return 0

    text = open(args.script).read().strip()
    ref_text = open(args.ref_text).read().strip()
    log(f"script: {len(text.split())} words, {len(text)} chars, one full call")
    log(f"reference text: {ref_text[:60]}...")

    wait_health()
    profile_id = get_or_create_profile(args.ref, ref_text)

    log(f"loading Qwen {args.model}...")
    try:
        r = api("POST", "/models/load",
                {"model_name": f"qwen-tts-{args.model}"}, timeout=900)
        log(f"model load response: {str(r)[:300]}")
    except Exception as e:
        log(f"model load failed: {e!r}")
        return 1

    for attempt in range(1, 4):
        try:
            t0 = time.time()
            gen = api("POST", "/generate",
                      {"profile_id": profile_id, "text": text,
                       "language": "en", "engine": "qwen",
                       "model_size": args.model}, timeout=300)
            gid = gen["id"]
            log(f"started generation {gid} attempt {attempt}")
            while True:
                time.sleep(60)
                h = api("GET", f"/history/{gid}")
                st = h.get("status")
                if st == "completed":
                    req = urllib.request.Request(BASE + f"/audio/{gid}")
                    with urllib.request.urlopen(req, timeout=300) as r:
                        body = r.read()
                    os.makedirs(os.path.dirname(args.out), exist_ok=True)
                    with open(args.out, "wb") as f:
                        f.write(body)
                    log(f"DONE {h.get('duration')}s audio in "
                        f"{time.time() - t0:.0f}s wall -> {args.out} "
                        f"({len(body)} bytes)")
                    return 0
                if st in ("failed", "error") or h.get("error"):
                    log(f"FAILED status={st} error={h.get('error')}")
                    break
                log(f"still generating ({time.time() - t0:.0f}s elapsed)")
        except Exception as e:
            log(f"exception: {e!r}")
            time.sleep(30)
    log("GAVE UP after 3 attempts")
    return 1


if __name__ == "__main__":
    sys.exit(main())
