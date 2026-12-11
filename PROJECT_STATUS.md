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
  - `src/storyboard_models.py` — Phase C storyboard contract: stage coordinates, blocking, typed actions, props/state changes, environment events, camera intent, scene objectives and twist-clue visuals.
  - `src/storyboard.py` — deterministic storyboard planner and validation gate with bounded hints -> generic -> minimal retries.
  - `src/storyboard_hints.py` — curated props, environment events and clue visuals for all 13 built-in templates.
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
- Tests: `tests/` (schema, narrative, storyboard, faces, SFX/music, subtitles).
- Assets: `assets/fonts/Bangers-Regular.ttf` + OFL license.

### Verified locally (phone)

- `python3 -m py_compile` on pipeline/blender/tests: pass.
- `pytest -q`: 90 passed (42 pre-existing + 48 Phase C storyboard tests).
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

### Phase C storyboard intelligence (2026-12-09)

- New `schema_version` 1.0 storyboard contract in `src/storyboard_models.py`
  (stage metres, bounded positions, layers, facing, blocking, actions, props,
  environment events, camera intent, objectives, twist visuals).
- New deterministic planner and gate in `src/storyboard.py`. It retries curated
  hints -> generic extraction -> minimal required plan, and rejects missing
  objectives/protagonist/actors, invalid references, out-of-bounds positions,
  missing action targets, missing event coverage, broken prop continuity,
  teleportation, contradictory environment states, unannounced critical props,
  missing twist clues, empty scenes, invalid scene order and missing Phase B
  contract.
- Curated hints for all 13 templates in `src/storyboard_hints.py`; provider
  stories use a narration/lexicon fallback.
- Pipeline integration: storyboard is generated after voice retiming, saved as
  `build/storyboard.json` and `output/storyboard.json`, and recorded in the
  manifest. The Blender renderer interface is intentionally unchanged.
- Five fixed-seed samples: [`docs/PHASE_C_SAMPLES.md`](docs/PHASE_C_SAMPLES.md)
  and [`docs/PHASE_C_SAMPLES.json`](docs/PHASE_C_SAMPLES.json).
- Full report: [`docs/PHASE_C_REPORT.md`](docs/PHASE_C_REPORT.md).
- Real GitHub Actions preview run **48266533506** succeeded (preview, 60s
  target, seed 104). Downloaded `final_short.mp4` verified by ffprobe/QC:
  H.264/AAC, 480x854, 15fps, 50.933s, QC pass with 0 issues/warnings.
  The artifact `storyboard.json` re-validated locally with 0 issues.
- Phase C did not modify Blender, audio or subtitle implementation and did not
  start Phase D.

### Phase D production pipeline (2026-12-10)

- Renderer now genuinely consumes Phase C: Blender receives
  `--storyboard`, `--shot-plan` and `--character-manifest`; blocking,
  mapped action poses, shot-plan camera, built props (door/guitar/diary/
  letter), environment light/door events all affect frames. Legacy story
  actions/camera remain only as fallback.
- Voice-first `shot_plan.json` (14 shots for the seed-104 story),
  `audio_timeline.json` (per-scene music moods + visible-action SFX),
  `voice_timing.json`, `character_manifest.json` are generated after voice
  and consumed downstream (Blender, mixer, QC).
- Mandatory contact-sheet gate renders representative stills BEFORE the
  full render, builds `contact_sheet.jpg`, runs pixel QC and retries once
  with pulled-back camera (now up to 3 attempts: 1.0/1.35/1.7×). It
  correctly rejected run 48474784893 (7/14 → 4/14 extreme close-ups).
- Comparable renders (same story/seed 104): baseline 48266533506 measured
  10/14 extreme close-ups with no visible props; final run 48478781612
  (39m07s) passed gate + categorised QC (3/14 extreme warning), props
  visible, MP4 50.933s preview specs, QC issues/warnings empty.
- Guarded YouTube module + metadata (title/description/chapters/tags):
  upload disabled by default, QC-gated, duplicate-safe, env credentials
  only, using the `roblox-auto-shorts` scheme (`CLIENT_ID`/`CLIENT_SECRET`/
  `REFRESH_TOKEN` + encrypted `token.enc` fetched at runtime). No upload was
  executed; the owner must mirror those secret values into this repo once
  (GitHub cannot copy secret values between repos).
- Full report: [`docs/PRODUCTION_PIPELINE.md`](docs/PRODUCTION_PIPELINE.md).

### Phase E production validation & final render (2026-12-11)

- Targeted repairs on the Phase D pipeline: every shot now has a governing
  storyboard action (25/25), shot cap ~2.8s (seed-104 avg 2.04s, matching
  reference pacing), facial features ~2.5x larger, wider insert/reaction
  framing, larger critical props, bigger/raised captions, motion QC
  (frozen-movement detection) and extended QC categories.
- Final render run **48711494510** succeeded (~2h14m, samples 8):
  **720x1280 @24fps**, 50.944s, H.264/AAC, gate 0/14 extreme close-ups,
  categorised QC all-pass (prop readability warn/uncertain by pixel design),
  motion present in 25/25 shots. Contact sheet + walk-shot samples inspected;
  full motion not watched realtime.
- Full report: [`docs/PHASE_E_REPORT.md`](docs/PHASE_E_REPORT.md).
  Uploads remain off (`upload=none`); no YouTube upload executed.

### Not yet verified

- Final 720x1280/24fps render now executed and verified (run 48711494510);
  remaining visual limits are documented in `docs/PHASE_E_REPORT.md`.
- The Phase A findings are addressed progressively by Phases B–J; D–J are not started.
- Phase D preview is measurably better than the Phase C baseline (props
  visible, extreme close-ups 10/14 → 3/14), but some inserts still crop the
  holder and the full motion was not watched — only contact-sheet frames.
- Final 720x1280/24fps render and a real YouTube upload (unlisted test)
  have not been executed yet; both are now wired but deliberately gated.

### Known limitations / risks

- On 30s preview with long template narration, retimed duration can exceed 30s (template trimmed; AI provider output may still be longer). QC currently compares to actual produced duration.
- Cycles CPU rendering on GitHub runners can be slow for 50-60s/24fps; preview mode is the safe first test.
- Edge TTS requires network; offline fallback exists but word timings become estimated.
- Reference video media could not be downloaded in this environment; only metadata/known style brief used.
- Phase B did not touch `src/sfx_generator.MUSIC_FOR_ARCHETYPE`; the canonical
  `comedy`, `emotional_story` and `secret_identity` names currently use the generic
  `marimba` music fallback until a later audio phase maps them explicitly.
