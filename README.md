# Roblox Story Shorts

Fully automated, phone-triggered 3D **Roblox R6 story** YouTube Shorts generator.

- **Phone side (Android/Termux):** trigger a run, monitor it, download the artifact.
- **Heavy side (GitHub Actions):** generate story JSON, voices, subtitles, procedural SFX/music, Blender 3D frames, FFmpeg assembly, and QC.
- **No mandatory paid APIs:** the pipeline can produce a complete video with no external AI services. Optional Groq/Pollinations are used only when available.

> This repository generates **original** stories and procedural blocky characters/environments. It does not reproduce copyrighted Roblox assets, branded characters, or third-party scripts.

## What it produces

Each run can publish these artifacts:

- `final_short.mp4` — vertical 9:16 short (H.264 + AAC, faststart)
- `cover.png` — thumbnail/cover image
- `story.json` — validated story contract used by the renderer
- `storyboard.json` — Phase C visual plan: blocking, actions, props, environment events, camera intent and twist-clue visuals
- `shot_plan.json` / `audio_timeline.json` / `voice_timing.json` / `character_manifest.json` — Phase D voice-first production plan consumed by Blender, the mixer and QC
- `contact_sheet.jpg` — representative shot frames reviewed by the pre-render visual gate
- `thumbnail.png` / `youtube_metadata.json` — cover thumbnail and generated upload metadata (upload itself is explicit and QC-gated)
- `words.json` — narration word timings (Edge TTS word boundaries when available)
- `quality_report.json` — ffprobe/ffmpeg QC results

## Video spec

| Mode | Resolution | FPS | Typical use |
|---|---:|---:|---|
| `preview` | 480×854 | 15 | Fast test (default for phone runs) |
| `final` | 720×1280 | 24 | Release-quality short |

Normal target duration is 50–60 seconds. The first validation run should use a 30-second preview.

## Architecture

```text
Topic (/roblox-story or workflow input)
  -> story_generator.py      (Groq -> Pollinations -> original templates)
  -> story.json              (Pydantic-validated contract)
  -> storyboard.py           (Phase C visual plan + validation gate)
  -> storyboard.json         (blocking/props/events/camera contract)
  -> production.py           (voice-first shot plan + audio timeline)
  -> contact-sheet gate      (Blender stills -> pixel QC -> repair retry)
  -> face_generator.py       (Pillow 512x512 expression PNGs)
  -> voice_and_timing.py     (Edge TTS word boundaries; Piper/espeak fallback)
  -> subtitle_generator.py   (ASS captions, 1-2 words, keyword highlight)
  -> sfx_generator.py        (NumPy WAV SFX + procedural music)
  -> blender/build_scene.py  (headless Blender 3D render)
  -> assemble_video.py       (mix + FFmpeg burn-in + cover)
  -> quality_control.py      (ffprobe/black/freeze/silence/volume checks)
```

## Quick start (Android / Termux)

Prerequisites: `git`, `python`, `ffmpeg`, `gh` authenticated.

```bash
gh auth status
gh workflow run generate-roblox-short.yml \
  --repo loobah18-arch/roblox-story-shorts \
  -f topic="The Boy Who Broke the World's Rule" \
  -f mode=preview \
  -f duration=30

gh run list --repo loobah18-arch/roblox-story-shorts --workflow generate-roblox-short.yml --limit 3
gh run watch --repo loobah18-arch/roblox-story-shorts --interval 30
gh run download RUN_ID --repo loobah18-arch/roblox-story-shorts -D build/downloaded
```

Verify locally after download:

```bash
ffprobe -v error -show_entries format=duration,size \
  -show_entries stream=codec_name,width,height,r_frame_rate,sample_rate,channels \
  -of default=nw=1 build/downloaded/*/final_short.mp4
```

## Local dry-run (no Blender)

This validates the non-3D pipeline on a phone:

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 run_pipeline.py --topic "A mysterious missing bell" --mode preview --duration 30 --dry-run
```

Dry-run produces `story.json`, `storyboard.json`, faces, voice timing,
`words.json`, ASS subtitles, SFX/music, and a manifest. It does **not** render
3D frames.

## Storyboard intelligence (Phase C)

Every accepted story is converted into a deterministic visual plan before
rendering:

- stage coordinates (`x ∈ [-6, 6]`, `y ∈ [-3.5, 3.5]`) with foreground,
  midground and background layers;
- continuous character blocking, facing and attention targets;
- typed actions with explicit target props/characters and scene-relative timing;
- prop introductions, holders, state changes and off-screen transitions;
- visible environment events with resulting states;
- camera intent, including reveal/insert framing at the twist;
- a visual clue for every Phase B twist clue, with evidence references.

`validate_storyboard()` rejects missing objectives, absent protagonists, bad
references, out-of-bounds positions, missing action targets, uncovered narrative
events, prop continuity breaks, teleportation, contradictory environment states,
unannounced critical/twist props, missing clue visuals, empty scenes and invalid
scene order. The Blender renderer still reads the Phase B story; consuming the
storyboard is Phase D work.

Samples: `docs/PHASE_C_SAMPLES.md` and `docs/PHASE_C_SAMPLES.json`.
Report: `docs/PHASE_C_REPORT.md`.

## Production pipeline (Phase D)

The Blender renderer now consumes the storyboard and shot plan directly:
blocking-derived positions/facing, mapped action poses (look/reach/grab/
give/protect/…), built props with appearance/state keying, environment
light/door events, and shot-plan camera framing. Before any full render,
representative stills are rendered and judged as a contact sheet; extreme
close-ups, dark/blown frames and repeated compositions fail the gate (with
one bounded camera-pullback repair loop). Music moods and SFX follow the
audio timeline; QC reports technical/visual/story/audio/caption/upload
categories, with prop readability honestly marked `uncertain` by pixel QC.

Comparable-render evidence (same story/seed): baseline 10/14 extreme
close-ups and no visible props → improved render 3/14 with door/guitar/
diary visible and categorised QC pass. See `docs/PRODUCTION_PIPELINE.md`.

YouTube upload is guarded and off by default (`--upload none`). It uses
the same credential scheme as the sister repo `roblox-auto-shorts`:
secrets named `CLIENT_ID`, `CLIENT_SECRET`, `REFRESH_TOKEN`, plus that
repo's encrypted `analytics/token.enc` fetched at workflow runtime and
decrypted with the client secret. GitHub cannot copy secret values
between repos, so mirror `CLIENT_ID`/`CLIENT_SECRET` (and optionally
`REFRESH_TOKEN`) into this repo's secrets once:

```bash
gh secret set CLIENT_ID --repo loobah18-arch/roblox-story-shorts
gh secret set CLIENT_SECRET --repo loobah18-arch/roblox-story-shorts
gh secret set REFRESH_TOKEN --repo loobah18-arch/roblox-story-shorts
```

Then `--upload unlisted` uploads only after QC passes; duplicates are
prevented by file-hash state. No upload was executed in the verification
runs (all used `upload=none`).

## /roblox-story skill

The repo includes an OpenCode skill/command:

- `.opencode/skills/roblox-story/SKILL.md`
- `.opencode/command/roblox-story.md`

Examples:

```text
/roblox-story
/roblox-story The Boy Who Broke the World's Rule
/roblox-story random
```

## Configuration

Environment variables (all optional):

| Variable | Purpose | Default |
|---|---|---|
| `GROQ_API_KEY` | Enable Groq story generation | unset (templates used) |
| `GROQ_MODEL` | Groq model | `llama-3.3-70b-versatile` |
| `POLLINATIONS_ENABLED` | Enable Pollinations fallback | `true` |
| `TTS_PROVIDER` | `edge`, `piper`, `espeak`, `silent` | `edge` |
| `TTS_NARRATOR_VOICE` | Edge narrator voice | `en-US-AndrewNeural` |
| `TTS_AUTO_RATE` | Auto-fit narration rate to duration | `true` |
| `NARRATION_WPM` | Natural narration speed used for budgets | `178` |
| `NARRATION_MIN_RATE_PERCENT` | Slowest TTS rate (Edge clamp) | `-10` |
| `NARRATION_PAUSE_RATIO` | Time reserved for pauses/visual beats | `0.08` |
| `ARCHETYPE_STATE_PATH` | Optional JSON file for rotation history | unset |
| `BLENDER_BIN` | Blender executable | `blender` |
| `STRICT_QC` | Fail on QC issues | `true` |

## Story templates (offline fallback)

Phase B uses twelve canonical archetypes. Every template carries a narrative
contract (premise, objective, obstacle, stakes, causal events, foreshadowed twist)
and is validated before rendering:

- `in_this_world`
- `in_this_town`
- `school_drama`
- `friendship_betrayal`
- `poor_vs_rich`
- `mystery`
- `comedy`
- `emotional_story`
- `fantasy`
- `social_experiment`
- `unexpected_consequences`
- `secret_identity`

Legacy names (`funny_misunderstanding`, `emotional`, `unexpected_twist`) are
mapped to the canonical names when loading old stories.

## Rendering notes (honest)

- Blender is **not required on Android** for normal use; GitHub Actions installs it.
- The renderer uses **Cycles CPU** as the default headless-safe path.
- Preview mode uses lower resolution/FPS/samples for speed.
- If a run fails, inspect the Actions logs and the uploaded `build/logs`/manifest artifacts. The pipeline does not claim success without QC/artifacts.

## License / assets

- Code: repository license (add as needed).
- Bangers font: SIL Open Font License (see `assets/fonts/OFL.txt`).
- Generated audio/visual assets are procedural/original and created at run time.
