# Test Report

## 2026-12-11 — Phase E production validation & final render

### Automated tests

Result: **109 passed, 1 skipped** (OpenSSL stored-token test runs in CI;
skipped on phone). New `tests/test_phase_e.py` covers primary-action
coverage on all shots, face feature-area readability, Phase E camera/prop
constants, final config (720×1280@24, samples 8), frozen-vs-moving shot
motion classification, and extended QC categories with upload blocking.

### Final GitHub Actions render (real)

Run **48711494510**: `mode=final`, duration 60, seed 104, `upload=none`;
started 2026-12-11T04:12:35Z, completed 06:26:41Z, **success** (~2h14m).
Gate attempt 1 passed with **0/14 extreme close-ups**. 1223/1223 frames.

ffprobe: H.264 `720x1280` 24/1 fps, AAC stereo 48000 Hz, `50.944s`,
`34,893,414` bytes. QC `passed=true`, issues/warnings `[]`; categories all
pass except prop_visibility `warn` (uncertain by design). Motion QC:
25/25 shots moving, walk-shot max diffs 20–50, no frozen shots. Volume
mean −18.5 dB / max −0.8 dB; black/freeze/silence longest 0.0s.

Inspection: 25-shot final contact sheet + start/mid/end samples for walk
shots s2_0/s2_1/s4_1. Legs cycle (tracking shots), expressions change
mid-shot, captions sync to narration ("I walked back and found a guitar…"
over the guitar). Remaining flaws: occasional holder head-crop in inserts,
tight mediums, plain prop/character fidelity vs references. Full motion
not watched realtime. A/B table in `docs/PHASE_E_REPORT.md`.
Uploads remain off; no YouTube upload executed.

---

## 2026-12-10 — Phase D production pipeline

### Automated tests

Command:

```bash
python3 -m pytest -q
```

Result: **103 passed** (90 pre-existing + 13 Phase D tests in
`tests/test_production_pipeline.py`).

Phase D coverage:

- shot plan covers every scene contiguously (no gaps/overlaps, ≤6s shots),
  carries narration/camera/blocking/environment references, deterministic;
- reveal scene receives reveal/insert framing;
- audio timeline: per-scene music moods, SFX from visible actions/events
  (door pop, reveal sparkle), deliberate reveal pause;
- character manifest stability + identity hash vs story;
- representative frames bounded to shot midpoints;
- pixel QC flags synthetic extreme close-ups, passes wide frames, builds
  contact sheets;
- YouTube metadata shape; upload guards (failed-QC skip, missing-credential
  skip, dry-run, fake-HTTP success + duplicate prevention, no secret in state);
- storyboard-action→pose mapping sync with `blender/animate.py`;
- structural checks that Blender/pipeline/workflow consume
  storyboard/shot-plan/contact-sheet artifacts; legacy story still loads.

### Local real pipeline stage

Seed 104 / 60s offline-template run reproduced the baseline story and
timings (132 words, 50.94s, 100% verified) and generated a 14-shot plan,
5 music segments and 11 SFX events. No local Blender claim (none on phone).

### GitHub Actions renders (same story/seed, preview)

| Run | Result | Gate / QC evidence |
| --- | --- | --- |
| 48474784893 | **failed (gate)** | 7/14 extreme → repair 1.35× → 4/14 extreme; production stopped pre-render (gate works) |
| 48475228033 | success 26m26s | Gate pass attempt 1 (3/14 extreme warn); inspection found insert occlusion |
| 48478781612 | **success 39m07s** | Gate pass attempt 1 (3/14 extreme warn, 0 duplicates); insert framing repaired |

Final run ffprobe: H.264 `480x854` 15fps, AAC 48kHz stereo, `50.933333s`,
`9,960,757` bytes. Categorised QC: technical/visual/audio/captions/
upload-readiness **pass**, story-to-visual **warn** (7/14 shots with a
primary action at midpoint; prop readability `uncertain`), issues `[]`.

Baseline re-measured with the new pixel QC at identical shot midpoints:
**10/14 extreme close-ups** (skin area up to 98%), no visible props.
Final contact sheet (14 labelled shots) shows door/guitar/diary props and
expressions; remaining flaws (some holder cropping in inserts, tight
reactions, small facial features) are recorded in
`docs/PRODUCTION_PIPELINE.md`. Full motion was not watched.

### Not run / not claimed

- No final 720×1280/24fps render in Phase D (preview comparison only).
- No YouTube upload executed (`upload=none`; repo has no `YOUTUBE_*`
  secrets — `gh secret list` empty). Uploader+metadata are unit-tested
  with fake HTTP only.
- No local Blender execution (phone has none); 3D evidence is Actions-only.

---

## 2026-12-09 — Phase C storyboard intelligence

### Environment

Same local Android environment: Python 3.14.3, pydantic 1.10.27, no Blender.

### Automated tests

Command:

```bash
python3 -m pytest -q
```

Result: **90 passed** (42 pre-existing + 48 Phase C storyboard tests).

Phase C test coverage (`tests/test_storyboard.py`):

- storyboard schema round trip and deterministic serialisation;
- coordinate bounds, layer/position consistency and action timing/target rules;
- Phase B contract carried into every scene objective;
- valid character/prop/camera references and protagonist presence;
- action targets present in the scene; no out-of-scene timing;
- narrative event coverage by actor action or environment event;
- teleportation rejection across scenes and climax-to-ending;
- prop first appearance, holder validity and reappearance transitions;
- contradictory environment states rejected;
- reveal scene must carry `needs_reveal` reveal/insert framing;
- twist clue count, planted/payoff order, evidence and camera-detail coverage;
- empty scenes, missing blocking, missing protagonist and missing objectives
  rejected;
- deterministic output for the same story;
- generic fallback when curated template hints are unavailable;
- legacy `schema_version: "1.0"` story loads but raises an actionable
  `StoryboardContractError`;
- every one of the 12 archetypes at 30s and 60s produces a valid storyboard;
- all five required Phase C samples pass and the source documents exist.

### Fuzz check

Local sweep over 3 durations (30/50/60s) × 5 seeds × 12 archetypes = **180
generated stories**:

- 0 storyboard failures;
- 174 valid on the first curated attempt;
- 6 valid on the generic fallback attempt;
- 0 needed the minimal no-prop/no-event fallback.

### Real pipeline stage

Command:

```bash
python3 run_pipeline.py --mode preview --duration 30 --seed 7 \
  --stage storyboard --no-allow-network --output-dir output_c_test
```

Result: **pass**. Voice retiming produced `31.316s`; `build/storyboard.json`
and `output/storyboard.json` were written with the same duration, 5 scenes,
3 props, 1 environment event and 3 twist clue visuals. Re-validating the saved
JSON against `build/story.json` returned `passed=true`, 0 issues, 0 warnings.

### Five sample storyboards

`python3 scripts/phase_c_samples.py` produced five 60s deterministic samples:

| Archetype | Seed | Scenes | Props | Env events | Clue visuals | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| in_this_world | 101 | 5 | 4 | 2 | 3 | pass |
| in_this_town | 102 | 5 | 5 | 3 | 2 | pass |
| school_drama | 103 | 5 | 4 | 2 | 3 | pass |
| mystery | 104 | 5 | 4 | 3 | 3 | pass |
| comedy | 105 | 5 | 5 | 2 | 3 | pass |

Full data: `docs/PHASE_C_SAMPLES.json` / `docs/PHASE_C_SAMPLES.md`.
Report: `docs/PHASE_C_REPORT.md`.

### GitHub Actions preview render (real)

Run: https://github.com/loobah18-arch/roblox-story-shorts/actions/runs/48266533506

- Trigger: `workflow_dispatch`, `mode=preview`, `duration=60`, `seed=104`,
  `topic=random`; started `2026-12-09T09:01:42Z`, completed
  `2026-12-09T09:48:08Z`, conclusion **success**.
- Artifact `roblox-short-preview-4` downloaded to
  `build/downloaded_48266533506/roblox-short-preview-4/` (MP4 not committed).
- Story produced: "I Found a Door in My Bedroom That Shouldn't Exist"
  (`fantasy`). Voice: Edge TTS, `verified_ratio=1.0`, 132 words, retimed
  duration `50.944s`; subtitles: 68 captions, Bangers.
- Storyboard stage in manifest: generator `storyboard-generic`, attempt 2,
  5 scenes, 4 props, 2 environment events, 2 twist clues, `passed=true`,
  warnings `[]`. Local revalidation of the downloaded story + storyboard:
  `passed=true`, 0 issues, 0 warnings.
- Render: Blender Cycles, 764/764 expected frames.

ffprobe on downloaded `final_short.mp4`:

```text
codec_name=h264
width=480
height=854
avg_frame_rate=15/1
codec_name=aac
sample_rate=48000
channels=2
duration=50.933333
size=9377293
bit_rate=1472873
```

QC: `passed=true`, issues `[]`, warnings `[]`; black/freeze/silence intervals
empty; mean volume `-17.8 dB`, max `-1.3 dB`.

Frame inspection (honest limit): six frames were extracted locally at
1s/10s/20s/30s/40s/49s and assembled into a contact sheet for inspection.
They show the blocky character, expression changes and burned-in captions,
but several frames are extreme close-ups/crops, the planned door/guitar/diary
props are not clearly readable in the samples, and the 20s caption has low
contrast over a grey platform. The full motion video was not watched. This
matches the known limitation that the renderer does not consume
`storyboard.json` yet (Phase D work).

### Not run in Phase C

- No Blender render was executed locally (Blender is unavailable on the phone);
  the 3D render above ran in GitHub Actions.
- No final 720x1280/24fps render was run in Phase C; this was a preview.
- The Blender renderer still reads the Phase B story; it does not consume
  `storyboard.json` yet.

---

## 2026-12-09 — Phase B narrative engine

### Environment

Same local Android environment: Python 3.14.3, pydantic 1.10.27, no Blender.

### Automated tests

Command:

```bash
python3 -m pytest -q
```

Result: **42 passed** (5 historical + 37 Phase B narrative tests).

Phase B test coverage (`tests/test_narrative.py`):

- canonical 12 archetypes, legacy aliases and every template's archetype;
- complete narrative contracts for all 13 templates;
- legacy `schema_version: "1.0"` story loads, then fails the new gate;
- generated story populates premise/objective/obstacle/stakes/resolution/twist;
- every event answers what/why/cause/actor/decision/change/next;
- causes always point to an earlier scene and map one-to-one onto scenes;
- protagonist role, presence in every scene, and at least two decisions;
- twist clues planted before the reveal and twist resolves the conflict;
- rejection of broken cause order, missing protagonist, empty scene, missing
  objective/resolution, no agency, repeated archetype, invalid actor/scene refs;
- 30/50/60s narration budgets and generated word counts inside the window;
- measured `words.json` fit/overrun handling;
- deterministic rotation, no immediate repeat, topic relevance, explicit override;
- same-seed determinism;
- incomplete AI story rejected, invalid AI/provider exception both fall back to a
  valid template;
- documentation and sample evidence exist.

### Manual fuzz check (not committed as a test)

- 3 durations × 10 seeds × 12 explicit archetypes = 360 generated stories.
- Result: 0 failures, 0 scenes below six words, 0 ellipses at 50s or 60s.
- 30s previews may use an ellipsis because the template set is compressed to fit
  the short preview budget; 50s/60s samples remain complete sentences.

### Five sample stories

`python3 scripts/phase_b_samples.py` produced five 60s deterministic stories:

| Archetype | Seed | Spoken words | Budget | Gate |
| --- | ---: | ---: | ---: | --- |
| In This World | 101 | 135 | 147 | pass |
| In This Town | 102 | 117 | 147 | pass |
| School Drama | 103 | 132 | 147 | pass |
| Mystery | 104 | 136 | 147 | pass |
| Comedy | 105 | 138 | 147 | pass |

Full text: `docs/PHASE_B_SAMPLES.md`. Report: `docs/PHASE_B_REPORT.md`.

### Not run in Phase B

- No Blender render was executed and no new MP4 was produced.
- No visual quality claim is made for the Phase B stories.
- The last rendered artifact remains Phase A run `48246517034` below.

---

## 2026-12-09 (local Android environment)

### Environment

- Python 3.14.3
- ffmpeg 8.1 / ffprobe 8.1
- Pillow 12.1.1, NumPy 2.4.3, pydantic 1.10.27, edge-tts 7.2.7
- Blender: **not installed** (local 3D render not possible)

### Automated tests

Command:

```bash
python3 -m pytest -q
```

Result: **5 passed in 1.66s**

Covered:
- story schema/template generation + deterministic topic selection
- face PNG generation (9 expressions, 512x512 RGB)
- SFX/music WAV generation
- ASS subtitle generation (no overlaps, Bangers font, keyword highlight)

### Compile check

```bash
python3 -m py_compile run_pipeline.py src/*.py tests/*.py
python3 -m py_compile blender/r6.py blender/environment.py blender/animate.py blender/camera.py blender/build_scene.py
```

Result: **pass**

### Real component smoke checks

| Check | Result | Evidence |
|---|---|---|
| Edge TTS | PASS | Generated MP3 from phone; WordBoundary timestamps returned (10 events in probe) |
| Edge TTS story voice (dry-run) | PASS | 100% verified word timings, provider=edge |
| Face generation | PASS | 28 PNG files for 3-character story (`build/test_faces`) |
| SFX/music generation | PASS | 8 SFX + 6 music styles, 44.1kHz stereo WAV |
| Subtitle ASS | PASS | 84 captions, 0 overlaps, Bangers, 12 keyword highlights |
| FFmpeg assembly smoke | PASS | `build/assemble_test/final_short.mp4` created from synthetic labeled frames + real audio/subtitles |
| ffprobe (assembly smoke) | PASS | `h264`, `480x854`, `15/1 fps`, `aac`, `48000 Hz`, `4.0s`, `159456 bytes` |
| Dry-run pipeline (no Blender, no network) | PASS | story/faces/voice/subtitles/audio/manifest produced under `output_dry3/build` |

Dry-run evidence (template, preview 30s, no network):

- Story: `The Hallway Rule That Broke Reality` (template)
- Duration after voice retiming: `32.25s` (scenes 6.17/6.58/7.85/6.45/5.21)
- Words: 61 narration words; 67 timed words total; verified ratio 1.0
- Subtitles: 36 captions

### GitHub Actions render (real, 2026-12-09)

- Run: https://github.com/loobah18-arch/roblox-story-shorts/actions/runs/48246517034
- Input: `mode=preview`, `duration=30`, topic `The Boy Who Broke the World's Rule`
- Conclusion: **success** (all job steps passed, including Generate short / Verify artifacts / Upload final video + metadata).
- Downloaded artifacts (`build/downloaded_48246517034/roblox-short-preview-3/`): `final_short.mp4`, `cover.png`, `story.json`, `words.json`, `manifest.json`, `quality_report.json`, `reference_analysis.json`.

ffprobe on `output/final_short.mp4`:

```text
codec_name=h264
codec_type=video
width=480
height=854
r_frame_rate=15/1
avg_frame_rate=15/1
codec_name=aac
codec_type=audio
sample_rate=48000
channels=2
format_name=mov,mp4,m4a,3gp,3g2,mj2
duration=34.988
size=7628061
bit_rate=1744154
```

QC report: `passed=true`, `issues=[]`, `warnings=[]`; black/freeze/silence intervals empty; mean volume `-17.9 dB`, max `-1.4 dB`.

### Not run / not verified

- Blender 3D render locally: **not run** (Blender unavailable on device).
- Final 50-60s YouTube-ready artifact at 720x1280/24fps from Actions: **not verified yet**.

### Honest conclusion

The full 3D pipeline produced a real preview video on GitHub Actions and the artifact passed ffprobe/QC checks. The final 50-60s production render has not yet been run.
