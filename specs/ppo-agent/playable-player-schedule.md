# PPO Schedule 2 — Playable Crossroads Player

**Schedule 2 is complete.** This schedule records increments 07–12.
Increments 01–06 are documented in the
[foundation schedule](implementation-schedule.md). Follow-on work is planned
in [Schedule 3 — Crossroads Playing Strength](crossroads-strength-schedule.md).

The finish line is a trained, evaluated, frozen PPO player that a human can
select and play against through core/API/UI on
[`d_day_crossroads`](../../battle_hexes_core/src/battle_hexes_core/scenarios/d_day_crossroads.json).
One explicitly declared PPO side is sufficient. The fixed 9×9 prototype from
[06](06-multi-unit-design.md) first becomes an explicitly experimental,
human-visible integration slice in 07. That slice uses a **trained, saved and
reloaded** multi-unit checkpoint, not an initialized policy. Smoke training
proves plumbing, not playing strength; its input contract and weights do not
transfer to Crossroads. Increment 12 removes the 9×9 prototype, including its
public selection and serving artifacts.
Measured weakness is an acceptable evaluation result. Demonstrated playing
strength belongs to [schedule 3](crossroads-strength-schedule.md), which will
be defined only after this schedule is fully implemented and verified.
Self-play, arbitrary boards, broad scenario expansion, and open-ended policy
tuning are outside this schedule.

## 07 — Trained 9×9 human-visible slice

**Status: complete (2026-10-24).** The deployed browser acceptance result and
exact game/revision evidence are recorded in
[07 dev browser acceptance](evidence/07-dev-browser-acceptance-2026-10-24.md).
The run covered saved PPO-order resume, a human mid-turn reload, visible
defensive fire and combat retreat, and a core-completed UI result. This closes
07's integration gate, not a playing-strength or Crossroads gate.

**Implementation status:** v3 contract on the version-2 10-turn scenario,
masked smoke training/evaluation (0 wins, 0 losses, 20 draws, 0 cutoffs on
seeds 1000–1019), defensive-fire sound mappings,
validated artifacts under `battle_agent_rl/archive/ppo/` for x86_64 and ARM64,
persisted per-order API turns and web selection/animation are present. A bundled
ARM64 image loads its pinned checkpoint and served
PPO and ordinary HTTP games under the current 256 CPU / 512 MiB limit; its
declared 20-seed replay recorded 1 win, 0 losses, 19 draws and 0 cutoffs.
Local training explicitly replaces the selected architecture's Git-managed
model; old saved-game digests fail clearly in API logs and the browser.
Unit and API tests include a completed HTTP game and an
in-memory repository restart simulation. The mandatory browser-visible
playthrough against the deployed, configured-durable backend is verified in
the acceptance record above. See the
[historical 9×9 guide](https://github.com/jhull123/battle-hexes/blob/fb8800a/battle_agent_rl/PPO.md#experimental-trained-99-game-increment-07-complete)
for the original commands and measured smoke outcomes.

**Objective:** Train and reload a compatible 9×9 multi-unit policy, then prove
live human-versus-PPO play end to end before the Crossroads campaign.

**Bounded scope:** In the fixed 9×9 2v2 scenario from 06, run bounded masked-PPO
smoke training with legal masked rollouts and actual parameter updates. Save a
versioned, validated checkpoint and let a human explicitly select its frozen,
reloaded policy as a clearly labeled experimental opponent in core/API/UI.
Register a playable scenario consistent with the training rules and define how
human games reach core completion without treating a training cutoff as a game
result. Any changed rules require a versioned contract and matching training/
inference evidence.
Build training, artifact and inference plumbing reusable with a different
Crossroads contract; do not assume 9×9 weights or inputs transfer. Preserve
live per-unit decisions, post-move fire/retreat feedback, once-per-side combat,
persisted pending decisions and checkpoint identity across reload/resume, and
existing batch-player behavior. No 9×9 strength campaign, skill claim or
external cutoff presented as core completion. Leave the API design and supported
seat/execution details to the 07 spec.

**Dependencies:** 01–06.

**Observable completion evidence:** A bounded training run records legal masked
rollouts and changed parameters; its versioned checkpoint reloads with matching
masked choices, rejects incompatible inputs, and remains frozen during play.
A declared, bounded seed set reports win/loss/draw/cutoff counts without a
strength threshold. In a backend-connected UI run, a human selects that
experimental checkpoint, watches live per-unit moves and fire/retreat, reloads
mid-turn with pending orders intact, and reaches a core-confirmed completed
result displayed in the UI. Traces verify once-per-side combat and turn handoff;
existing batch-player games still work. A CLI-only trace, initialized policy
or cutoff does not pass.

## 08 — Crossroads environment and policy contract

**Specification:** [08-crossroads-environment-policy-contract.md](08-crossroads-environment-policy-contract.md).

**Status: complete (2026-11-08); 08a–08c implemented and verified.**
Supported Crossroads seats: Human as Player 1 / Airborne;
PPO as Player 2 / Wehrmacht. Core retains Airborne-first turn order and scoring.
This does not change 07's first-seat experimental PPO contract or artifacts.

**Delivery sequence:** 08a state/action interface → 08b executable environment
and non-learning inspection → 08c Gym/policy/trainer/artifact integration and
scripted human driver. See the spec's [delivery sequence](08-crossroads-environment-policy-contract.md#delivery-sequence)
for each chunk's acceptance gate and the [08a audit](evidence/08-state-action-audit.md)
for merged evidence. AC-001–AC-006 and the bounded smoke now pass; training
campaigns remain 09. Preserve the data-driven boundary and 06/07 artifacts.

**08b delivered:** `ScenarioEnvironment` executes loaded tasks with explicit
learner seats, live pending-ID orders, opponent/opening and automatic empty
turns, shared 07 core resolution, ordinary core scoring, terminal rewards and
external cutoffs retaining the scenario horizon. A dependency-light random/hold
inspector prints replayable decisions, inputs, events and authoritative results.
[Execution evidence](evidence/08-executable-environment.md) covers AC-001–AC-004
through production reset/step paths, controlled blocked/attacked arrivals,
casualties/empty turns, post-combat scoring, completion precedence, seeded replay
and Python 3.12 server checks.

**08c delivered:** Thin native-mask Gym adapter, initialized-policy legality on
three-/five-unit, one-unit and hold-only states, explicit task/seat selection in
the existing trainer, exact interface/space/slot/artifact validation, and a local
explicit-order Human-Airborne/PPO-Wehrmacht driver sharing environment execution.
[Policy evidence](evidence/08-policy-integration.md) records AC-005–AC-006,
retained AC-001–AC-004 regressions, 16 legal CPU learning steps with changed
weights/20 optimizer updates, temporary save/reload and frozen legal replay through
core completion. Python 3.12 full checks pass; 06/07 remain unchanged. No campaign,
strength claim, production checkpoint replacement or API/UI delivery is included.

**Objective:** Make actual Crossroads the training and inference task before
the main training campaign, using 07's live-play path.

**Bounded scope:** Declare the supported Crossroads version, PPO side and
human-opponent boundary. Load the existing scenario through core and establish
a Crossroads-specific observation/action contract and masked environment. Cover
the 18×18 board, six Airborne versus up to five Germans, heterogeneous units,
terrain, roads, stacking, reinforcements, objective control, and eight-turn
limit. Audit policy access to decision-relevant state, stable unit identity,
and live legal actions. Align rewards and remaining-time semantics with core
scoring and completion, keeping external cutoffs distinct. Define a new
versioned contract rather than silently reinterpreting 06's fixed inputs;
adapt 07's training and artifact interfaces without transferring its weights.

**Dependencies:** 07.

**Observable completion evidence:** Audited non-learning Crossroads rollouts
complete under core rules, including reinforcement arrival and objective-based
turn-limit results. Policy inputs and masks track live core state throughout,
including turns with no available orders. A compatible masked policy can make
legal decisions; incompatible prototype artifacts are rejected. The declared
PPO side and human opponent can use the same game semantics.

## 09 — Crossroads training and held-out evaluation

**Specification:** [09-crossroads-training-setup.md](09-crossroads-training-setup.md).

**Status: complete (2026-12-04).** 09a added live benchmark controllers and
09b added the reusable campaign workflow. `scripted-live`
works on either seat with seeded openings and normal core callbacks, alongside
unchanged random and hold controllers. [09a evidence](evidence/09a-live-benchmark-controllers.md)
covers repeated Crossroads traces, selection after fire/retreat, explicit holds,
and blocked/placed reinforcements. [09b evidence](evidence/09b-scenario-campaign.md)
covers 32 legal training orders on an unregistered map, post-update snapshots,
an immutable selection and a complete held-out report with exact replay.
[09c evidence](evidence/09c-crossroads-benchmark.md) records 8,192 legal
Crossroads training orders, validation-only selection of step 2,048, 768
core-completed held-out games with zero cutoffs, and 36 exactly reproduced
audit games with unchanged weights. The retained SB3/SB3-Contrib 2.8.0 run
showed weakness against scripted Wehrmacht (−0.406 match points, 95% interval
[−0.531, −0.281]). The evaluated checkpoint is retained as a non-serving artifact.

**Objective:** Produce a trained Crossroads checkpoint with an honest,
reproducible baseline comparison for the supported side.

**Bounded scope:** Extend 07's masked training and versioned checkpoint plumbing
to a bounded campaign under 08's Crossroads contract, rather than build a second
trainer. Record scenario/configuration; predeclare opponent and RNG protocols,
training/validation/held-out separation, checkpoint selection, comparison
criteria, and random, hold, and an objective-aware tactical baseline.
Select on validation only, then freeze the checkpoint for held-out reporting.

**Dependencies:** 07's training/artifacts and 08's Crossroads contract.

**Observable completion evidence:** A repeatable run demonstrates parameter
updates and legal live multi-unit decisions on actual Crossroads. Reloadable
artifacts and a held-out report identify the selected checkpoint and PPO side,
report objective scores, outcomes, and cutoffs separately, and quantify paired
baseline differences and uncertainty. The report states improvement,
inconclusive evidence, or weakness without using
held-out results to select or tune the policy. Passing does not require wins
over every baseline or imply generalization beyond the declared task.

**Closeout:** Increment 09 is closed. Its evidence records point-in-time
validation; later increments do not need to rerun the campaign, repeat its
training smoke, or refresh its evidence. Increment 10 consumes the retained
compatible frozen checkpoint and verifies its own ordinary-game inference
and resume parity. New training or benchmark work belongs in a separate increment.

## 10 — Frozen-policy Crossroads inference parity

**Specification:** [10-frozen-policy-crossroads-inference-parity.md](10-frozen-policy-crossroads-inference-parity.md).

**Status: complete (2026-12-16).** The local Human Airborne vs. frozen PPO
Wehrmacht game uses the retained 2,048-order selection and the existing
version-1 codec. All nine evaluator/core replay pairs matched the actual
model inputs, legal masks, orders, events and core results, with unchanged
weights and exact agreement with the retained audit fields. Verified detached
resumes after a PPO order, an Airborne hold, and an Airborne order that used
game RNG. See [parity and resume evidence](evidence/10-crossroads-inference-parity.md)
and [local commands](../../battle_agent_rl/PPO.md#local-crossroads-play-and-resume-increment-10-complete).

**Objective:** Use the evaluated checkpoint as a frozen Crossroads core player
against a human-controlled opponent through 07's live execution path.

**Bounded scope:** Load and bind the selected artifact to the declared Crossroads
side using 07's validated loading, frozen inference, live execution and
persisted-decision path, not a second UI integration. Share training/inference
observation, mask, unit identity, reinforcement, horizon, and action conversion
semantics; reject incompatible artifacts and game configurations. Keep learning
out of execution.

**Dependencies:** 07–09.

**Observable completion evidence:** Seed/RNG-matched evaluation and ordinary
Crossroads core-player runs agree on observations, masks, choices, resolved
events, scores, and endings, with unchanged policy weights. Legal human turns
alternate with PPO turns through core completion, including the scenario turn
limit; an external cutoff never substitutes for a completed result.

## 11 — Retire the 5×5 engine

**Status: complete.** Removed the fixed engine, launchers and legacy-only
tests. Preserved shared artifact helpers and the 9×9 prototype and playable
paths. Python 3.12 checks passed; the Crossroads campaign smoke, 36 retained
audit games, and nine frozen parity pairs plus save/resume passed.

**Objective:** Remove the fixed 5×5 PPO runtime, with no legacy replay path
in the maintained tree. Keep historical evidence and preserve the supported
Crossroads and 9×9 workflows.

**Dependencies:** 09 and 10.

**Specification:** [11-retire-5x5-engine.md](11-retire-5x5-engine.md).
**Evidence:** [Retirement audit and replay results](evidence/11-retire-5x5-engine.md).

## 12 — Promote Crossroads through the playable path

**Specification:** [12-promote-crossroads-playable-path.md](12-promote-crossroads-playable-path.md).

**Status: complete.** The playable Crossroads release shipped in
[PR #434](https://github.com/jhull123/battle-hexes/pull/434). Local browser play
and durable resume, ARM64 parity, and the ARM64 image smoke check passed.
Hosted Dev browser verification (AC-004) passed on `750f34f`. See the
[increment 12 evidence](evidence/12-crossroads-playable.md).

**Objective:** Make the evaluated Crossroads player the selectable human-versus-
PPO target through the API/UI path proven in 07.

**Bounded scope:** Extend 07's selection, live decision, reload/resume and
terminal display to the declared Crossroads side and 09's evaluated, frozen
artifact; enforce scenario/seat and artifact compatibility. Do not rebuild the
UI integration. Delete the experimental 9×9 prototype with no support for
its old saves.

**Dependencies:** 07–11.

**Observable completion evidence:** In a backend-connected run, a human selects
Crossroads and the PPO opponent, plays alternating turns, reloads/resumes, and
reaches a core-confirmed completed result with objective scores in the UI.
Every advertised PPO side has completed-game evidence; unsupported combinations
are unavailable or rejected clearly, and the experimental 9×9 selection is no
longer offered. The serving checkpoint matches 09's evaluated artifact,
remains frozen, and has documented availability, supported limits, and measured
performance. The 07 demo or an external cutoff does not satisfy this gate.

## Open Questions

No questions.
