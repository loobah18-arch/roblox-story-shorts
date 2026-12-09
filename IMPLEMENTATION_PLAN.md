# Implementation Plan

## Goal

Build a fully automated 3D Roblox R6 story YouTube Shorts generator that can be triggered from an Android phone, rendered in GitHub Actions, and verified with real artifacts.

## Constraints

- No local Blender dependency on phone.
- No mandatory paid APIs.
- Original content only (no copyrighted scripts/assets).
- Every reported success must be backed by real command output/artifacts.

## Pipeline stages

1. **Story generation + narrative gate** (`src/story_generator.py`, `src/narrative.py`)
   - Input: topic, target duration, seed, optional explicit archetype.
   - Providers: Groq (optional) -> Pollinations (optional) -> deterministic templates.
   - Canonical 12 archetypes with deterministic rotation; topic relevance wins over
     rotation, explicit selection wins over both.
   - Duration-aware spoken-word budget (WPM + pause reserve) separates narration
     time from total video time.
   - Narrative contract: premise, protagonist, objective, obstacle, stakes,
     resolution, causal events, foreshadowed twist, scene purpose/decision/consequence.
   - Output: a `Story` (Pydantic schema 1.1) that passes `validate_narrative()`.
     Provider stories that fail are rejected and the deterministic template is used.
   - Reproducible sample evidence: `docs/PHASE_B_SAMPLES.md`.

2. **Face textures** (`src/face_generator.py`)
   - Pillow renders 512x512 crisp expression PNGs per character.
   - No Blender image generation dependency.

3. **Voice + timing** (`src/voice_and_timing.py`)
   - Edge TTS with `boundary="WordBoundary"` for real word timestamps.
   - Fallbacks: Piper, espeak-ng, silent scratch (silent is QC-fail for final).
   - Retimes scenes to actual audio duration.

4. **Subtitles** (`src/subtitle_generator.py`)
   - ASS captions from word timings.
   - 1–2 words, uppercase, outline/shadow, keyword gold highlight, mobile-safe margin.

5. **Audio** (`src/sfx_generator.py`, `src/assemble_video.py`)
   - Original NumPy SFX + procedural music bed.
   - Mix with ducking and loudness normalization.

6. **3D render** (`blender/*.py`)
   - Procedural R6 block characters and modular environments.
   - Deterministic actions/camera/face swaps keyed by scene timings.
   - Headless Cycles CPU default.

7. **Assembly** (`src/assemble_video.py`)
   - FFmpeg burns ASS subtitles, muxes AAC audio, outputs H.264 MP4 faststart.
   - Generates `cover.png`.

8. **Quality control** (`src/quality_control.py`)
   - ffprobe format checks.
   - blackdetect / freezedetect / silencedetect / volumedetect.
   - Writes `quality_report.json`.

## Verification strategy

- Unit tests for schema, narrative contract, rotation, duration budget, faces,
  SFX/music, subtitles.
- Five fixed-seed sample stories evaluated in Phase B (`docs/PHASE_B_SAMPLES.md`).
- Local dry-run (`--dry-run`) for non-Blender stages on phone.
- GitHub Actions preview run (30s) for real render.
- Final run (50–60s) only after preview artifact/QC passes.
- Report only observed ffprobe/QC/Actions results.
