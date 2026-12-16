---
title: "PPO Agent 10: Frozen-policy Crossroads Inference Parity"
date_created: 2026-12-16
tags: [design, ppo, inference, persistence, crossroads]
---

# Introduction

Use increment 09's evaluated Proximal Policy Optimization (PPO) checkpoint as
the Wehrmacht player in a local core game. Prove that it sees the same inputs,
makes the same decisions, and gets the same core results as the held-out
evaluator under matching conditions.

## 1. Purpose & Scope

Implement [increment 10](playable-player-schedule.md#10--frozen-policy-crossroads-inference-parity)
for `d_day_crossroads`, version `"1"`. Human is Player 1 / Airborne (core seat
`0`); frozen PPO is Player 2 / Wehrmacht (core seat `1`). Airborne opens every
cycle. Deliver an ordinary core-game entry point for explicit human orders,
live PPO orders and save/resume using 07's execution and persistence boundaries.
Keep 08's shared decision contract and 09's selected checkpoint. Training,
reselection, strength evaluation, 5×5 retirement (11), and public player
selection, HTTP/UI promotion and serving deployment (12) are outside scope.

## 2. Definitions

- **Core:** `battle_hexes_core`, which owns game rules, scores and completion.
- **Live order:** One pending unit's destination, including its current hex
  (hold). Core resolves it before another order is chosen.
- **Pending IDs:** Permanent unit IDs that still have an order in the current
  movement phase. A hold may leave movement points unchanged.
- **Parity:** Exact agreement between independently driven evaluation and core
  games using equivalent initial state, opponents and random-number generator
  (RNG) protocols, compared at corresponding PPO decisions and at the ending.
- **Cutoff:** An external evaluation stop with core still `in_progress`.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Load the evaluated artifact.** Use the retained 2,048-order
  selection in `battle_agent_rl/campaigns/ppo/09-crossroads/selected/`.
  Verify the manifest and archive against the trusted 09 freeze identity and
  use `playable_artifact.load_model(..., digest, task=task)` and `ScenarioPolicy`
  for existing CPU, runtime, contract, ordered-slot and exact-space checks.
  Verify the loaded policy's tensor digest against the freeze. Bind the digest
  to the game at creation; never silently pick a replacement. Missing, corrupt,
  incompatible or incorrectly selected artifacts fail before an order.
- **REQ-002 — Bind the game to the evaluated configuration.** Construct or
  hydrate through core using scenario data whose normalized provenance matches
  the frozen manifest, then use `ScenarioTask.bind_game` with the actual PPO
  player and verify the scenario ID/version, seat, turn limit and live structural
  binding. Check the authoritative scenario source, not a caller-supplied label
  for an arbitrary game. Reject mismatches even when the spaces and slot IDs
  still match (e.g., edited fire settings). Apply this exact-configuration gate
  at the frozen-player boundary; 08's task, trainer and structural binding
  remain data-driven.
- **REQ-003 — Execute one frozen decision at a time.** Bind a core CPU `Player`
  to the ordinary game and drive it with a live-order operation outside batch
  `Player.movement()`. In active Wehrmacht movement, build fresh inputs and
  mask with `decision_observation` and `decision_actions`; use deterministic
  `ScenarioPolicy.predict` with that mask. Validate and convert the scalar
  choice with `action_plan`, then apply it via `live_turn.apply_live_plan` with
  ordinary scoring enabled. Reject wrong game/seat/phase, terminal calls and
  invalid choices before changing orders, game state or game RNG. Never allow
  callers to submit a PPO action or substitute hold after an invalid prediction.
  Inference must not run a training/evaluation episode, assign rewards, or
  update policy parameters or optimizer state.
- **REQ-004 — Preserve core timing.** Initialize pending IDs once at each
  movement start, consume the chosen ID even on hold or interruption, and
  prune casualties. At phase closure use `live_turn` and core transitions:
  score at the ordinary scoring points, resolve applicable combat once per
  side, and hand off only if core remains active. Close an empty turn through
  core without prediction or synthetic orders. Keep core's reinforcement
  placement/retry and fire timing. Acquire explicit legal Airborne orders
  through the local human entry point; invalid input can be retried, and
  EOF/interrupt aborts without inventing a hold or result. Stop at core
  completion, including during Airborne play or at the end of Wehrmacht's
  turn 8. Ordinary play has no external cap.
- **REQ-005 — Save and restore one continuation.** Reuse 07's authoritative
  snapshot and agent-extension boundary. Save validated checkpoint identity,
  the active side’s pending IDs (Airborne or Wehrmacht), and the shared game RNG state in the same snapshot as the
  resolved core state. Capture RNG progress from either side's orders and
  combat. On reload, validate against the saved game and game-bound artifact
  before using the extension; restore the RNG for both defensive fire and
  combat and resume with the saved pending IDs. Do not reissue a resolved
  order, advance on hydration, rebuild pending from movement points, or
  serialize a model. Keep existing version-1 documents and 9×9 behavior
  readable; exercise Crossroads through a local/internal composition of the
  codec rather than exposing it through default HTTP game creation.
- **CON-001 — Compatible runtime.** Use the [recorded 09c CPU runtime](evidence/09c-crossroads-benchmark.md#reproduce-and-inspect)
  for parity: x86_64, Stable-Baselines3 and SB3-Contrib `2.8.0`, and
  PyTorch `2.5.1+cpu`. Keep existing version checks and dependency pins.
  This replay does not establish ARM64 serving compatibility.
- **CON-002 — Ownership.** Keep inference in `battle_agent_rl.ppo`, snapshot
  adaptation in the existing agent integration boundary, and rules in core.
  Reuse the 08c console input if useful; `scenario_human.play` currently drives
  `ScenarioEnvironment` and cannot by itself serve as the ordinary-game path.

## 4. Interfaces & Data Contracts

| Boundary | Contract |
| --- | --- |
| Construct / restore | Use a trusted selected artifact and validated `ScenarioTask`. Core creates the seats and their ownership; the game-bound seat is Wehrmacht. Checkpoints and runtime objects are never read from a client request. |
| Human order / PPO order | The human submits an Airborne unit/destination through the local driver; the PPO operation takes no action argument. Both resolve through core. Make the applied unit/path, new fire/combat/arrival events, next actor/phase and authoritative status available for the trace. |
| Policy input | 08's `battle-hexes-unit-destination-live-v2`: all thirteen observation arrays unchanged; `bool[1620]` mask with `True` for legal. `action = slot * 324 + row * 18 + column` on the 18×18 board. Permanent Wehrmacht slots include the two undeployed reserves. Scores are Wehrmacht then Airborne, while objective-control bits describe Airborne occupation. In active play `remaining_cycles = 9 - game.turn_number`. |
| Agent extension | Reuse the 07 JSON fields `contract`, `checkpoint_digest` (SHA-256), `checkpoint_path` (`checkpoint.zip`), `pending_unit_ids`, and `rng_state` (JSON lists restorable via `random.Random.setstate`). For Crossroads, pending IDs belong to the authoritative current player, including Airborne, and are unique, deployed units with an unspent order, in that side's stable slot order. Validate against the saved phase, ownership, deployment and movement allowance; full allowance alone cannot establish that an order is unspent. Pending is empty outside movement and at completion. An empty movement phase advances through the driver, never during hydration. Reject malformed or inconsistent extension data. Keep the existing 9×9 semantics unchanged. |
| Replay trace | Record artifact/scenario identity, runtime, seed and opponent protocol. At each PPO decision capture actual observation keys, shapes, dtypes and values, mask, selected action, unit/path and scores. Compare both sides' ordered plans and core fire, combat and reinforcement histories, plus final turn, both scores, status, reason and winner. Use stable data; omit game UUIDs and wall times. |

## 5. Acceptance Criteria

- **AC-001 — Artifact and binding:** The retained manifest, checkpoint and
  loaded tensors match the 09 freeze. An unavailable or changed artifact,
  wrong runtime, old 5×5 or 9×9 checkpoint, incompatible contract/spaces,
  wrong seat/scenario/horizon, or same-space gameplay edit is rejected before
  prediction. Ordinary and existing 9×9 games retain their current behavior.
- **AC-002 — Seeded parity:** For seeds `190000`, `190001`, and `190002` with
  each 09 Airborne controller (`random`, `hold`, `scripted-live`), run a fresh
  evaluation and a fresh ordinary core game with the selected PPO policy.
  All nine pairs match the trace contract exactly and agree with the retained
  09 audit on its recorded fields. Both paths leave policy tensors and frozen
  files unchanged.
- **AC-003 — Human and core phases:** Explicit legal Airborne orders through
  the local entry point alternate with Wehrmacht turns through core completion
  in at least one full game ending at the turn limit. A repeatable submitted
  order stream can stand in for live typing. Cover post-retreat inputs,
  once-per-side combat, placed and delayed arrivals, empty turns, and early
  completion with no later prediction. Invalid input or prediction consumes
  no order or RNG draw. In a separate capped evaluation check, report `cutoff`
  while core remains `in_progress`, with the true horizon; core completion
  takes precedence if it occurs on the bound.
- **AC-004 — Resume:** In an ordinary game, save after at least one resolved PPO
  order with another still pending. Hydrate a detached game from the serialized
  snapshot and finish both the resumed run and the uninterrupted control.
  Pending IDs, next inputs/mask/action, subsequent events and scores, RNG
  continuation and final core result agree. Also compare resumed and uninterrupted runs after a
  mid-Airborne save: submit a hold, save with another Airborne order pending,
  and verify the spent hold is not offered again despite unchanged movement
  points. Cover a save after an accepted human order that consumed RNG and
  verify the subsequent RNG continuation. Missing/replaced checkpoints and
  malformed pending/RNG state are rejected without advancing the game.

## 6. Test Automation Strategy

- Add focused `pytest` coverage through the live order, human input and codec
  entry points. Use controlled core fixtures for edge cases that the declared
  seed pairs do not hit, including spent holds and an empty seat.
- Provide a repeatable local parity command or test invocation that uses the
  production evaluation entry (`experiments.ppo.games.play_game` or its
  refactored equivalent) and the ordinary game driver. Capture the observation
  actually passed to each prediction: the retained 09 audit has legal indices,
  orders and events but does not record all observation arrays. Never feed PPO
  decisions from one trace into the other's predictor path.
- Use fresh players and the original 09 RNG protocol. Give each run its own
  `random.Random(game_seed)` shared by core and `random` Airborne, which
  samples from sorted legal indices at the live order boundary. Reuse the
  seeded, seat-local `scripted-live` opening (`randomized`, balanced probability
  `0.5`) and core callbacks; opening draws do not consume game RNG. Hold and
  deterministic PPO require no policy draws. Replaying only random Airborne's
  recorded destinations would skip draws and is insufficient for parity.
- Run `./server-side-checks.sh` in the normal project environment. Run the
  real-artifact parity gate separately in the recorded 09c runtime. Keep the
  full 09 campaign out of routine tests.

## 7. Rationale & Context

The 08c local driver proves that a human can supply orders to the evaluation
environment. Increment 10 proves that a real core game can run and resume the
same policy outside that environment. Matching a final winner alone would miss
stale masks, shifted slots, skipped RNG draws or a replayed hold. Per-decision
and event parity test those failures without retesting policy strength.

## 8. Dependencies & External Integrations

- **EXT-001:** Core scenario loader, `Game` and `Player`, pathfinding, movement,
  phase transitions and objective scoring.
- **DAT-001:** [09 campaign bundle](../../battle_agent_rl/campaigns/ppo/09-crossroads):
  `freeze.json`, `selected/manifest.json`, `selected/checkpoint.zip`, the pinned
  scenario and held-out audit. No unselected checkpoint or retraining is needed.
- **PLT-001:** Existing CPU inference libraries and 07's game codec and agent
  extension. Local verification requires no deployed service.

## 9. Examples & Edge Cases

- A Feldwache hold consumes slot 2 despite leaving its position and movement
  points unchanged. A same-turn reload may offer only the other pending units.
- On the wrap into turn 3, core tries to place the German reinforcement group
  before Airborne moves. Blocked entry stays delayed until core retries. The
  first Wehrmacht mask already reflects Airborne's actions against any arrivals.
- A two-cycle evaluation cap leaves core active on turn 3 with
  `remaining_cycles=[6]` and no further orders. In ordinary play, a game still
  active on turn 8 completes through core's objective rule after Wehrmacht.

## 10. Validation Criteria

Record the commands, scenario and freeze identities, runtime, nine pair verdicts,
first divergence if any, save/resume comparison, explicit human-order
playthrough and before/after artifact and tensor digests in increment 10's
evidence. Mark 10 complete only after AC-001–AC-004 pass and the evidence is
verified; then update the active schedule, `PPO.md` and `PPO-EXPLAINER.md`.

## 11. Related Specifications / Further Reading

- [07 — Trained 9×9 live-order and save/resume path](07-trained-9x9-human-visible-slice.md)
- [API game-agent integration boundary](spec-architecture-game-agent-integration-boundary.md)
- [08 — Crossroads environment and decision contract](08-crossroads-environment-policy-contract.md)
- [09 — Crossroads training and held-out evaluation](09-crossroads-training-setup.md)
- [09c — Frozen checkpoint and recorded audit](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
