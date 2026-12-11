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

2. **Storyboard intelligence** (`src/storyboard.py`, `src/storyboard_models.py`)
   - Convert the validated story into a visual plan with coordinates, blocking,
     typed actions, prop continuity, environment events, camera intent and
     twist-clue visuals.
   - Curated template hints cover all built-in stories; provider stories use a
     narration/lexicon fallback.
   - Hard gate rejects missing coverage, invalid references, teleportation,
     contradictory environment states, unannounced props and missing clue
     visuals.
   - Persist `storyboard.json`; later phases consume it. The current renderer is
     unchanged until Phase D.
   - Reproducible sample evidence: `docs/PHASE_C_SAMPLES.md`.

3. **Production planning** (`src/production.py`)
   - Voice-first shot plan from real word timings + storyboard: per-shot
     narration, timing, blocking, action, expression, props, camera,
     environment events, caption range.
   - Character manifest (stable identity/hash), normalised voice timing,
     audio timeline (music moods per beat + visible-action SFX + pauses).
   - Blender consumes storyboard/shot-plan/manifest directly (acting,
     camera, props, light/door events); legacy paths are fallback only.
   - Pre-render contact-sheet gate (`src/visual_qc.py`): stills → sheet →
     pixel QC → bounded camera-distance repair retries before full render.
   - Evidence: `docs/PRODUCTION_PIPELINE.md` (gate rejection + comparable
     baseline-vs-new renders, runs 48474784893/48475228033/48478781612).

4. **Face textures** (`src/face_generator.py`)
   - Pillow renders 512x512 crisp expression PNGs per character.
   - No Blender image generation dependency.

5. **Voice + timing** (`src/voice_and_timing.py`)
   - Edge TTS with `boundary="WordBoundary"` for real word timestamps.
   - Fallbacks: Piper, espeak-ng, silent scratch (silent is QC-fail for final).
   - Retimes scenes to actual audio duration.

6. **Subtitles** (`src/subtitle_generator.py`)
   - ASS captions from word timings.
   - 1–2 words, uppercase, outline/shadow, keyword gold highlight, mobile-safe margin.

7. **Audio** (`src/sfx_generator.py`, `src/assemble_video.py`)
   - Original NumPy SFX + procedural music bed.
   - Mix with ducking and loudness normalization.

8. **3D render** (`blender/*.py`)
   - Procedural R6 block characters and modular environments.
   - Deterministic actions/camera/face swaps keyed by scene timings.
   - Headless Cycles CPU default.

9. **Assembly** (`src/assemble_video.py`)
   - FFmpeg burns ASS subtitles, muxes AAC audio, outputs H.264 MP4 faststart.
   - Generates `cover.png`.

10. **Quality control** (`src/quality_control.py`)
   - ffprobe format checks.
   - blackdetect / freezedetect / silencedetect / volumedetect.
   - Writes `quality_report.json`.

## Verification strategy

- Unit tests for schema, narrative contract, storyboard planning/validation,
  rotation, duration budget, faces, SFX/music, subtitles.
- Five fixed-seed sample stories evaluated in Phase B (`docs/PHASE_B_SAMPLES.md`).
- Five fixed-seed sample storyboards evaluated in Phase C
  (`docs/PHASE_C_SAMPLES.md`).
- Local dry-run (`--dry-run`) for non-Blender stages on phone.
- GitHub Actions preview run (30s) for real render.
- Phase C preview run 48266533506 (60s target, seed 104) produced a verified
  50.933s preview MP4 and QC pass (technical only at the time).
- Phase D comparable runs: gate rejection 48474784893, first pass
  48475228033, insert-repaired final 48478781612 — extreme close-ups
  10/14 (baseline, re-measured) → 3/14, props now visible, categorised QC pass.
- Final run (50–60s, 720x1280/24fps) executed in Phase E: run 48711494510
  succeeded at true 720×1280@24 (gate 0/14 extreme, categorised QC pass,
  motion present in all shots); see `docs/PHASE_E_REPORT.md`.
- YouTube upload only with mirrored `CLIENT_ID`/`CLIENT_SECRET` secrets +
  explicit upload input (default remains `none`).
- Report only observed ffprobe/QC/Actions results.
