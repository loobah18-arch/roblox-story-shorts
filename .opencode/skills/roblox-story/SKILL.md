---
name: roblox-story
description: Generate a vertical 3D Roblox R6 story YouTube Short. Use for /roblox-story, /roblox-story <topic>, or /roblox-story random. The phone only sends a short request; Blender rendering happens in GitHub Actions.
---

# /roblox-story

Generate a complete 9:16 Roblox story short from an Android phone.

## Interpret the request

- `/roblox-story` with no argument: topic `random`, mode `preview`, duration `30`.
- `/roblox-story <topic>`: use the user's topic, mode `preview`, duration `30` unless they ask for a longer final.
- `/roblox-story random`: topic `random`.
- If the user says "final", "full", "720p", "24fps", or "50/60 seconds": use mode `final`, duration `50` or `60` as requested.

## Preferred path: GitHub Actions

All expensive rendering runs in GitHub Actions. Use `gh` from the phone; no local Blender install is required.

1. Check auth once:

   ```bash
   gh auth status
   ```

2. Trigger the workflow (replace TOPIC / MODE / DURATION with resolved values):

   ```bash
   gh workflow run generate-roblox-short.yml \
     --repo loobah18-arch/roblox-story-shorts \
     -f topic="TOPIC" -f mode="MODE" -f duration="DURATION"
   ```

3. Watch the run:

   ```bash
   gh run list --repo loobah18-arch/roblox-story-shorts --workflow generate-roblox-short.yml --limit 3
   gh run watch --repo loobah18-arch/roblox-story-shorts --interval 30
   ```

   If `gh run watch` needs a run id, take the newest id from `gh run list` and use `gh run watch RUN_ID --repo ... --interval 30`.

4. When the run finishes, inspect the conclusion honestly. Do not claim success unless the run conclusion is `success`.

5. Download the artifact:

   ```bash
   gh run download RUN_ID --repo loobah18-arch/roblox-story-shorts -R build/downloaded
   ```

6. Show the produced files and, if possible, verify with `ffprobe`:

   ```bash
   find build/downloaded -maxdepth 3 -type f | sort
   ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_name,width,height,r_frame_rate -of default=nw=1 build/downloaded/*/final_short.mp4
   ```

7. Report the real outcome: run URL, QC result, duration, resolution, codec, and any issues. Never fabricate frames, audio, or a passing quality report.

## Local phone-side checks (no Blender)

```bash
cd ~/projects/roblox-story-shorts
python3 -m pytest -q
python3 run_pipeline.py --topic "a mysterious missing bell" --duration 30 --dry-run
```

Local dry-run generates the story, faces, voice timing, subtitles, and audio assets without rendering 3D frames. It is not a substitute for the Actions render.

## Repository layout

- `run_pipeline.py` - orchestrates all stages.
- `blender/` - headless Blender scene builder (runs in Actions).
- `src/story_generator.py` - Groq -> Pollinations -> deterministic original templates.
- `src/voice_and_timing.py` - Edge TTS word boundaries, fallbacks, retiming.
- `src/subtitle_generator.py` - burned-in ASS captions.
- `src/assemble_video.py` - audio mix + FFmpeg encode + cover.
- `src/quality_control.py` - ffprobe/ffmpeg verification.
- `.github/workflows/generate-roblox-short.yml` - phone-triggerable renderer.

## Content rules

Only original stories and characters. Never copy copyrighted scripts, named Roblox assets, or third-party characters. The generated templates and procedural art are original to this repository.
