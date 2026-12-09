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

### Not run / not verified

- Blender 3D render locally: **not run** (Blender unavailable on device)
- GitHub Actions render: **not run yet** in this report
- Final 50-60s YouTube-ready artifact from Actions: **not verified yet**

### Honest conclusion

The non-render pipeline components are implemented and locally verified. The full 3D render/assembly path still requires a real GitHub Actions run with Blender installed; this report does **not** claim a completed 3D video artifact yet.
