# Phase C — Storyboard Intelligence Report

Date: 2026-12-09
Scope: visual planning contract, deterministic planner and validation gate.
Phases D–J were not started.

## What Phase C set out to prove

Phase B proved that every accepted story has a premise, protagonist, causal
events and a fair twist. It did not prove that those narrative beats could be
turned into a visible plan. A renderer could still stage five scenes of talking
heads, ignore the twist object, teleport a character between shots, or leave an
environment change invisible.

Phase C adds a storyboard stage between the validated story and every downstream
renderer. The stage must answer, for every scene:

1. What should the audience understand?
2. Where is every character, and how did they get there?
3. What structured action does each actor perform, on what target, and when?
4. Which props are visible, who holds them, and how do they change?
5. What environmental event is visible, and what state does it leave behind?
6. What camera intent communicates the beat?
7. Which visual clue plants the twist before it pays off?

The promise is not "every sentence gets a random action". It is that narrative
events, props, environment changes and twist clues have defensible visual
coverage, and that broken plans are rejected before rendering.

## Architecture

### New data contract: `src/storyboard_models.py`

Schema version `1.0`, Pydantic v1, independent of Blender and audio:

- `StagePoint` — bounded stage position.
- `CharacterBlocking` — start/end position, path, facing, orientation, layer,
  attention target, interaction distance, emotions and state change.
- `StoryboardAction` — typed action, actor, optional target character/prop,
  start/end time in the scene, purpose, expected result.
- `PropAppearance` / `PropStateChange` / `StoryboardProp` — first appearance,
  holder, per-scene state, transition explanation, twist relation.
- `EnvironmentEvent` — typed visible change, trigger, affected environment,
  consequence, persistence and resulting state.
- `CameraIntent` — framing, focus, subject, shot purpose, required details and
  `needs_reveal`.
- `SceneObjective` — audience understanding, focus, change, why the scene
  exists, relation to previous/next scene, visual objective, emotional effect.
- `SceneStoryboard` — objective, blocking, actions, visible props, environment
  events, camera intents and a human-readable visual summary.
- `VisualClue` — clue text, planted scene, visual description, payoff scene and
  evidence references.
- `Storyboard` — story identity, coordinate system, scenes, props, environment
  events, twist clues, generator and timestamp.

The model rejects invalid coordinates, invalid layers for a given `y`, invalid
action targets, empty required text, invalid state transitions and duplicate
IDs.

### Coordinate system

Stage metres, origin at stage centre:

- `x ∈ [-6, 6]`, `y ∈ [-3.5, 3.5]`.
- Facing degrees: `0` = toward the audience, `90` = stage right, `180` =
  upstage, `270` = stage left.
- Layers: foreground `y >= 1.0`, midground `-1.0 < y < 1.0`, background
  `y <= -1.0`.

The same system is written into every `storyboard.json` so later renderer
phases do not have to guess.

### Planner: `src/storyboard.py`

Deterministic and offline. It:

- maps the story title/archetype back to a built-in template to use curated
  hints, with a generic narration/lexicon fallback for provider stories;
- plans globally unique prop specifications, appearances, holders and state
  changes;
- plans blocking with continuous end-to-start positions, bounded movement and
  attention/facing derived from the scene focus;
- maps narration cues to typed actions (`run`, `reach`, `grab`, `give`,
  `protect`, `react`, …) and always gives the protagonist visible agency;
- diversifies repeated generic protagonist actions so three identical beats in
  a row are rejected;
- attaches curated or inferred environment events to scenes;
- chooses camera framing from the scene beat and focus, including a reveal or
  insert with `needs_reveal` at the twist;
- carries every Phase B twist clue into a concrete visual with evidence.
- retries twice: curated hints → generic extraction → minimal required plan.
  Every attempt is validated; the first valid plan wins.

### Template hints: `src/storyboard_hints.py`

Curated props, environment events and clue visuals for all 13 built-in
templates, including detailed coverage for the five required samples. Template
hints never rewrite the Phase B story text; they describe how to stage it.

### Validation gate

`validate_storyboard()` rejects a plan when any of these fail:

- missing Phase B contract, title/duration/seed/archetype mismatch;
- missing, reordered or mismatched scenes; unknown environments;
- missing scene objectives, empty scenes, missing visual summaries;
- protagonist absent from blocking, missing character blocking, unknown
  characters, invalid attention references;
- out-of-bounds positions, layer/position contradictions, teleportation
  between scenes or from climax to ending;
- actions with unknown actors, missing targets for targeted actions, targets
  absent from the scene, out-of-scene timing, or no protagonist agency;
- three consecutive identical generic protagonist actions;
- unresolved narrative events (no actor action and no environment event);
- prop appearances out of order, wrong first appearance, holder absent from the
  scene, unexplained reappearance or ownership change, state change without an
  appearance;
- twist-related props introduced at or after the reveal;
- environment events in unknown scenes/environments or not attached to their
  scene; contradictory environment states;
- missing camera intent, focus on an absent subject, reveal scene without
  reveal/insert `needs_reveal` framing;
- missing twist clue visuals, wrong payoff scene, no evidence, evidence that
  does not point at a real prop/action/camera in the planted scene, or a clue
  visual absent from every camera required detail.

`generate_storyboard()` raises `StoryboardContractError` with an actionable
message for a legacy `schema_version: "1.0"` story instead of crashing.

## Pipeline integration

`run_pipeline.py` now:

- generates the storyboard after voice retiming so action timings match the
  final scene durations;
- saves `build/storyboard.json` and `output/storyboard.json`;
- records generator, attempts, scene/prop/event/clue counts and gate warnings in
  the manifest;
- adds a `storyboard` stage and treats it as a dry-run stop;
- keeps the downstream Blender interface unchanged. The current renderer still
  reads the Phase B story; the storyboard is the contract for Phases D–G.

The GitHub Actions workflow now verifies and uploads `storyboard.json`.

## Samples

`python3 scripts/phase_c_samples.py` generated five fixed-seed 60s samples:

| Archetype | Seed | Scenes | Props | Env events | Clue visuals | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| in_this_world | 101 | 5 | 4 | 2 | 3 | pass |
| in_this_town | 102 | 5 | 5 | 3 | 2 | pass |
| school_drama | 103 | 5 | 4 | 2 | 3 | pass |
| mystery | 104 | 5 | 4 | 3 | 3 | pass |
| comedy | 105 | 5 | 5 | 2 | 3 | pass |

Machine-readable output: `docs/PHASE_C_SAMPLES.json`.
Human-readable output: `docs/PHASE_C_SAMPLES.md`.

## Verification evidence

### Automated tests

```bash
python3 -m pytest -q
```

Result: **90 passed** after the Phase C documentation was added
(42 pre-existing + 48 Phase C storyboard tests). No existing test was removed
or weakened.

Phase C tests cover the schema round trip, coordinate bounds, action target and
timing validation, Phase B contract carry-through, valid references, event
coverage, teleportation, prop transitions, environment contradictions, camera
reveal framing, twist clue order/evidence, empty scenes, missing protagonist,
determinism, generic fallback, legacy-story rejection and every archetype at
30s and 60s.

### Fuzz check

Local sweep over 3 durations (30/50/60s) × 5 seeds × 12 archetypes = **180
generated stories**. Result: **0 storyboard failures**; 174 passed on the first
curated attempt and 6 used the generic attempt.

### Real pipeline stage

```bash
python3 run_pipeline.py --mode preview --duration 30 --seed 7 \
  --stage storyboard --no-allow-network --output-dir output_c_test
```

Result: passed. Voice retiming produced `31.316s`; the saved storyboard used the
same duration and re-validated with **0 issues**. It contained 5 scenes,
3 props, 1 environment event, 3 twist clue visuals, and canonical action timings
inside each retimed scene.

### GitHub Actions preview

Real workflow run **48266533506** completed successfully:

- URL: https://github.com/loobah18-arch/roblox-story-shorts/actions/runs/48266533506
- Trigger: `workflow_dispatch`, `mode=preview`, `duration=60`, `seed=104`,
  `topic=random`
- Started `2026-12-09T09:01:42Z`, completed `2026-12-09T09:48:08Z`
- Artifact downloaded locally to
  `build/downloaded_48266533506/roblox-short-preview-4/`; it contains
  `final_short.mp4`, `cover.png`, `story.json`, `storyboard.json`,
  `words.json`, `manifest.json`, `quality_report.json` and
  `reference_analysis.json`. The MP4 is not committed.
- Story: "I Found a Door in My Bedroom That Shouldn't Exist" (`fantasy`
  archetype selected by seed). Edge TTS retimed it to `50.944s` with
  `verified_ratio=1.0` over 132 words; 68 Bangers captions were generated.
- Manifest storyboard stage: `storyboard-generic`, attempt 2, 5 scenes,
  4 props, 2 environment events, 2 twist clues, `passed=true`, no warnings.
  Re-validating the downloaded `story.json` + `storyboard.json` locally also
  returned `passed=true` with 0 issues and 0 warnings.
- Blender rendered 764/764 expected frames (Cycles, preview settings).

Downloaded MP4 verified with ffprobe:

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

QC report: `passed=true`, 0 issues, 0 warnings; no black/freeze/silence
intervals; mean volume `-17.8 dB`, max `-1.3 dB`.

Frame inspection was limited to six extracted stills (1s, 10s, 20s, 30s, 40s,
49s) assembled into a local contact sheet for this report; the full motion
video was not watched frame-by-frame. The stills show the blocky character,
changing expressions and burned-in captions, but many frames are extreme
close-ups/crops and the door/guitar/diary props are not clearly readable in the
samples. One sampled caption at 20s has low contrast over a grey platform.
This is the expected Phase C limitation: the current renderer does not consume
`storyboard.json` yet, so the run proves the pipeline + storyboard artifact,
not improved visual storytelling. No Blender result is claimed from local
execution, because Blender is not installed on the phone.

## Honest limitations

- The current Blender renderer does **not** consume `storyboard.json` yet.
  Phase C is a validated planning contract, not a new visual rendering system.
  Phases D–G are where blocking, props, events and camera intent become frames.
- Camera intent is semantic metadata; it does not move a real camera in this
  phase.
- Visual quality was judged only from six extracted frames from the preview
  MP4 plus the five data samples; the full motion video was not watched.
- Curated hints cover the built-in templates. Provider stories use the generic
  narration/lexicon fallback, which is valid but less specific.
- The gate validates plan coherence, not taste. A technically valid plan can
  still be cinematically dull; that remains a later-phase concern.

## Next phase

Phase D should teach the Blender scene builder to consume the storyboard
contract: staged positions/layers, prop placeholders, environment events and
camera intent. That is intentionally not started here.
