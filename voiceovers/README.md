# Bulk voiceovers (GitHub Actions)

One runner = one full video voiceover, generated in **one model call, no
chunks** — the voice stays consistent from the first word to the last.
Parallelism is across scripts: every video's voiceover runs on its own
runner at the same time.

## Layout

- `generate.py` — slim generator. Loads Qwen3-TTS 1.7B Base (bf16, CPU),
  builds the voice-clone prompt once from the reference clip, then makes a
  single `generate_voice_clone()` call with the whole script.
- `scripts/*.txt` — one plain-text script per video. The filename (without
  `.txt`) is the slug used by the workflow, e.g. `jinn-possessed-killer`.
- `voice/ref_text.txt` — exact transcript of the reference clip.
- `voice/sharjah_ref.mp3` — the 27.7s reference narration clip. **Not in
  this push (binary): upload it via the GitHub website** into
  `voiceovers/voice/` (same name). This repo is public, so anyone can
  download it — say the word if the voice should move to a private repo.
- `workflow-voiceover.yml` — the workflow file. **Also via the website:**
  the Muse GitHub App cannot write `.github/workflows/`. Add it as
  `.github/workflows/voiceover.yml`.

## Run it

Actions tab → "Voiceover (bulk)" → Run workflow.
- `scripts`: `all`, or comma-separated slugs (`night-witches, ghost-army`).
- `model`: `1.7B` (highest quality, default) or `0.6B`.

Each finished WAV comes back as an artifact named
`voiceover-<slug>` on the workflow run (30-day retention).

## Numbers (measured / verified Dec 2026)

- This VM: Qwen 1.7B on CPU runs ~20x real time (a 9-min voiceover ≈ 3h).
- Public-repo runner: 4 vCPU / 16 GB RAM, free with unlimited minutes,
  up to 20 concurrent jobs, 6h max per job. Expect roughly 1.5–3h per
  full voiceover, all finishing in the same window.
- First run downloads the ~4.3 GB model; later runs reuse the cache.
- The Jinn voiceover made here (7:23, 1,423 words) is the reference for
  what one runner should produce: same model, same voice, one call.
