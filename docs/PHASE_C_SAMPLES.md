# Phase C storyboard samples

Generated deterministically with `python3 scripts/phase_c_samples.py`.
All five use the real Phase B stories (no network, no paid API), target 60s,
and pass the Phase C storyboard gate before writing.

Coordinate system: stage metres, x ∈ [-6, 6], y ∈ [-3.5, 3.5];
facing 0° = toward the audience, 90° = stage right, 180° = upstage,
270° = stage left; foreground `y >= 1.0`, midground `-1.0 < y < 1.0`,
background `y <= -1.0`.

| Archetype | Seed | Title | Scenes | Props | Env events | Clue visuals | Gate |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| in_this_world | 101 | In This World, Your Shadow Shows Your Future | 5 | 4 | 2 | 3 | pass |
| in_this_town | 102 | The Town Where Laughing Is the Law | 5 | 5 | 3 | 2 | pass |
| school_drama | 103 | The New Kid Had One Rule: Never Say No | 5 | 4 | 2 | 3 | pass |
| mystery | 104 | Locker 13 Was Never Supposed to Open | 5 | 4 | 3 | 3 | pass |
| comedy | 105 | My Little Brother Sold My Secret for 5 Robux | 5 | 5 | 2 | 3 | pass |

## In This World — In This World, Your Shadow Shows Your Future

- Archetype: `in_this_world`
- Seed: `101`
- Generator: `storyboard-hints` (attempt 1)
- Protagonist: `finn`
- Twist reveal scene: `3`

### Scenes

#### 0. hook — Finn's shadow and the change it causes

- Environment: `square_shadow`
- Audience understanding: Finn's shadow shows no future while other shadows show theirs.
- Visual objective: Show Finn's shadow shows no future while other shadows show theirs through a visible action, not narration alone
- Change: His identity becomes a problem.
- Relation to previous: Opening image: establish the world, protagonist and problem.
- Relation to next: Sets up scene 1 ('No Future'): Sports, games, and being loud all fail; Finn hides at home.

Blocking:
- `finn` (midground, facing 0.0°): (-1.6, 0.35) → (-2.0, -0.4), attention `finn_shadow`, emotion `sad`

Actions:
- `act_s0_0` finn stand → `scene` (0.3–2.0s): Finn's shadow shows no future while other shadows show theirs.

Camera: insert on `prop:finn_shadow`
- Visible props: `finn_shadow`, `crown`
- Visual summary: Finn stands. Camera: insert on prop:finn_shadow

#### 1. context — Finn's shadow and the change it causes

- Environment: `square_shadow`
- Audience understanding: Sports, games, and being loud all fail; Finn hides at home.
- Visual objective: Show Sports, games, and being loud all fail; Finn hides at home through a visible action, not narration alone
- Change: He isolates himself.
- Relation to previous: Follows scene 0 ('The Empty Shadow'): His identity becomes a problem.
- Relation to next: Sets up scene 2 ('The Roof'): Sage gets stuck on the roof; every shadow points away, but Finn's climbs.

Blocking:
- `finn` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `finn_shadow`, emotion `shocked`
- `sage` (midground, facing 261.5°): (1.7, 0.15) → (1.7, 0.15), attention `finn`, emotion `sad`

Actions:
- `act_s1_0` finn look → `scene` (0.6–4.0s): Sports, games, and being loud all fail; Finn hides at home.
- `act_s1_1` sage react → `finn_shadow` (5.0–7.4s): Show Sage reacting to Finn

Camera: insert on `prop:finn_shadow`
- Visible props: `finn_shadow`
- Visual summary: Finn looks. Camera: insert on prop:finn_shadow

#### 2. escalation — Finn's shadow and the change it causes

- Environment: `house_shadow`
- Audience understanding: Sage gets stuck on the roof; every shadow points away, but Finn's climbs.
- Visual objective: Show Sage gets stuck on the roof; every shadow points away, but Finn's climbs through a visible action, not narration alone
- Change: He acts without a promised future.
- Relation to previous: Follows scene 1 ('No Future'): He isolates himself.
- Relation to next: Sets up scene 3 ('The Dare'): Finn pulls Sage through the window and his shadow smiles.

Blocking:
- `finn` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `finn_shadow`, emotion `happy`
- `sage` (midground, facing 261.5°): (1.7, 0.15) → (1.7, 0.15), attention `finn`, emotion `shocked`

Actions:
- `act_s2_0` finn reach → `finn_shadow` (1.2–8.0s): Sage gets stuck on the roof; every shadow points away, but Finn's climbs.
- `act_s2_1` sage react → `finn_shadow` (10.0–14.8s): Show Sage reacting to Finn

Camera: insert on `prop:finn_shadow`
- Visible props: `finn_shadow`, `roof_edge`, `window`
- Environment events: `ev_shadow_climb`
- Visual summary: Finn reaches for Finn's shadow. Finn's shadow peels off the ground and climbs the wall ahead of him.. Camera: insert on prop:finn_shadow

#### 3. climax — Finn's shadow and the change it causes

- Environment: `house_shadow`
- Audience understanding: Finn pulls Sage through the window and his shadow smiles.
- Visual objective: Show Finn pulls Sage through the window and his shadow smiles through a visible action, not narration alone
- Change: His shadow shows a future.
- Relation to previous: Follows scene 2 ('The Roof'): He acts without a promised future.
- Relation to next: Sets up scene 4 ('Still Moving'): The shadow now moves ahead of Finn.

Blocking:
- `finn` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `finn_shadow`, emotion `happy`
- `sage` (midground, facing 278.0°): (1.7, 0.15) → (-1.65, -0.45), attention `finn`, emotion `happy`

Actions:
- `act_s3_0` finn pull → `finn_shadow` (0.9–6.0s): Finn pulls Sage through the window and his shadow smiles.
- `act_s3_1` sage react → `finn_shadow` (7.5–11.1s): Show Sage reacting to Finn

Camera: insert on `prop:finn_shadow`
- Visible props: `finn_shadow`, `roof_edge`, `window`
- Environment events: `ev_shadow_smile`
- Visual summary: Finn pulls Finn's shadow. The shadow turns its head and smiles at Finn.. Camera: insert on prop:finn_shadow. Reveal: The shadow was not empty because Finn had no future. It was waiting for the moment he chose courage.

#### 4. ending — Finn's shadow and the change it causes

- Environment: `square_shadow`
- Audience understanding: The shadow now moves ahead of Finn.
- Visual objective: Show The shadow now moves ahead of Finn through a visible action, not narration alone
- Change: He accepts uncertainty.
- Relation to previous: Follows scene 3 ('The Dare'): His shadow shows a future.
- Relation to next: Closing image: resolve the conflict and show the new normal.

Blocking:
- `finn` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `finn_shadow`, emotion `happy`
- `sage` (midground, facing 278.0°): (-1.65, -0.45) → (-1.65, -0.45), attention `finn`, emotion `happy`

Actions:
- `act_s4_0` finn look → `scene` (0.6–4.0s): The shadow now moves ahead of Finn.
- `act_s4_1` sage react → `finn_shadow` (5.0–7.4s): Show Sage reacting to Finn

Camera: wide on `environment:square_shadow`
- Extra angle: insert on `prop:finn_shadow` (Insert on Finn's shadow to anchor the story object)
- Visible props: `finn_shadow`
- Visual summary: Finn looks. Camera: wide on environment:square_shadow

### Props

- `finn_shadow` — Finn's shadow (critical, first scene 0, holder `finn`, twist-related True)
  - Scene 0: holder `finn`, state "copies Finn exactly", transition "Taken up by finn."
  - Scene 1: holder `finn`, state "still empty", transition ""
  - Scene 2: holder `finn`, state "climbs ahead of Finn", transition ""
  - Scene 3: holder `finn`, state "smiles", transition ""
  - Scene 4: holder `finn`, state "moves before Finn does", transition ""
- `roof_edge` — Roof edge (critical, first scene 2, holder `None`, twist-related False)
  - Scene 2: holder `None`, state "Sage stranded", transition ""
  - Scene 3: holder `None`, state "Sage pulled clear", transition ""
- `window` — Upstairs window (supporting, first scene 2, holder `None`, twist-related False)
  - Scene 2: holder `None`, state "too far below the roof", transition ""
  - Scene 3: holder `None`, state "open with both siblings inside", transition ""
- `crown` — The rich kid's shadow crown (background, first scene 0, holder `None`, twist-related False)
  - Scene 0: holder `None`, state "worn by another kid's shadow", transition ""

### Environment events

- `ev_shadow_climb` scene 2 (environment_transform, affects `house_shadow`): Finn's shadow peels off the ground and climbs the wall ahead of him. → shadow_climbing
- `ev_shadow_smile` scene 3 (environment_transform, affects `house_shadow`): The shadow turns its head and smiles at Finn. → shadow_smiling

### Twist clue visuals

- Scene 0 → payoff 3: Finn's shadow copies him exactly while other kids' shadows wear crowns and trophies.
  - Evidence: prop:finn_shadow, action:act_s0_0, camera:cam_s0_0
- Scene 1 → payoff 3: Sage glances at Finn's flat shadow and says it is just late.
  - Evidence: prop:finn_shadow, action:act_s1_0, camera:cam_s1_0
- Scene 2 → payoff 3: When Sage is trapped, Finn's shadow reaches the wall first and climbs.
  - Evidence: prop:finn_shadow, action:act_s2_0, camera:cam_s2_0

## In This Town — The Town Where Laughing Is the Law

- Archetype: `in_this_town`
- Seed: `102`
- Generator: `storyboard-hints` (attempt 1)
- Protagonist: `milo`
- Twist reveal scene: `4`

### Scenes

#### 0. hook — Neighbour streetlamp and the change it causes

- Environment: `town_evening`
- Audience understanding: Milo explains the laughing law and his mom's silence.
- Visual objective: Show Milo explains the laughing law and his mom's silence through a visible action, not narration alone
- Change: A town legend becomes a family emergency.
- Relation to previous: Opening image: establish the world, protagonist and problem.
- Relation to next: Sets up scene 1 ('Fake Laughs'): The street practises fake laughs while Mom hides.

Blocking:
- `milo` (midground, facing 208.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `streetlamp`, emotion `sad`
- `mom` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `milo`, emotion `shocked`

Actions:
- `act_s0_0` milo react → `scene` (0.3–2.0s): Milo explains the laughing law and his mom's silence.
- `act_s0_1` mom react → `streetlamp` (2.5–3.7s): Show Milo's Mom reacting to Milo

Camera: insert on `prop:streetlamp`
- Visible props: `streetlamp`
- Visual summary: Milo reacts. Camera: insert on prop:streetlamp

#### 1. context — Mayor's box and the change it causes

- Environment: `town_evening`
- Audience understanding: The street practises fake laughs while Mom hides.
- Visual objective: Show The street practises fake laughs while Mom hides through a visible action, not narration alone
- Change: He doubts the rule.
- Relation to previous: Follows scene 0 ('The Rule'): A town legend becomes a family emergency.
- Relation to next: Sets up scene 2 ('The Night I Refused'): Milo refuses; a neighbour becomes a lamp and the mayor threatens them.

Blocking:
- `milo` (midground, facing 138.4°): (-1.6, 0.35) → (-1.6, 0.35), attention `mayor_box`, emotion `shocked`
- `mom` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `milo`, emotion `sad`
- `mayor` (midground, facing 305.5°): (0.15, -0.9) → (0.15, -0.9), attention `milo`, emotion `sad`

Actions:
- `act_s1_0` milo look → `scene` (0.6–4.0s): The street practises fake laughs while Mom hides.
- `act_s1_1` mom react → `mayor_box` (5.0–7.4s): Show Milo's Mom reacting to Milo

Camera: insert on `prop:mayor_box`
- Visible props: `mayor_box`, `curtains`
- Visual summary: Milo looks. Camera: insert on prop:mayor_box

#### 2. escalation — Neighbour streetlamp and the change it causes

- Environment: `town_evening`
- Audience understanding: Milo refuses; a neighbour becomes a lamp and the mayor threatens them.
- Visual objective: Show Milo refuses; a neighbour becomes a lamp and the mayor threatens them through a visible action, not narration alone
- Change: The town starts going dark.
- Relation to previous: Follows scene 1 ('Fake Laughs'): He doubts the rule.
- Relation to next: Sets up scene 3 ('The Worst Joke'): Mom tells a terrible dad joke; Milo laughs, then she laughs, then the street laughs.

Blocking:
- `milo` (midground, facing 97.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `streetlamp`, emotion `happy`
- `mayor` (midground, facing 305.5°): (0.15, -0.9) → (0.15, -0.9), attention `milo`, emotion `shocked`
- `mom` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `milo`, emotion `shocked`

Actions:
- `act_s2_0` milo turn → `scene` (1.2–8.0s): Milo refuses; a neighbour becomes a lamp and the mayor threatens them.
- `act_s2_1` mayor react → `streetlamp` (10.0–14.8s): Show Mayor Bell reacting to Milo

Camera: tracking on `character:milo`
- Extra angle: insert on `prop:streetlamp` (Insert on Neighbour streetlamp to anchor the story object)
- Visible props: `streetlamp`, `groceries`
- Environment events: `ev_lights_flicker`, `ev_neighbour_lamp`
- Visual summary: Milo turns. The streetlights stutter and dim as the rule reacts to the refusal.. Camera: tracking on character:milo

#### 3. climax — The terrible dad joke and the change it causes

- Environment: `home_night`
- Audience understanding: Mom tells a terrible dad joke; Milo laughs, then she laughs, then the street laughs.
- Visual objective: Show Mom tells a terrible dad joke; Milo laughs, then she laughs, then the street laughs through a visible action, not narration alone
- Change: Lamps turn back into people.
- Relation to previous: Follows scene 2 ('The Night I Refused'): The town starts going dark.
- Relation to next: Sets up scene 4 ('Not Laughing Alone'): Milo explains the rule was about not laughing alone.

Blocking:
- `milo` (midground, facing 85.7°): (-1.6, 0.35) → (-1.6, 0.35), attention `joke`, emotion `happy`
- `mom` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `milo`, emotion `happy`

Actions:
- `act_s3_0` mom interact_prop → `joke` (0.9–6.0s): Mom tells a terrible dad joke; Milo laughs, then she laughs, then the street laughs.
- `act_s3_1` milo react → `joke` (7.5–11.1s): Show Milo reacting to Milo's Mom

Camera: reveal on `prop:joke`
- Extra angle: reaction on `character:milo` (Reaction shot on Milo watching Milo's Mom)
- Visible props: `joke`
- Environment events: `ev_street_laugh`
- Visual summary: Milo's Mom opens The terrible dad joke. Warm light spreads down the street and lamp posts soften back into people.. Camera: reveal on prop:joke

#### 4. ending — The terrible dad joke and the change it causes

- Environment: `town_evening`
- Audience understanding: Milo explains the rule was about not laughing alone.
- Visual objective: Show Milo explains the rule was about not laughing alone through a visible action, not narration alone
- Change: Grief becomes shared joy.
- Relation to previous: Follows scene 3 ('The Worst Joke'): Lamps turn back into people.
- Relation to next: Closing image: resolve the conflict and show the new normal.

Blocking:
- `milo` (midground, facing 80.9°): (-1.6, 0.35) → (-1.6, 0.35), attention `joke`, emotion `happy`
- `mom` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `milo`, emotion `happy`

Actions:
- `act_s4_0` milo look → `scene` (0.6–4.0s): Milo explains the rule was about not laughing alone.
- `act_s4_1` mom react → `joke` (5.0–7.4s): Show Milo's Mom reacting to Milo

Camera: insert on `prop:joke`
- Visible props: `joke`
- Visual summary: Milo looks. Camera: insert on prop:joke. Reveal: The law was never about laughing on command. It was a warning against laughing alone, and real shared laughter restores people.

### Props

- `streetlamp` — Neighbour streetlamp (critical, first scene 0, holder `None`, twist-related True)
  - Scene 0: holder `None`, state "a rumoured transformation", transition ""
  - Scene 2: holder `None`, state "a person turned into a lamp post", transition "Off-screen between scenes 0 and 2; reintroduced here."
- `groceries` — Dropped groceries (supporting, first scene 2, holder `None`, twist-related False)
  - Scene 2: holder `None`, state "hanging from a lamp-post hand", transition ""
- `mayor_box` — Mayor's box (supporting, first scene 1, holder `mayor`, twist-related False)
  - Scene 1: holder `mayor`, state "used as a podium", transition "Taken up by mayor."
- `curtains` — Closed curtains (supporting, first scene 1, holder `None`, twist-related False)
  - Scene 1: holder `None`, state "shut tight", transition ""
- `joke` — The terrible dad joke (critical, first scene 3, holder `mom`, twist-related True)
  - Scene 3: holder `mom`, state "told for the first time", transition "Taken up by mom."
  - Scene 4: holder `mom`, state "retold every night", transition ""

### Environment events

- `ev_lights_flicker` scene 2 (lights_off, affects `town_evening`): The streetlights stutter and dim as the rule reacts to the refusal. → streetlights_flickering
- `ev_neighbour_lamp` scene 2 (environment_transform, affects `town_evening`): The neighbour stiffens into a lamp post, groceries still swinging from one arm. → neighbour_is_lamp_post
- `ev_street_laugh` scene 3 (environment_transform, affects `town_evening`): Warm light spreads down the street and lamp posts soften back into people. → town_laughing_together

### Twist clue visuals

- Scene 0 → payoff 4: Mom stands apart in the doorway, face flat, while the street laughs around her.
  - Evidence: prop:streetlamp, action:act_s0_0, camera:cam_s0_0
- Scene 1 → payoff 4: Mom sits alone behind closed curtains as the street practises its fake laugh outside.
  - Evidence: prop:mayor_box, action:act_s1_0, camera:cam_s1_0

## School Drama — The New Kid Had One Rule: Never Say No

- Archetype: `school_drama`
- Seed: `103`
- Generator: `storyboard-hints` (attempt 1)
- Protagonist: `kai`
- Twist reveal scene: `2`

### Scenes

#### 0. hook — Ren's lunch and the change it causes

- Environment: `school_ren`
- Audience understanding: Ren agrees to every dare and insult; Kai tells him to say no.
- Visual objective: Show Ren agrees to every dare and insult; Kai tells him to say no through a visible action, not narration alone
- Change: Kai becomes curious.
- Relation to previous: Opening image: establish the world, protagonist and problem.
- Relation to next: Sets up scene 1 ('The Dare'): Ren admits he cannot say no and mentions his little brother.

Blocking:
- `ren` (midground, facing 0.0°): (-1.6, 0.35) → (-2.0, -0.4), attention `kai`, emotion `neutral`
- `kai` (midground, facing 183.6°): (-1.6, 0.35) → (-1.6, 0.35), attention `lunch_bag`, emotion `sad`
- `dex2` (midground, facing 3.6°): (0.15, -0.9) → (-1.65, -0.45), attention `kai`, emotion `neutral`

Actions:
- `act_s0_0` kai receive → `lunch_bag` (0.3–2.0s): Ren agrees to every dare and insult; Kai tells him to say no.
- `act_s0_1` ren react → `lunch_bag` (2.5–3.7s): Show Ren reacting to Kai

Camera: insert on `prop:lunch_bag`
- Visible props: `lunch_bag`
- Visual summary: Kai receives it from Ren's lunch. Camera: insert on prop:lunch_bag

#### 1. context — Ren and the change it causes

- Environment: `class_ren`
- Audience understanding: Ren admits he cannot say no and mentions his little brother.
- Visual objective: Show Ren admits he cannot say no and mentions his little brother through a visible action, not narration alone
- Change: Kai sees the fear.
- Relation to previous: Follows scene 0 ('The New Kid'): Kai becomes curious.
- Relation to next: Sets up scene 2 ('The House'): Ren's house catches fire; the town reveals he raises his brother alone.

Blocking:
- `ren` (midground, facing 0.0°): (-2.0, -0.4) → (-2.0, -0.4), attention `kai`, emotion `sad`
- `kai` (midground, facing 208.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `scene`, emotion `sad`

Actions:
- `act_s1_0` ren react → `scene` (0.6–4.0s): Ren admits he cannot say no and mentions his little brother.
- `act_s1_1` kai react → `scene` (5.0–7.4s): Show Kai reacting to Ren

Camera: closeup on `character:kai`
- Extra angle: reaction on `character:kai` (Reaction shot on Kai watching Ren)
- Visual summary: Ren reacts. Camera: closeup on character:kai

#### 2. escalation — Kai and the change it causes

- Environment: `school_ren`
- Audience understanding: Ren's house catches fire; the town reveals he raises his brother alone.
- Visual objective: Show Ren's house catches fire; the town reveals he raises his brother alone through a visible action, not narration alone
- Change: The town rallies.
- Relation to previous: Follows scene 1 ('The Dare'): Kai sees the fear.
- Relation to next: Sets up scene 3 ('You Can Say No'): Kai tells Ren he can say no; Ren says it and cries.

Blocking:
- `ren` (midground, facing 0.0°): (-2.0, -0.4) → (-2.0, -0.4), attention `kai`, emotion `sad`
- `kai` (midground, facing 208.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `scene`, emotion `crying`
- `dex2` (midground, facing 3.6°): (-1.65, -0.45) → (-1.65, -0.45), attention `kai`, emotion `sad`

Actions:
- `act_s2_0` kai pull → `ren` (1.2–8.0s): Ren's house catches fire; the town reveals he raises his brother alone.
- `act_s2_1` ren react → `scene` (10.0–14.8s): Show Ren reacting to Kai

Camera: reveal on `character:kai`
- Environment events: `ev_house_fire`
- Visual summary: Kai pulls Ren. Smoke climbs behind the school fence and red light washes over the street.. Camera: reveal on character:kai. Reveal: Ren's compliance is not weakness. It is a survival habit from raising his brother alone, and saying no feels like leaving.

#### 3. climax — Park bench and the change it causes

- Environment: `park_ren`
- Audience understanding: Kai tells Ren he can say no; Ren says it and cries.
- Visual objective: Show Kai tells Ren he can say no; Ren says it and cries through a visible action, not narration alone
- Change: He learns boundaries are safe.
- Relation to previous: Follows scene 2 ('The House'): The town rallies.
- Relation to next: Sets up scene 4 ('Still Learning'): Ren says no to small things and the group cheers.

Blocking:
- `ren` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `kai`, emotion `crying`
- `kai` (midground, facing 0.0°): (-1.6, 0.35) → (0.4, 0.5), attention `park_bench`, emotion `happy`
- `dex2` (midground, facing 65.1°): (-1.65, -0.45) → (-1.65, -0.45), attention `kai`, emotion `crying`

Actions:
- `act_s3_0` ren sit → `scene` (0.9–6.0s): Kai tells Ren he can say no; Ren says it and cries.
- `act_s3_1` kai give → `ren` (7.5–11.1s): Show Kai reacting to Ren

Camera: reveal on `prop:park_bench`
- Extra angle: reaction on `character:kai` (Reaction shot on Kai watching Ren)
- Visible props: `park_bench`, `dinner_plate`
- Environment events: `ev_town_rallies`
- Visual summary: Ren sits. Neighbours arrive with boxes and blankets; the bully sets down a dinner plate.. Camera: reveal on prop:park_bench

#### 4. ending — Terrible sandwich and the change it causes

- Environment: `park_ren`
- Audience understanding: Ren says no to small things and the group cheers.
- Visual objective: Show Ren says no to small things and the group cheers through a visible action, not narration alone
- Change: Ren gains confidence.
- Relation to previous: Follows scene 3 ('You Can Say No'): He learns boundaries are safe.
- Relation to next: Closing image: resolve the conflict and show the new normal.

Blocking:
- `ren` (midground, facing 69.4°): (-2.0, -0.4) → (-2.0, -0.4), attention `kai`, emotion `happy`
- `kai` (midground, facing 245.1°): (0.4, 0.5) → (0.4, 0.5), attention `sandwich`, emotion `happy`
- `dex2` (midground, facing 65.1°): (-1.65, -0.45) → (-1.65, -0.45), attention `kai`, emotion `happy`

Actions:
- `act_s4_0` kai look → `scene` (0.6–4.0s): Ren says no to small things and the group cheers.
- `act_s4_1` ren react → `sandwich` (5.0–7.4s): Show Ren reacting to Kai

Camera: wide on `environment:park_ren`
- Extra angle: insert on `prop:sandwich` (Insert on Terrible sandwich to anchor the story object)
- Visible props: `sandwich`
- Visual summary: Kai looks. Camera: wide on environment:park_ren

### Props

- `lunch_bag` — Ren's lunch (critical, first scene 0, holder `ren`, twist-related True)
  - Scene 0: holder `ren`, state "taken without protest", transition "Taken up by ren."
- `park_bench` — Park bench (supporting, first scene 3, holder `None`, twist-related False)
  - Scene 3: holder `None`, state "shared by Kai and Ren", transition ""
- `dinner_plate` — Dinner plate (supporting, first scene 3, holder `dex2`, twist-related False)
  - Scene 3: holder `dex2`, state "offered awkwardly", transition "Taken up by dex2."
- `sandwich` — Terrible sandwich (background, first scene 4, holder `ren`, twist-related False)
  - Scene 4: holder `ren`, state "refused", transition "Taken up by ren."

### Environment events

- `ev_house_fire` scene 2 (fire, affects `school_ren`): Smoke climbs behind the school fence and red light washes over the street. → house_burnt
- `ev_town_rallies` scene 3 (other, affects `park_ren`): Neighbours arrive with boxes and blankets; the bully sets down a dinner plate. → town_supporting_ren

### Twist clue visuals

- Scene 0 → payoff 2: Ren's lunch is taken from his hands and he nods, fingers tightening on the empty bag.
  - Evidence: prop:lunch_bag, action:act_s0_0, camera:cam_s0_0
- Scene 1 → payoff 2: Close on Ren's trembling hands as he says he cannot, then his eyes drop to the floor.
  - Evidence: action:act_s1_0, camera:cam_s1_0
- Scene 1 → payoff 2: Ren's voice catches when he mentions his little brother and the only person he has cared for.
  - Evidence: action:act_s1_0, camera:cam_s1_0

## Mystery — Locker 13 Was Never Supposed to Open

- Archetype: `mystery`
- Seed: `104`
- Generator: `storyboard-hints` (attempt 1)
- Protagonist: `nia`
- Twist reveal scene: `3`

### Scenes

#### 0. hook — Locker 13 and the change it causes

- Environment: `locker_hall`
- Audience understanding: Locker thirteen opens for Nia.
- Visual objective: Show Locker thirteen opens for Nia through a visible action, not narration alone
- Change: A school legend becomes real.
- Relation to previous: Opening image: establish the world, protagonist and problem.
- Relation to next: Sets up scene 1 ('The Rule'): The janitor warns her and a music box plays inside.

Blocking:
- `nia` (midground, facing 208.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `locker_thirteen`, emotion `surprised`

Actions:
- `act_s0_0` nia look → `scene` (0.3–2.0s): Locker thirteen opens for Nia.

Camera: closeup on `character:nia`
- Extra angle: insert on `prop:locker_thirteen` (Insert on Locker 13 to anchor the story object)
- Visible props: `locker_thirteen`
- Environment events: `ev_locker_open`
- Visual summary: Nia looks. Locker 13 swings open with a long metallic groan.. Camera: closeup on character:nia

#### 1. context — Locker 13 and the change it causes

- Environment: `locker_hall`
- Audience understanding: The janitor warns her and a music box plays inside.
- Visual objective: Show The janitor warns her and a music box plays inside through a visible action, not narration alone
- Change: Curiosity becomes fear.
- Relation to previous: Follows scene 0 ('The Map'): A school legend becomes real.
- Relation to next: Sets up scene 2 ('Lost Things'): Nia finds lost things and her own teddy bear.

Blocking:
- `nia` (midground, facing 138.4°): (-1.6, 0.35) → (-1.6, 0.35), attention `locker_thirteen`, emotion `shocked`
- `janitor` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `nia`, emotion `surprised`

Actions:
- `act_s1_0` janitor look → `scene` (0.6–4.0s): The janitor warns her and a music box plays inside.
- `act_s1_1` nia react → `locker_thirteen` (5.0–7.4s): Show Nia reacting to Mr. Hale

Camera: insert on `prop:locker_thirteen`
- Extra angle: reaction on `character:nia` (Reaction shot on Nia watching Mr. Hale)
- Visible props: `locker_thirteen`, `music_box`
- Visual summary: Mr. Hale looks. Camera: insert on prop:locker_thirteen

#### 2. escalation — Locker 13 and the change it causes

- Environment: `locker_hall`
- Audience understanding: Nia finds lost things and her own teddy bear.
- Visual objective: Show Nia finds lost things and her own teddy bear through a visible action, not narration alone
- Change: A painful memory surfaces.
- Relation to previous: Follows scene 1 ('The Rule'): Curiosity becomes fear.
- Relation to next: Sets up scene 3 ('The Letter'): The letter from her mom reveals the locker is a waiting room.

Blocking:
- `nia` (midground, facing 97.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `locker_thirteen`, emotion `crying`

Actions:
- `act_s2_0` nia turn → `scene` (1.2–8.0s): Nia finds lost things and her own teddy bear.

Camera: insert on `prop:locker_thirteen`
- Visible props: `locker_thirteen`, `teddy_bear`, `letter`
- Environment events: `ev_hall_silent`
- Visual summary: Nia turns. The hallway sound drops to nothing and every locker seems to lean in.. Camera: insert on prop:locker_thirteen

#### 3. climax — Locker 13 and the change it causes

- Environment: `classroom_dusk`
- Audience understanding: The letter from her mom reveals the locker is a waiting room.
- Visual objective: Show The letter from her mom reveals the locker is a waiting room through a visible action, not narration alone
- Change: Mystery becomes grief and hope.
- Relation to previous: Follows scene 2 ('Lost Things'): A painful memory surfaces.
- Relation to next: Sets up scene 4 ('Not Yet'): Nia puts the bear back and closes the door.

Blocking:
- `nia` (midground, facing 85.7°): (-1.6, 0.35) → (-1.6, 0.35), attention `locker_thirteen`, emotion `sad`

Actions:
- `act_s3_0` nia look → `scene` (0.9–6.0s): The letter from her mom reveals the locker is a waiting room.

Camera: insert on `prop:locker_thirteen`
- Visible props: `locker_thirteen`, `teddy_bear`, `letter`
- Visual summary: Nia looks. Camera: insert on prop:locker_thirteen. Reveal: The locker is not a monster or a puzzle; it is a waiting room for things and people who are not ready to return.

#### 4. ending — Locker 13 and the change it causes

- Environment: `locker_hall`
- Audience understanding: Nia puts the bear back and closes the door.
- Visual objective: Show Nia puts the bear back and closes the door through a visible action, not narration alone
- Change: She accepts the waiting.
- Relation to previous: Follows scene 3 ('The Letter'): Mystery becomes grief and hope.
- Relation to next: Closing image: resolve the conflict and show the new normal.

Blocking:
- `nia` (midground, facing 80.9°): (-1.6, 0.35) → (-1.6, 0.35), attention `locker_thirteen`, emotion `sad`

Actions:
- `act_s4_0` nia interact_prop → `locker_thirteen` (0.6–4.0s): Nia puts the bear back and closes the door.

Camera: wide on `environment:locker_hall`
- Extra angle: insert on `prop:locker_thirteen` (Insert on Locker 13 to anchor the story object)
- Visible props: `locker_thirteen`, `teddy_bear`
- Environment events: `ev_locker_close`
- Visual summary: Nia opens Locker 13. The door closes softly, the music box stops and the hallway exhales.. Camera: wide on environment:locker_hall

### Props

- `locker_thirteen` — Locker 13 (critical, first scene 0, holder `None`, twist-related True)
  - Scene 0: holder `None`, state "closed and forbidden", transition ""
  - Scene 1: holder `None`, state "handle turning", transition ""
  - Scene 2: holder `None`, state "open", transition ""
  - Scene 3: holder `None`, state "open in memory", transition ""
  - Scene 4: holder `None`, state "closed again", transition ""
- `music_box` — Music box (critical, first scene 1, holder `None`, twist-related True)
  - Scene 1: holder `None`, state "playing through the metal", transition ""
- `teddy_bear` — Nia's teddy bear (critical, first scene 2, holder `nia`, twist-related True)
  - Scene 2: holder `nia`, state "buried in lost things", transition "Taken up by nia."
  - Scene 3: holder `nia`, state "held and recognised", transition ""
  - Scene 4: holder `nia`, state "placed back inside", transition ""
- `letter` — Mom's letter (critical, first scene 2, holder `nia`, twist-related True)
  - Scene 2: holder `nia`, state "hidden behind the teddy", transition "Taken up by nia."
  - Scene 3: holder `nia`, state "read in the classroom", transition ""

### Environment events

- `ev_locker_open` scene 0 (door_open, affects `locker_hall`): Locker 13 swings open with a long metallic groan. → locker_open
- `ev_hall_silent` scene 2 (other, affects `locker_hall`): The hallway sound drops to nothing and every locker seems to lean in. → hallway_silent
- `ev_locker_close` scene 4 (door_close, affects `locker_hall`): The door closes softly, the music box stops and the hallway exhales. → locker_closed

### Twist clue visuals

- Scene 1 → payoff 3: The janitor crosses himself and hurries past the closed locker while Nia watches.
  - Evidence: prop:locker_thirteen, action:act_s1_0, camera:cam_s1_0
- Scene 1 → payoff 3: The camera holds on the closed metal door as a faint music-box melody leaks out.
  - Evidence: prop:locker_thirteen, action:act_s1_0, camera:cam_s1_0
- Scene 2 → payoff 3: Nia's fingers find her own name stitched into the teddy bear's ear.
  - Evidence: prop:locker_thirteen, action:act_s2_0, camera:cam_s2_0

## Comedy — My Little Brother Sold My Secret for 5 Robux

- Archetype: `comedy`
- Seed: `105`
- Generator: `storyboard-hints` (attempt 1)
- Protagonist: `max`
- Twist reveal scene: `3`

### Scenes

#### 0. hook — Five Robux and the change it causes

- Environment: `bedroom_max`
- Audience understanding: Ben sells Max's secret for five Robux.
- Visual objective: Show Ben sells Max's secret for five Robux through a visible action, not narration alone
- Change: The school knows by lunch.
- Relation to previous: Opening image: establish the world, protagonist and problem.
- Relation to next: Sets up scene 1 ('Third Period'): The school chants Zoe's name and Ben collects signatures.

Blocking:
- `max` (midground, facing 208.1°): (-1.6, 0.35) → (-1.6, 0.35), attention `five_robux`, emotion `sad`
- `ben` (midground, facing 273.5°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `angry`

Actions:
- `act_s0_0` ben look → `scene` (0.3–2.0s): Ben sells Max's secret for five Robux.
- `act_s0_1` max react → `five_robux` (2.5–3.7s): Show Max reacting to Ben

Camera: insert on `prop:five_robux`
- Extra angle: reaction on `character:max` (Reaction shot on Max watching Ben)
- Visible props: `five_robux`
- Visual summary: Ben looks. Camera: insert on prop:five_robux

#### 1. context — Stack of envelopes and the change it causes

- Environment: `school_max`
- Audience understanding: The school chants Zoe's name and Ben collects signatures.
- Visual objective: Show The school chants Zoe's name and Ben collects signatures through a visible action, not narration alone
- Change: He loses control of the story.
- Relation to previous: Follows scene 0 ('The Sale'): The school knows by lunch.
- Relation to next: Sets up scene 2 ('The Chant'): The cafeteria claps; Ben sells seats; Zoe walks up to Max.

Blocking:
- `max` (midground, facing 0.0°): (-1.6, 0.35) → (-1.2, -0.1), attention `envelopes`, emotion `shocked`
- `zoe` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `sad`

Actions:
- `act_s1_0` max run → `scene` (0.6–4.0s): The school chants Zoe's name and Ben collects signatures.
- `act_s1_1` zoe react → `envelopes` (5.0–7.4s): Show Zoe reacting to Max

Camera: insert on `prop:envelopes`
- Visible props: `envelopes`, `shirt`
- Environment events: `ev_shirt_appears`
- Visual summary: Max runs. A hand-painted Zoe shirt appears and the chant spreads down the corridor.. Camera: insert on prop:envelopes

#### 2. escalation — Five Robux and the change it causes

- Environment: `school_max`
- Audience understanding: The cafeteria claps; Ben sells seats; Zoe walks up to Max.
- Visual objective: Show The cafeteria claps; Ben sells seats; Zoe walks up to Max through a visible action, not narration alone
- Change: The truth is about to surface.
- Relation to previous: Follows scene 1 ('Third Period'): He loses control of the story.
- Relation to next: Sets up scene 3 ('The Real Secret'): Zoe asks about the surprise party; the school yells surprise.

Blocking:
- `max` (midground, facing 69.4°): (-1.2, -0.1) → (-1.2, -0.1), attention `five_robux`, emotion `surprised`
- `ben` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `shocked`
- `zoe` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `shocked`

Actions:
- `act_s2_0` max look → `scene` (1.2–8.0s): The cafeteria claps; Ben sells seats; Zoe walks up to Max.
- `act_s2_1` ben react → `five_robux` (10.0–14.8s): Show Ben reacting to Max

Camera: insert on `prop:five_robux`
- Visible props: `five_robux`, `tray`
- Visual summary: Max looks. Camera: insert on prop:five_robux

#### 3. climax — Stack of envelopes and the change it causes

- Environment: `school_max`
- Audience understanding: Zoe asks about the surprise party; the school yells surprise.
- Visual objective: Show Zoe asks about the surprise party; the school yells surprise through a visible action, not narration alone
- Change: Max realises Ben protected the surprise.
- Relation to previous: Follows scene 2 ('The Chant'): The truth is about to surface.
- Relation to next: Sets up scene 4 ('Five Robux'): Max forgives Ben and pays five Robux for the photos.

Blocking:
- `max` (midground, facing 69.4°): (-1.2, -0.1) → (-1.2, -0.1), attention `envelopes`, emotion `happy`
- `zoe` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `surprised`
- `ben` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `surprised`

Actions:
- `act_s3_0` zoe look → `scene` (0.9–6.0s): Zoe asks about the surprise party; the school yells surprise.
- `act_s3_1` max react → `envelopes` (7.5–11.1s): Show Max reacting to Zoe

Camera: insert on `prop:envelopes`
- Extra angle: reaction on `character:max` (Reaction shot on Max watching Zoe)
- Visible props: `envelopes`, `microphone`
- Environment events: `ev_party_reveal`
- Visual summary: Zoe looks. The card unfolds into a party plan, and the crowd turns from teasing to celebrating.. Camera: insert on prop:envelopes. Reveal: The secret Ben sold was the surprise party he had been planning, not Max's crush.

#### 4. ending — Five Robux and the change it causes

- Environment: `class_max`
- Audience understanding: Max forgives Ben and pays five Robux for the photos.
- Visual objective: Show Max forgives Ben and pays five Robux for the photos through a visible action, not narration alone
- Change: The embarrassment becomes a memory.
- Relation to previous: Follows scene 3 ('The Real Secret'): Max realises Ben protected the surprise.
- Relation to next: Closing image: resolve the conflict and show the new normal.

Blocking:
- `max` (midground, facing 69.4°): (-1.2, -0.1) → (-1.2, -0.1), attention `five_robux`, emotion `happy`
- `zoe` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `happy`
- `ben` (midground, facing 265.1°): (1.7, 0.15) → (1.7, 0.15), attention `max`, emotion `happy`

Actions:
- `act_s4_0` max turn → `scene` (0.6–4.0s): Max forgives Ben and pays five Robux for the photos.
- `act_s4_1` zoe react → `five_robux` (5.0–7.4s): Show Zoe reacting to Max

Camera: wide on `environment:class_max`
- Extra angle: insert on `prop:five_robux` (Insert on Five Robux to anchor the story object)
- Visible props: `five_robux`, `shirt`
- Visual summary: Max turns. Camera: wide on environment:class_max

### Props

- `five_robux` — Five Robux (critical, first scene 0, holder `ben`, twist-related True)
  - Scene 0: holder `ben`, state "paid to Ben", transition "Taken up by ben."
  - Scene 2: holder `ben`, state "charged for front-row seats", transition "Off-screen between scenes 0 and 2; reintroduced here."
  - Scene 4: holder `ben`, state "paid again for party photos", transition "Off-screen between scenes 2 and 4; reintroduced here."
- `envelopes` — Stack of envelopes (critical, first scene 1, holder `ben`, twist-related True)
  - Scene 1: holder `max`, state "passed around the school", transition "Taken up by max."
  - Scene 3: holder `ben`, state "opened to reveal the party plan", transition "Off-screen between scenes 1 and 3; reintroduced here. Transferred from max to ben."
- `shirt` — Zoe shirt (supporting, first scene 1, holder `None`, twist-related False)
  - Scene 1: holder `None`, state "worn by chanting students", transition ""
  - Scene 4: holder `None`, state "needing an explanation", transition "Off-screen between scenes 1 and 4; reintroduced here."
- `tray` — Cafeteria tray (background, first scene 2, holder `max`, twist-related False)
  - Scene 2: holder `max`, state "held as a shield", transition "Taken up by max."
- `microphone` — Cafeteria microphone (supporting, first scene 3, holder `zoe`, twist-related False)
  - Scene 3: holder `zoe`, state "held by Zoe", transition "Taken up by zoe."

### Environment events

- `ev_shirt_appears` scene 1 (environment_transform, affects `school_max`): A hand-painted Zoe shirt appears and the chant spreads down the corridor. → school_chanting
- `ev_party_reveal` scene 3 (environment_transform, affects `school_max`): The card unfolds into a party plan, and the crowd turns from teasing to celebrating. → party_revealed

### Twist clue visuals

- Scene 0 → payoff 3: Ben pockets the Robux but keeps the envelope sealed and grins too hard.
  - Evidence: prop:five_robux, action:act_s0_0, camera:cam_s0_0
- Scene 1 → payoff 3: Ben runs past with a stack of envelopes and a card, hiding the writing with his thumb.
  - Evidence: prop:envelopes, action:act_s1_0, camera:cam_s1_0
- Scene 2 → payoff 3: Ben charges two Robux for front-row seats instead of denying the rumour.
  - Evidence: prop:five_robux, action:act_s2_0, camera:cam_s2_0
