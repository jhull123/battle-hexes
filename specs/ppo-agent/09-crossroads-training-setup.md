---
title: "PPO Agent 09: Crossroads Training and Held-Out Evaluation"
date_created: 2026-11-28
tags: [design, ppo, reinforcement-learning, evaluation]
---

# Introduction

Produce a reproducibly trained, reloadable Proximal Policy Optimization (PPO)
checkpoint for **Player 2 / Wehrmacht vs. Player 1 / Airborne** on D-Day
Crossroads. Report how it compares on games reserved from training and selection.
A weak or inconclusive result passes if the training, artifact and evaluation
evidence is sound. No playing-strength threshold applies.

## 1. Scope and proposed delivery sequence

The [playable-player schedule](playable-player-schedule.md#09--crossroads-training-and-held-out-evaluation)
defines scope. Build on the [08 contract](08-crossroads-environment-policy-contract.md)
and its [state/action](evidence/08-state-action-audit.md),
[live execution](evidence/08-executable-environment.md) and
[training/reload](evidence/08-policy-integration.md) evidence. The latter
proved 16 legal training steps, 20 optimizer updates and a frozen 36-order
replay to core completion, not playing strength.

This sequence is a proposal, not a record of agreement or completion:

| Chunk | Deliverable | Observable acceptance gate |
| --- | --- | --- |
| **09a — Live benchmark controllers** | Integrate random, hold and a live-order form of `ScriptedPlayer` with 08's environment. | Seeded openings and live action/event traces repeat. Controlled cases show the phase-start hook before selection, a second order using the board after fire/retreat, explicit legal holds and a scripted seat receiving an arriving group only on successful deployment. Existing batch and 08 regressions pass. |
| **09b — Reusable campaign workflow** | Add post-update snapshots, validation selection, freezing and paired reporting around the existing trainer and loader. | The same command trains, selects, reloads and reports on an unregistered JSON variant (§6). Tests catch split overlap, incomplete pair matrices, corrupt or incompatible artifacts held-out use before freezing and reselection after held-out starts. A capped fixture reports cutoffs separately; known inputs verify selection ties and interval arithmetic. |
| **09c — Run and publish the Crossroads benchmark** | Run the fixed campaign below and retain the evaluated artifact and evidence. | Record legal live multi-unit rollouts and real optimizer updates; validate all four candidates and freeze one before held-out play. Fresh-process reload reproduces fixed audit traces without changing weights. Publish all held-out matchups, objective scores, endings, paired estimates and uncertainty, regardless of result. |

No changes to core rules, observation/action contract, reward, or existing
5×5/9×9 checkpoints and defaults. No weight transfer, self-play or strength
tuning. Frozen core-player parity is **10**; selectable Crossroads PPO and
API/UI work are **12**. The 09 artifact is not a serving checkpoint.

## 2. Current main: reuse and concrete gaps

This spec assumes `ScriptedPlayer` from
[#418](https://github.com/jhull123/battle-hexes/pull/418), including the
fixed-defender follow-up [#420](https://github.com/jhull123/battle-hexes/pull/420).

| Path (under `battle_agent_rl/src/battle_agent_rl/` unless noted) | Current behavior and 09 change |
| --- | --- |
| `ppo/scenario_task.py` → `scenario_environment.py` → `decision_actions.py` / `live_turn.py` | `ScenarioTask` creates a raw core game with two `LocalPlayer`s. `ScenarioEnvironment` creates seat-relative bindings, scores reset, plays the opening opponent turn and advances one pending unit/destination order at a time. Its opponent can already return a live action via `(binding, pending_ids)`. The driver validates before execution, consumes holds as orders, and handles empty turns and endings. Add an optional reset-time way to supply real players by core seat and a controller per episode; retain default creation/behavior. |
| `ppo/scenario_gym.py` → `multi_unit_train.py` | Gym exposes the live Boolean mask and uses successive reset seeds. The trainer constructs one CPU SB3-Contrib `MaskablePPO`, counts accepted actions and optimizer steps, checks changed tensors and saves once after `learn()`. Reuse that learning path; accept a campaign episode schedule and add a post-update save hook. `ppo/training.py`'s legacy `SnapshotPPO.train()` shows where to hook: **after** the rollout's optimization, not at rollout collection/end before the update. Extract or share the hook, not a second training loop. |
| `ppo/playable_artifact.py` → `scenario_artifact.py` → `scenario_policy.py` | With `task=task`, the loader verifies the manifest, archive SHA-256 and optional expected digest, loads on CPU and verifies the archive's own interface and exact spaces. `ScenarioPolicy` enforces current-mask legality. Scenario provenance is checked for internal consistency, not exact gameplay equality. Keep loader and policy checks; the campaign verifies the pinned gameplay input. The scenario manifest currently accepts only `random`/`hold` training opponents: add a validated, versioned JSON schedule descriptor for campaign runs, not a serialized callable or a misleading legacy label. Preserve reading existing manifests. |
| `ppo/multi_unit_evaluate.py`; `ppo/experiment.py`, `evaluation.py`, `metrics.py` | Multi-unit replay binds fixed 9×9 `PlayableEnvironment` / `TURN_LIMIT` and one PPO policy. The older 5×5 flow has useful seed, snapshot and paired-bootstrap patterns but hard-codes its task and policies; it also writes the selection to its run manifest *after* held-out reporting. Reuse task-independent pieces where useful. Implement scenario evaluation through structural `ScenarioEnvironment.reset/step` for every policy, with a persisted freeze **before** any held-out reset. Leave legacy commands intact. |

The shared runner takes a scenario ID and optional directory, explicit learner
seat (zero-based), phase settings and policy descriptors. Derive dimensions,
complete slot ownership, objectives, bounds, reinforcement groups and horizon
from the loaded task; do not register scenarios or branch by ID, faction, unit,
roster size or horizon. Keep orchestration, controller selection, artifact
persistence and reporting separate. Put the pinned inputs, settings and
results in the Crossroads campaign, not shared Python defaults.

## 3. Opponents and live order integration

| Controller | Live behavior | Role |
| --- | --- | --- |
| **Random** | Uniform over the sorted legal joint unit/destination indices, including holds. Use 08's `decision_controller`, not core's batch `RandomPlayer`. | Training and validation Airborne opponent; held-out policy on either seat. |
| **Hold** | Hold in place with the lowest live pending slot until none remain. Fire and combat still resolve. | Passive held-out control on either seat and a smoke/debug controller. Not used to train or select: empty objectives already credit Wehrmacht. |
| **Scripted** | Objective-seeking assignment and movement from merged `ScriptedPlayer`, adapted to live orders as below. Use its randomized opening with `balanced_probability=0.5`. | Tactical Airborne opponent for training, validation and held-out play; tactical Wehrmacht comparator. Not an oracle or specially tuned defensive policy. |

**State and lifecycle.** The ordinary API path creates a `ScriptedPlayer` with
an `opening_sampler`, passes it to core `GameCreator.build_game_components`,
prepares movement and calls `movement()` for a batch. Reuse core construction,
not the API path. Create fresh actual `ScriptedPlayer` instances for scripted
seats before constructing each game, preserving core seat order and player
names. Core assigns factions and unit/arrival ownership to those players;
`Game` places turn-one arrivals, then calls `game_started_cb(board)` with the
live board for initial assignment. Use `game.prepare_movement_phase()` before
the first scripted choice so core's once-per-phase guard runs
`prepare_movement_cb()` (overflow reassignment) before, not after, selection.
On later wraps core calls `reinforcements_arrived_cb` on the actual owning player
only for placed groups. Let the script assign arrivals from its current
deployed roster; do not poll pending groups, synthesize callbacks, or reopen
the opening per turn. An arrival eliminated before its first move is not
offered an order. This lifecycle matters when **Wehrmacht** is scripted:
Crossroads' German group arrives before Airborne's turn 3, not at the Wehrmacht
handoff; blocked arrivals retry through core.

**Batch mismatch and adapter.** `ScriptedPlayer.movement()` walks deployed
mobile units by ID and projects each expected destination into a private
occupancy copy (`scripted/movement_projection.py`). Later plans assume earlier
moves arrived; live fire/retreat/elimination can invalidate that assumption.
It also omits fixed units and no-progress moves rather than emitting holds.
Keep that batch entry point unchanged. Factor/reuse the script's target and
destination choice for one unit against the *actual* board: among
core-reachable destinations, prefer smallest hex distance to its assigned
objective, then movement cost, row and column; move only if distance strictly
decreases. Select the lowest live pending unit ID each time. Use its current
cell for a fixed unit, a missing target, or no progress (an intentional
hold, not a recovery from an invalid action). After resolution, choose again
on the new board; an already-spent unit is never reconsidered. This retains the
script's assignments, including the fixed-on-objective behavior from #420.
The adapter maps `(unit ID, destination)` through the acting seat's slots to a
joint action. Require a true current mask bit and normal `action_plan`
validation; execute through `live_turn`, not the script's projected path.
Illegal outputs fail the run. Do not query a controller for an empty turn.
The resulting `scripted-live` benchmark is not a claim of batch replay parity.

**Openings.** For every game use `ScriptedGameOpening(seed=game_seed)` and
`for_seat(core_seat, ScriptedOpening(mode="randomized", balanced_probability=0.5))`.
The existing sampler derives separate per-seat streams from the explicit
root, draws balanced or unbalanced objective quotas where both exist, and
hands them to the existing assignment logic. Never use its unseeded entropy
fallback. Record opening parameters, realized assignments and opening orders.
Keep these streams separate from fire/combat and from random move sampling.

## 4. Crossroads campaign protocol

Pin the checked-in `battle_hexes_core/src/battle_hexes_core/scenarios/d_day_crossroads.json`
at commit `ff04321c81956ad420ca158f17748fbe400ab399`: ID `d_day_crossroads`,
version `"1"`, raw file
SHA-256 `325d4c799884b1b15251b2ea167a32868e82d5d2627dd7d08fb5793b0b5bfe68`.
Persist the original JSON and normalized task snapshot/digest. Use learner
seat `1` (Wehrmacht); core seat `0` (Airborne) still opens. Load the full
scenario with its eight-turn horizon and no early cycle cap in any official
split. Core decides results and scores: Airborne gets objectives it occupies,
Wehrmacht gets the remainder, even when empty. Do not infer a winner from the
margin or introduce objective reward shaping. Keep 08's terminal `+1/-1/0`
from the learner seat and `0` otherwise.

| Setting | Predeclared value |
| --- | --- |
| Training budget | One uninterrupted CPU job, one environment, one Torch intra-/inter-op thread. SB3 model seed `9009`; **8,192 accepted learner orders**, rollout size 128, minibatch 64, 10 epochs per rollout. No warm start, sweep, early stopping or budget extension based on results. |
| Model | 08 `MultiInputPolicy`, separate `[64,64]` policy and value layers, Tanh and default flatten/concatenate extractor. Learning rate `0.0003`, discount `0.99`, GAE lambda `0.95`, clip `0.2`, entropy coefficient `0`, value coefficient `0.5`, max gradient norm `0.5`, normalized advantages, no target-KL early stop. |
| Snapshot cadence | After the optimizer finishes each 16th rollout (steps **2,048 / 4,096 / 6,144 / 8,192**). Save the last candidate once. All four candidates are eligible; no initialized or partially updated snapshot. |
| Training game seeds | `20000:28193` (all ranges start-inclusive, stop-exclusive). Consume in order, one per reset. Alternate Airborne random and scripted-live by reset ordinal, starting random. Reserve up to 8,193 resets to include the automatic reset after a possible final terminal step. Log actual seeds, opponent and completed vs. partial episodes; do not cycle or silently skip seeds. |
| Validation game seeds | `30000:30024`. Each reloaded candidate as Wehrmacht plays each seed with Airborne scripted-live and with Airborne random: **192 games** total. |
| Held-out game seeds | `190000:190064` for the retained SB3/SB3-Contrib 2.8.0 benchmark. Full matrix in §5: **768 games**, plus 36 exact replay checks (first three seeds, all 12 matchups) after freezing. |

**RNG and repeatability.** SB3's model seed controls initialization and
training sampling (Python, NumPy, Torch and Gym/action-space seeding). The
campaign game seed sequence is independent: Gym's initial `reset(seed=...)`
must not substitute the model seed for the first game seed or restart the
sequence. Preserve 08's `random.Random(game_seed)` shared by core fire/combat
and a random **opponent**. A random **evaluated-seat** controller uses its own
`Random` seeded from the SHA-256 of the ASCII string
`battle-hexes:ppo-campaign:v1:evaluated-random:<game_seed>:<core_seat>`,
interpreted as an unsigned big-endian integer. Hold and deterministic masked
PPO inference draw no policy randomness. Apart from the seeded opening,
scripted-live is deterministic. Set `PYTHONHASHSEED=0`, use deterministic Torch
CPU operations, and pin and record exact dependencies and environment. Exclude
wall times, UUIDs and archive timestamps from replay comparisons. Same-runtime
decision/parameter reproduction is required; identical ZIP bytes after
**retraining** or cross-platform equality is not.

**Selection and freeze.** Validate the resolved campaign plan before learning:
unique integer seeds within each nonempty split, pairwise disjoint declared
sets, loaded-data digest, policy settings and finite budget. Check the actual
reset log against the training schedule, including eager resets, before
validation. Score each core-completed validation game for Wehrmacht with
**match points**: 1 for a win, ½ for a draw, 0 for a loss. Rank candidates by
highest mean match points vs. scripted-live Airborne, then highest mean core
objective margin (Wehrmacht minus Airborne) vs. that same opponent, then highest
mean match points vs. random Airborne. Break remaining ties by fewer accepted
training orders, then lexicographically by relative candidate path. Rank on
exact totals at equal sample sizes, not rounded display values. An incomplete
validation matrix or a cutoff in this full-horizon campaign invalidates
selection; do not drop a game or candidate to complete it.

Before any held-out reset, copy the chosen artifact pair byte-for-byte into
`selected/` in the run and write a freeze record with the resolved plan digest,
candidate path, selected path, accepted step count, manifest digest, checkpoint
SHA-256 and validation ranking. Once written, the freeze record and selected
artifact pair are immutable for that run. A repeated `validate` must either
reject reselection or return the existing freeze unchanged. Test this after
held-out evaluation has started: a reselection attempt must leave the freeze
record and both selected files byte-for-byte unchanged.

Check these bindings on every held-out invocation; reload from `selected/` through
`playable_artifact.load_model(..., digest, task=task)` and predict via
`ScenarioPolicy` with live masks. Held-out replay must not need unselected ZIPs.
No training or parameter/optimizer changes in validation or held-out play.
Do not run alternative checkpoints on the held-out set or use its results to
change selection, opponents, metrics, seeds or training. Exact replay of the
frozen protocol is allowed; a future tuned experiment needs fresh held-out seeds.

## 5. Held-out comparison and report

Play the full cross product at every held-out seed, with **no seat swap** and
a fresh game and controller state for every matchup:
Airborne `{random, hold, scripted-live}` × Wehrmacht `{frozen PPO, random,
hold, scripted-live}`. For each Airborne controller compare Wehrmacht PPO
with each Wehrmacht baseline at the *same* game seed. This controls loaded
data, starting seats/state, initial core RNG state and Airborne's controller
configuration and opening RNG. Across the four games in a given
`(seed, Airborne controller)` block, check that Airborne's turn-one opening
orders and events match through the first handoff or core ending. After
trajectories diverge, random policies face different legal choices and the
shared RNG may see different draws from core and random Airborne. Equal seeds
do **not** align individual fire or combat rolls later in the game. Comparisons across
different Airborne controllers are descriptions of opponent sensitivity,
not paired substitutes for the fixed-opponent comparisons.

For every game record seed, policy IDs and seat mapping, opening record,
checkpoint identity when applicable, core status/reason/winner, ending turn,
learner order count and both core objective scores. Per matchup report the
number of scheduled and completed games, Wehrmacht win/loss/draw counts and rates
among core completions, the histogram of final `(Wehrmacht, Airborne)` objective
scores, each seat's mean and the mean margin. Report external cutoffs separately:
count and rate over scheduled games, reason/cap, and last observed scores
labeled **not final**.
The generic reporter never assigns cutoffs match points or includes them in
final objective-score summaries; paired estimates use only seeds where both
games completed and disclose the paired count. If no pairs completed, show no
estimate. A core ending on a cutoff boundary counts as completed. An unexpected
cutoff or missing cell in the official full-horizon matrix precludes a
confirmatory verdict and fails the run protocol; retain and show those rows.

For each same-opponent contrast, report the mean of the per-seed
`PPO match points − baseline match points`, and likewise the mean paired
difference in objective margin. Give two-sided 95% percentile intervals by
resampling **whole paired seed blocks**, with replacement, 10,000 times
(`random.Random(0)` over sorted paired seeds, drawing as many as there are
pairs; sorted replicate indices 249 and 9749, zero-based). Do not resample
individual games as if independent. The **one primary contrast** is match
points for PPO vs. scripted-live Wehrmacht, both facing scripted-live
Airborne. An interval strictly above zero supports improvement in that
contrast; strictly below zero supports weakness; including zero is
inconclusive. Other contrasts and margins are descriptive, with unadjusted
intervals; discuss conflicting results and ceiling effects, not a blanket claim.
Intervals describe seed-to-seed uncertainty for this checkpoint and these
opponents. The held-out split reserves games, not opponent algorithms. This
does not estimate variability across training seeds or performance against
humans or on other scenarios.

## 6. Interfaces, evidence and verification

- **Entry point:** Provide one task-driven CLI, proposed as
  `python -m battle_agent_rl.experiments.ppo.cli {train,validate,held-out}
  --config <campaign.json> --run-dir <directory>`. `train` requires a new
  non-serving run directory and records the resolved plan before play.
  `validate` reloads the recorded candidates and writes ranking and freeze
  data. `held-out` requires and consumes that freeze, with exact replay
  available without changing any selection inputs. Use JSON policy IDs/settings
  and seed ranges/lists, never scenario-name checks or serialized callbacks.
- **Rerun record:** Record the Git commit of the code actually used to train
  and evaluate, separately from the scenario revision pinned in §4. Preserve
  the commands, original and normalized scenario with their digests,
  seats/core order, contract, slots, exact spaces,
  reward/horizon, requested and actual training configuration/cadence, separated
  declared seeds and actual reset log, policy and RNG settings, stage timings,
  platform/CPU, exact Python and dependency versions/builds, and thread/
  determinism settings. Retain the candidate manifests and digests, validation
  ranking, freeze record, held-out game rows and readable summary. Keep the
  selected `manifest.json` and exact `checkpoint.zip` together under
  `battle_agent_rl/campaigns/ppo/09-crossroads/selected/` as non-serving
  campaign evidence; point the report to both and give the reload command.
  Do not require committing unselected ZIPs or modifying `archive/ppo/`.
- **Training and reload evidence:** Record legal accepted orders vs. collected
  steps, optimizer steps, completed rollouts and initial and saved policy
  tensor digests (hash names, dtypes, shapes and values in stable order);
  show actual changed weights. Include an audited Crossroads trace with a
  current mask, chosen order and intervening core events, including
  reinforcements and several orders in one movement phase. Run a small
  same-runtime training repeat into fresh directories (128 steps each, rollout
  64, batch 32, two post-update saves, non-campaign seeds); check that reset/
  action/outcome traces and policy tensors match. In the smoke, compare a
  deterministic masked trace using the saved candidate's in-memory policy and
  its reload. For the selected campaign checkpoint, verify reloaded tensors
  match the digest recorded at snapshot time. After freezing, reload in a
  fresh process and replay the held-out audit subset from §4; compare orders,
  events, scores and endings and verify unchanged weight and artifact digests.
  Archive SHA-256 identifies the exact evaluated bytes, independently of
  reproducible tensor values.
- **Workflow reuse smoke:** Write the 08 editor fixture as
  `editor-created-river-map.json` into a supplied directory: 5×7, four units,
  two arrival groups and a four-turn horizon. With a separate config and seed
  ranges `50000:50033` (train), `50100:50102` (validation), `50200:50202`
  (held-out), choose runtime learner seat `0`, 32 steps, rollout 16, minibatch 8,
  and snapshots at 16/32. Use the same three stages and controllers to train
  **fresh** weights, select, reload and emit the paired table. Verify its
  derived slots, horizon and spaces and ordinary core completion. No Python
  edits, registry entry or Crossroads weights. This tests the campaign workflow,
  beyond 08's trainer-only reuse proof, not transfer or strength.
- **Automated verification:** Use focused `pytest` coverage for stage guards,
  post-update saves, seed scheduling/independence, two scripted seats and
  lifecycle, legal orders under live effects, exact task/archive checks, and
  report arithmetic including early core completion at reset and a forced
  cutoff. The structural evaluator must record a game that ends at reset with
  zero learner decisions; the Gym trainer retains its explicit failure in
  that case rather than sampling an empty mask or replacing the seed. Run
  `./server-side-checks.sh` after implementation. Keep the full campaign
  out of routine CI. Keep `PPO-EXPLAINER.md` accurate as behavior is delivered,
  and update the active schedule and `PPO.md` after delivery and verification.
  This spec is not completion evidence.

## Open Questions

No questions.
