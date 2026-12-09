# Project Status

## Current state (2026-12-09)

**Repository:** `https://github.com/loobah18-arch/roblox-story-shorts` (public, `main`)

### Implemented

- Repo created and cloned locally.
- Python pipeline modules:
  - `src/models.py` — Pydantic v1 story schema/validation, including the Phase B narrative contract (`NarrativeEvent`, `Twist`, scene purpose/decision/consequence).
  - `src/narrative.py` — Phase B narrative engine: canonical archetypes/aliases, duration budgets, deterministic rotation, causal/foreshadowing validation gate.
  - `src/story_templates.py` — 13 original deterministic templates covering the 12 required archetypes, each with a narrative contract.
  - `src/story_generator.py` — Groq -> Pollinations -> template fallback; auto direction (actions/camera/SFX/timing); budget-aware prompt and narrative-gate rejection with template fallback.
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
- Tests: `tests/` (schema, narrative, faces, SFX/music, subtitles).
- Assets: `assets/fonts/Bangers-Regular.ttf` + OFL license.

### Verified locally (phone)

- `python3 -m py_compile` on pipeline/blender/tests: pass.
- `pytest -q`: 42 passed (Phase B).
- Face generation: 9 expressions x 3 characters produced (512x512 PNG).
- SFX/music: 8 SFX + music WAVs generated (44.1kHz stereo, valid durations).
- Edge TTS: real word-boundary timings verified (100% verified ratio on dry-run).
- Subtitle generation: 0 overlaps, bundled Bangers detected, keyword highlighting present.
- FFmpeg assembly smoke test (synthetic labeled frames + real Edge audio/subtitles): produced playable MP4 (`480x854`, `h264`, `aac`, `4.0s`) verified by ffprobe. **Not a 3D Blender render.**
- Dry-run (`--dry-run --no-allow-network`, preview 30s): completed end-to-end through story/faces/voice/subtitles/audio; manifest written.

### GitHub Actions verification (real)

- Preview run **48246517034** (`preview`, 30s, topic “The Boy Who Broke the World's Rule”): **SUCCESS**.
  - URL: https://github.com/loobah18-arch/roblox-story-shorts/actions/runs/48246517034
  - Artifact downloaded to `build/downloaded_48246517034/roblox-short-preview-3/`.
  - `output/final_short.mp4` verified by ffprobe: `h264`, `480x854`, `15 fps`, `aac`, `48000 Hz`, `2 ch`, `34.988s`, `7,628,061 bytes`.
  - `output/quality_report.json`: `passed=true`, 0 issues, 0 warnings; no black/freeze/silence intervals; mean volume `-17.9 dB`, max `-1.4 dB`.
  - Duration was 34.988s for a 30s preview target (voice retiming produced a longer story than target).
- Earlier runs 48242231583 and 48242717689 failed before producing a video; both failures were fixed and pushed (`81d1e1f`, `3cc07dc`).

### Phase A quality audit (2026-12-09)

- Full audit written to [`docs/AUDIT_PHASE_A.md`](docs/AUDIT_PHASE_A.md).
- Baseline measurements: 133 narration words, 5 scenes, 8 camera shots, 69 captions,
  ~236 wpm preview delivery, 34.988s output for a 30s target.
- Measured caption readability risk: 32/69 captions under 0.35s, median 28.4 chars/s.
- Measured audio: -14.8 LUFS integrated, -1.4 dBFS true peak, only 3.0 LU loudness range.
- Ranked gaps: story-to-visual mismatch, thin narrative engine, limited acting vocabulary,
  template-driven cinematography, and permissive finish/QC.

### Phase B narrative engine (2026-12-09)

- New data contract (`schema_version` 1.1): premise, protagonist, objective,
  obstacle, stakes, resolution, twist with clues, causal events, and per-scene
  purpose/decision/consequence. Legacy 1.0 stories still load.
- New `src/narrative.py`: canonical 12-archetype set, legacy aliases, deterministic
  rotation, duration-aware narration budgets, and a hard narrative gate.
- Generation now rejects provider stories that fail the gate and falls back to a
  deterministic template. Prompting uses the spoken-word budget so TTS is not
  rushed.
- Templates now carry complete narrative contracts. Added an original
  `secret_identity` template, bringing the set to 13 templates for 12 archetypes.
- Fixed two pre-existing templates whose twist clue was planted in the same scene
  as the reveal (`bedroom_door`, `never_say_no`).
- Reproducible samples: [`docs/PHASE_B_SAMPLES.md`](docs/PHASE_B_SAMPLES.md) and
  [`docs/PHASE_B_SAMPLES.json`](docs/PHASE_B_SAMPLES.json).
- Full report: [`docs/PHASE_B_REPORT.md`](docs/PHASE_B_REPORT.md).
- Phase B did not modify Blender, camera, renderer, audio or subtitle code and
  did not start Phase C.

### Not yet verified

- **Final 50-60s production render** at 720x1280/24fps. The preview render is verified; the final run has not been executed yet.
- The Phase A findings have not yet been fixed; Phases B–J are the implementation plan.
- Phase B stories are validated as data, not visually verified. No new video was rendered for Phase B.

### Known limitations / risks

- On 30s preview with long template narration, retimed duration can exceed 30s (template trimmed; AI provider output may still be longer). QC currently compares to actual produced duration.
- Cycles CPU rendering on GitHub runners can be slow for 50-60s/24fps; preview mode is the safe first test.
- Edge TTS requires network; offline fallback exists but word timings become estimated.
- Reference video media could not be downloaded in this environment; only metadata/known style brief used.
- Phase B did not touch `src/sfx_generator.MUSIC_FOR_ARCHETYPE`; the canonical
  `comedy`, `emotional_story` and `secret_identity` names currently use the generic
  `marimba` music fallback until a later audio phase maps them explicitly.
