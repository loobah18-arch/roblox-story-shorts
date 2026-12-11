# Phase E — Production Validation, Visual Repair & Final Render

Date: 2026-12-11
Scope: validation and targeted repair on top of Phases B–D. No rebuild.
Uploads remain **off** (workflow default `upload=none`).

## 1. What was already present (verified at HEAD `7f6c2b8`)

- Phase B narrative contract/gate, Phase C storyboard planner/gate.
- Phase D: voice-first shot plan, audio timeline, character manifest,
  Blender consuming storyboard/shot-plan (blocking, mapped poses, props,
  shot-plan camera), pre-render contact-sheet gate, categorised QC,
  guarded YouTube uploader using the `roblox-auto-shorts` scheme
  (`CLIENT_ID`/`CLIENT_SECRET`/`REFRESH_TOKEN` + encrypted `token.enc`).
- Preview evidence: baseline extremes 10/14; improved preview
  (48478781612) 3/14 with props visible. Final render had been cancelled
  at 92% (run 48486453709) at the owner's request; its logs showed the
  gate passing with 1/14 extreme frames and ~11.8s/frame pace.

## 2. What was changed (targeted, commit `cfdc3e6` + `94d3eb8`)

- **Action coverage:** shot planner now assigns every shot a governing
  storyboard action (overlap, else nearest-in-scene) with
  `primary_action_source`. Seed-104 coverage: 7/14 → **25/25** after the
  pacing change below.
- **Reference pacing:** shot segmentation capped at ~2.8s raw (validator
  max 4.0s). Seed-104 plan: **25 shots, avg 2.04s, max 3.35s** — aligned
  with the measured reference density (cuts every 1.6–1.9s in
  `docs/REFERENCE_STANDARDS.md`; ours now ~2.0s).
- **Faces:** feature geometry scaled ~2.5× (eyes were 16px on the 512
  texture; now large brows/eyes/mouths). Verified locally on a face sheet
  and in final-render frames (sad/crying/smile read clearly).
- **Camera:** insert distance 6.2→7.0 with higher look point and
  prop-weighted framing beside the holder; reaction 6.4→7.2 with lower
  look height for context.
- **Props:** critical-prop scale 1.15→1.3.
- **Captions:** font 62→84, bottom margin 190→300 (scaled by height):
  larger and raised clear of Shorts bottom UI, matching reference style.
- **Motion QC:** per-shot frame-difference analysis (`motion_qc.json`);
  frozen movement shots fail the animation category and upload readiness.
- **QC categories added:** action_coverage, character_consistency,
  prop_visibility (still `uncertain` by pixel), animation.
- **Final-render budget:** Cycles samples default 12→8 (adaptive sampling
  + OIDN denoise retained) so 720×1280/24 completes on the free runner.

## 3. Known visual issues: fixed vs remaining

Fixed / improved with evidence:

- Face readability — eyes/brows/mouths now legible at final res.
- Action coverage — every shot has a governing action; walk shots show
  leg-cycle motion across samples (max frame-diff 20–50), no frozen
  movement shots.
- Extreme close-ups — baseline 10/14 → preview 3/14 → **final gate 0/14**.
- Prop visibility — door panel/frame, guitar body, diary/letter are
  identifiable in bedroom shots; door insert no longer occluded head-on.
- Caption sync — burned-in captions match narration words on screen
  (verified in motion samples, e.g. "I WALKED BACK AND… GUITAR UNDER MY BED").

Remaining (honest):

- Some insert shots still crop the holder's head at the top when the
  holder stands close to the insert camera.
- A few medium shots remain tight (character fills width); back-of-head
  shots in scene 0 show hair/arms more than face (storyboard facing).
- Props are readable shapes, not detailed objects (no textures/prints);
  characters remain flat-colour blocks vs the references' textured avatars.
- Full-motion acting quality was **not** watched realtime; verification is
  contact sheet (25 shots) + per-shot motion samples/metrics (see §8).
- Pixel QC still marks prop readability `uncertain` by design.

## 4. Test results

- Full suite: **109 passed, 1 skipped** (OpenSSL stored-token decrypt test;
  runs on GitHub runners, skipped on the phone which lacks `openssl`).
- New Phase E tests: shot primary-action coverage, face feature area,
  camera/prop constants, final config (720×1280@24, samples 8), motion-QC
  frozen/moving detection, extended QC categories + upload blocking.
- Local pipeline stage reproduced the seed-104 baseline timings exactly.

## 5–7. GitHub Actions final render + A/B comparison

Run **48711494510** (`mode=final`, duration 60, seed 104, `upload=none`):
started 2026-12-11T04:12:35Z, completed 06:26:41Z (**success**, ~2h14m).
Artifact `roblox-short-final-9` downloaded; MP4 not committed.

| Measure | Baseline preview 48266533506 | Improved preview 48478781612 | **Final 48711494510** |
| --- | --- | --- | --- |
| Spec | 480×854@15, 50.933s | 480×854@15, 50.933s | **720×1280@24, 50.944s** |
| Gate extremes | 10/14 (re-measured) | 3/14 warn | **0/14, no warnings** |
| Shots | 14 (avg 3.6s) | 14 | **25 (avg 2.04s)** |
| Primary-action coverage | 7/14 | 7/14 | **25/25** |
| Props | none visible | visible | visible (door/guitar/diary/letter) |
| Faces | tiny features | small | **readable expressions** |
| QC | technical only | categorised pass (story warn) | **all pass** (prop visibility warn/uncertain) |
| Motion | not measured | not measured | **25/25 shots moving, 0 frozen** |

Actual output (ffprobe): H.264 `720x1280` 24/1 fps yuv420p, AAC stereo
48000 Hz, duration `50.944s`, size `34,893,414` bytes, bitrate
`5,479,493`. Blender: 1223/1223 frames, Cycles samples 8,
`storyboard_acting_used=true`, `camera_plan_used=true`, props built
`[diary, door, guitar, letter]`. QC report `passed=true`, issues `[]`,
warnings `[]`; volume mean −18.5 dB / max −0.8 dB; black/freeze/silence
longest intervals all 0.0s.

## 8. Motion inspection (honest scope)

Inspected: final 25-shot contact sheet + start/mid/end samples for walk
shots `shot_s2_0`, `shot_s2_1`, `shot_s4_1` + pipeline motion metrics for
all 25 shots. Findings: legs cycle through walk poses while the tracking
camera follows (not frozen, not pure sliding); expressions change
mid-shot (determined → crying in scene 2); captions sync to narration
words on screen; guitar/door remain in frame during their beats.
**The full video was not watched realtime** — no claim of frame-by-frame
motion quality beyond these samples/metrics.

## 9. QC verdict

Final render **passes all critical gates**: technical, visual,
story-to-visual, action coverage, character consistency, animation,
audio, captions, upload readiness. Prop visibility remains
`warn/uncertain` (pixel QC cannot prove readability; contact-sheet
inspection by the agent found the critical props identifiable).

## 10. YouTube integration status

**Ready but disabled.** Uploader implements the `roblox-auto-shorts`
scheme (`CLIENT_ID`/`CLIENT_SECRET`/`REFRESH_TOKEN` secrets + encrypted
`token.enc` fetched at runtime, decrypted with the client secret),
QC-gated, duplicate-safe, default privacy `unlisted` when enabled.
No upload was executed in Phase E (`upload=none`); secret *values* must
be mirrored into this repo by the owner (GitHub cannot copy them), then a
first `upload=unlisted` dispatch is the real test. Schedule stays disabled.

## Audio/story validation notes

Narration: Edge TTS 100% verified word timings (132 words) drive scenes,
shots and captions — sync verified in motion samples. Music: per-scene
mood segments (curiosity→tension→relief) ducked under narration. SFX:
timeline events on visible actions (door pop, reveal sparkle, whoosh).
Ending: final shot holds the kept guitar/door frame with smile expression;
no truncation detected in samples (audio duration = video duration).
