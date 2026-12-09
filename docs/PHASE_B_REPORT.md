# Phase B — Narrative Intelligence Report

Date: 2026-12-09
Scope: story engine and data contract only. Phase C was not started.

## What Phase B set out to prove

Phase A found that the pipeline could render a coherent short but that its story
layer was thin: template text had no explicit premise, objective, obstacle,
escalation logic, causal chain, or foreshadowing, and template selection ignored
the requested archetype. Phase B adds a real narrative contract and a validation
gate before any renderer runs.

The goal is not "an LLM writes better prose". The goal is that every story the
pipeline accepts can answer:

1. What is the premise?
2. Who is the protagonist and what do they want?
3. What blocks them, and what do they lose if they fail?
4. What does each scene change, and why does it happen?
5. Which earlier clues make the twist fair?
6. Does the ending resolve the conflict without an uncaused event?

If those answers are missing, the story is rejected and the generator falls back
to a deterministic template.

## Architecture changes

### New module: `src/narrative.py`

This module is intentionally free of Blender, audio and subtitle dependencies. It
owns five concerns:

- canonical archetype names and legacy aliases;
- deterministic topic scoring and archetype rotation;
- duration-aware narration budgets;
- measured-speech helpers for real `words.json` timings;
- the narrative validation gate (`NarrativeReport`, `NarrativeError`).

### Data contract: `src/models.py`

New models:

- `NarrativeEvent` — `what`, `why`, `cause_scene`, `actor`, `decision`,
  `change`, `next`.
- `TwistClue` — `clue`, `planted_scene`, `payoff_scene`.
- `Twist` — `reveal`, `reveal_scene`, `clues`, `resolves_conflict`.

New `Scene` intent fields (ignored by the current renderer, used by later phases):

- `purpose`
- `decision`
- `consequence`

New `Story` fields:

- `narrative_archetype`
- `premise`, `protagonist_id`, `objective`, `obstacle`, `stakes`, `resolution`
- `twist`
- `narrative_events`
- `narration_budget_words`, `narration_wpm`

Schema version is now `1.1`. The fields are optional at the Pydantic level so a
Phase A `story.json` (`schema_version: "1.0"`) still loads; the narrative gate
then rejects it for new generation until it is upgraded.

Cross-reference validation also rejects:

- a `protagonist_id` that is not a character;
- an event that references an unknown scene or actor;
- an event whose cause is not an earlier scene;
- a clue planted at or after the twist reveal;
- duplicate or out-of-order scenes (existing behaviour).

### Configuration: `src/config.py`

New `NarrationSettings` / `NARRATION_*` environment variables:

| Variable | Default | Meaning |
| --- | ---: | --- |
| `NARRATION_WPM` | `178` | natural speaking speed |
| `NARRATION_MIN_RATE_PERCENT` | `-10` | slowest TTS rate (Edge clamp) |
| `NARRATION_PAUSE_RATIO` | `0.08` | time reserved for pauses / visuals |
| `NARRATION_MIN_WORD_RATIO` | `0.78` | hard minimum relative to budget |
| `NARRATION_MAX_WORD_RATIO` | `1.10` | hard maximum relative to budget |

### Generator integration: `src/story_generator.py`

- `generate_story()` now selects an archetype/template before calling a provider.
- The provider prompt receives the archetype and the exact spoken-word budget.
- Provider output is assembled into the new contract and passed through
  `validate_narrative()`. A provider story that fails the gate is discarded and
  the pipeline falls back to Pollinations and then to a deterministic template.
- Template stories are trimmed with the duration-aware budget. Trimming prefers
  whole sentences; it only uses an ellipsis when a short preview would otherwise
  lose its beat.
- `build_from_template()` accepts an explicit archetype, recent history, a
  policy and a pre-selected template.
- `list_archetypes()` now returns the twelve canonical names.

### Templates: `src/story_templates.py`

- Template version is `2.0`.
- Legacy archetypes were normalised:
  - `funny_misunderstanding` → `comedy`
  - `emotional` → `emotional_story`
  - `unexpected_twist` → `unexpected_consequences`
- A new original `secret_identity` template (`secret_dev`) was added. Without it,
  one of the twelve required archetypes had no offline fallback.
- Every template now has a `NARRATIVE_CONTRACTS` entry with premise, protagonist,
  objective, obstacle, stakes, resolution, five causal events, and a twist with
  clues planted strictly before the reveal.
- Two pre-existing twists (`bedroom_door`, `never_say_no`) had a clue in the same
  scene as their reveal. Those contracts were corrected rather than weakening the
  gate.

### Sample tooling

`scripts/phase_b_samples.py` generates five fixed-seed 60s stories and writes:

- `docs/PHASE_B_SAMPLES.json` (full structured data)
- `docs/PHASE_B_SAMPLES.md` (human-readable review)

It uses only built-in templates; no network or paid API is required.

## Narration budget

The budget deliberately separates **spoken narration time** from total video
time. Pauses and visual-only beats are not forced to carry words.

```
effective_wpm = wpm * (1 + min_rate_percent / 100)      # 178 * 0.9 = 160.2
speech_seconds = target_duration * (1 - pause_ratio)    # 8% pause reserve
words = round(speech_seconds * effective_wpm / 60)
```

Resulting windows:

| Target | Ideal words | Minimum (0.78) | Maximum (1.10) |
| ---: | ---: | ---: | ---: |
| 30s | 74 | 58 | 81 |
| 50s | 123 | 96 | 135 |
| 60s | 147 | 115 | 162 |

`spoken_words()` counts narration plus dialogue, because both consume TTS time.
When `words.json` exists, `measured_speech_seconds()` reports both the full span
(first word start → last word end) and the union of speech intervals, so pauses
are visible instead of being hidden in a single duration number. A measured span
more than 2% over the target is rejected.

## Archetype rotation

The twelve canonical archetypes are:

`in_this_world`, `in_this_town`, `school_drama`, `friendship_betrayal`,
`poor_vs_rich`, `mystery`, `comedy`, `emotional_story`, `fantasy`,
`social_experiment`, `unexpected_consequences`, `secret_identity`.

Selection priority:

1. **Explicit archetype** requested by the operator.
2. **Topic relevance** — a topic alias or keyword match always beats rotation, so
   a locker story does not become a comedy merely because comedy is next.
3. **Deterministic rotation** across the canonical order, avoiding the two most
   recently used archetypes when more than three are available.

Rotation is seeded and reproducible. A tiny JSON history (`recent` + `counts`) can
be configured with `ARCHETYPE_STATE_PATH` (always) or `ARCHETYPE_STATE=1` inside
`config.build_dir`. The gate also rejects an immediate repeat when the caller
passes `recent_archetypes`.

GitHub Actions starts from a fresh workspace, so a file-based history does not
survive between workflow runs by itself. CI therefore relies on the seed-derived
rotation; the state file is for local or persisted-runner use.

## Validation gate

`validate_narrative()` produces a `NarrativeReport` with `passed`, `checks`,
`issues`, `warnings`, `budget`, `spoken_words`, and optional measured timings.
It rejects:

- an unsupported / unknown archetype, or an immediate repeat;
- missing premise, objective, obstacle, stakes or resolution;
- a protagonist id that is not a character or not marked `protagonist`;
- fewer than five scenes, more than eight, or fewer than five for 50–60s;
- a missing hook/context/escalation/climax/ending, or escalation after climax;
- a protagonist absent from a scene;
- a scene with too little narration, no purpose, or no consequence;
- fewer than two protagonist decisions in scenes or causal events;
- events that do not map one-to-one onto scenes, or a later event with no earlier
  cause;
- a missing twist, a twist with no clue, a clue not planted before the reveal, or
  a twist that does not resolve the conflict;
- narration outside the duration window;
- measured narration that overruns the target or leaves too little story;
- contradictory references (also enforced by Pydantic).

Every failure includes an actionable message. Repeated checks on the same key are
ANDed, so one broken scene cannot be hidden by a later scene that passes.

## Test results

Command:

```bash
python3 -m pytest -q
```

Result at the time of writing: **42 passed** (5 historical tests + 37 narrative
tests).

Coverage added in `tests/test_narrative.py`:

- canonical archetype names, aliases and full template coverage;
- complete narrative contracts for every template;
- legacy `1.0` fixture loads and fails the new contract;
- generated contract fields, protagonist role and scene intent;
- causal questions, cause ordering, actor validity, protagonist agency;
- character consistency and decision count;
- foreshadowing order and twist resolution;
- rejection of broken causes, missing protagonist, empty scenes, missing
  objective/resolution, absent agency, repeated archetypes, invalid references;
- narration windows for 30/50/60s;
- narration too long, measured narration fit/overrun, duration filtering;
- rotation determinism, no immediate repeat, topic relevance priority, explicit
  override, unknown archetype rejection;
- same-seed determinism;
- incomplete AI story rejected by the gate;
- invalid AI story and provider exception both fall back to a valid template;
- direct template build without network.

Additional manual fuzz check (not a committed test):

- 3 durations × 10 seeds × 12 explicit archetypes = 360 generated stories;
- 0 failures, 0 scenes below six words, 0 ellipses at 50s or 60s.

## Five sample stories

Generated by `python3 scripts/phase_b_samples.py` (fixed seeds, 60s, offline):

| Archetype | Seed | Title | Spoken words | Budget | Gate |
| --- | ---: | --- | ---: | ---: | --- |
| In This World | 101 | In This World, Your Shadow Shows Your Future | 135 | 147 | pass |
| In This Town | 102 | The Town Where Laughing Is the Law | 117 | 147 | pass |
| School Drama | 103 | The New Kid Had One Rule: Never Say No | 132 | 147 | pass |
| Mystery | 104 | Locker 13 Was Never Supposed to Open | 136 | 147 | pass |
| Comedy | 105 | My Little Brother Sold My Secret for 5 Robux | 138 | 147 | pass |

Full text, premises, clues and causal events are in
[`PHASE_B_SAMPLES.md`](PHASE_B_SAMPLES.md).

### Honest evaluation of the samples

Strengths observed by reading the generated text:

- Each story now has a stated want, a concrete blocker, and stakes that fit the
  archetype (identity, a parent, a sibling, a friend, a school reputation).
- The twist is prepared by at least two earlier clues and the reveal scene is
  before the ending.
- The protagonist makes decisions that change the situation rather than merely
  narrating it.
- The causal event chain is complete and each event has an earlier cause.
- The stories fit the spoken budget without ellipses at 50s/60s.

Weaknesses that remain:

- These are still template stories. They share a five-scene rhythm and a
  first-person "I" voice; they are coherent, not surprising in structure.
- Some template dialogue is deliberately sparse; visual acting still has to carry
  more than the text.
- The comedy sample depends on a mild misunderstanding; it is family-friendly but
  not a strong joke engine.
- No visual quality claim is made here: no Blender render was run in Phase B, and
  this environment cannot watch the video.
- The `secret_identity` sample is not part of the required five, but it is covered
  by tests and the template set.
- `src/sfx_generator.MUSIC_FOR_ARCHETYPE` was intentionally left untouched (Phase
  B is not an audio change). The canonical names `comedy`, `emotional_story` and
  `secret_identity` therefore fall back to the generic `marimba` bed until the
  later audio phase adds explicit mappings.

## Files changed

- `src/models.py` — new narrative models/fields and cross-reference checks.
- `src/narrative.py` — new narrative engine, budget, rotation, gate.
- `src/config.py` — `NarrationSettings` and `NARRATION_*` env wiring.
- `src/story_generator.py` — budget-aware prompt/assembly, gate integration,
  rotation-aware selection, safer trimming.
- `src/story_templates.py` — canonical archetypes, thirteen templates, contracts,
  `secret_identity`.
- `tests/test_narrative.py` — new test suite.
- `tests/fixtures/legacy_story_v1.json` — real Phase A story fixture.
- `scripts/phase_b_samples.py` — reproducible sample generator.
- `docs/PHASE_B_SAMPLES.json`, `docs/PHASE_B_SAMPLES.md` — sample evidence.
- `PROJECT_STATUS.md`, `IMPLEMENTATION_PLAN.md`, `TEST_REPORT.md`, `README.md` —
  status and contract documentation.

## Explicitly out of scope in Phase B

- No Blender, camera, renderer, audio or subtitle implementation was changed.
- No Phase C work was started.
- No claim of a new rendered video. The last rendered artifact remains the Phase
  A preview run `48246517034`; its numbers are unchanged.

## Commit

Phase B implementation commit: `54d2c9807dde25e21437c7f3aac71b5f26c7503c`
(`feat(narrative): add Phase B story contract, gate, rotation and budgets`).

The documentation follow-up that records this hash is a separate commit on
`main`, so `git log` shows both.
