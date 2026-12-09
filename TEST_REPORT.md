# Test Report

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
