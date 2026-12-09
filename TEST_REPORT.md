# Test Report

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
