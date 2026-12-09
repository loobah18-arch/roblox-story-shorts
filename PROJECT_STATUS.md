# Project Status

## Current state (2026-12-09)

**Repository:** `https://github.com/loobah18-arch/roblox-story-shorts` (public, `main`)

### Implemented

- Repo created and cloned locally.
- Python pipeline modules:
  - `src/models.py` — Pydantic v1 story schema/validation.
  - `src/story_templates.py` — 12 original deterministic templates covering required archetypes.
  - `src/story_generator.py` — Groq -> Pollinations -> template fallback; auto direction (actions/camera/SFX/timing).
  - `src/face_generator.py` — procedural 512x512 Pillow face textures (9 expressions).
  - `src/voice_and_timing.py` — Edge TTS with real WordBoundary timestamps, espeak/Piper fallbacks, scene retiming.
  - `src/subtitle_generator.py` — ASS subtitles (1-2 words, keyword highlight, safe margins).
  - `src/sfx_generator.py` — original NumPy SFX + procedural music.
  - `src/assemble_video.py` — audio mix/ducking, FFmpeg subtitle burn-in, cover generation.
  - `src/quality_control.py` — ffprobe + black/freeze/silence/volume checks.
  - `src/multimodal_analysis.py` — honest reference metadata/brief scaffold.
- Blender headless renderer (`blender/`): procedural R6 character rig, modular environments, animation, camera direction, scene builder.
- Entrypoint: `run_pipeline.py` (stages + manifest + dry-run).
- GitHub Actions workflow: `.github/workflows/generate-roblox-short.yml` (manual dispatch, artifact upload).
- OpenCode skill: `.opencode/skills/roblox-story/SKILL.md` and command `.opencode/command/roblox-story.md`.
- Tests: `tests/` (schema, faces, SFX/music, subtitles).
- Assets: `assets/fonts/Bangers-Regular.ttf` + OFL license.

### Verified locally (phone)

- `python3 -m py_compile` on pipeline/blender/tests: pass.
- `pytest -q`: 5 passed.
- Face generation: 9 expressions x 3 characters produced (512x512 PNG).
- SFX/music: 8 SFX + music WAVs generated (44.1kHz stereo, valid durations).
- Edge TTS: real word-boundary timings verified (100% verified ratio on dry-run).
- Subtitle generation: 0 overlaps, bundled Bangers detected, keyword highlighting present.
- FFmpeg assembly smoke test (synthetic labeled frames + real Edge audio/subtitles): produced playable MP4 (`480x854`, `h264`, `aac`, `4.0s`) verified by ffprobe. **Not a 3D Blender render.**
- Dry-run (`--dry-run --no-allow-network`, preview 30s): completed end-to-end through story/faces/voice/subtitles/audio; manifest written.

### Not yet verified

- **Actual Blender 3D render** (Blender not installed on phone).
- **GitHub Actions end-to-end render** (must be triggered and observed).
- Final 50-60s quality video.

### Known limitations / risks

- On 30s preview with long template narration, retimed duration can exceed 30s (template trimmed; AI provider output may still be longer). QC currently compares to actual produced duration.
- Cycles CPU rendering on GitHub runners can be slow for 50-60s/24fps; preview mode is the safe first test.
- Edge TTS requires network; offline fallback exists but word timings become estimated.
- Reference video media could not be downloaded in this environment; only metadata/known style brief used.
