---
title: "PPO Agent 14: PPO Opponent Curriculum and Epsilon Decay"
date_created: 2026-12-20
tags: [design, ppo, crossroads, training]
---

# Introduction

Train Proximal Policy Optimization (PPO) against the live scripted player in
every new training episode. Set the probability of random scripted movement
from cumulative learner progress so training can shift from random destinations
toward the objective script without changing the opponent mid-game.

## 1. Purpose & Scope

Apply the same curriculum to the reusable scenario campaign and the standalone
scenario trainer. Crossroads is the verification scenario; the implementation
must use the configured scenario and learner seat. Increment 15 owns the
strength experiment, its training settings, and the comparison against the
existing checkpoint. Checkpoint promotion is outside this increment.

## 2. Definitions

- **Epsilon (`epsilon`):** Per eligible scripted order, the probability of
  sampling a legal destination uniformly, including hold. At either endpoint
  the unit order, objective assignments and callbacks still belong to
  `ScriptedPlayer`.
- **Accepted learner order:** One validated learner action applied and consumed
  by the live environment. A hold or an order ending in retreat or elimination
  counts once. An invalid action, opponent order, empty phase or optimizer
  update does not count.
- **Reset progress (`accepted_orders_at_reset`):** The total accepted learner
  orders in this training run before a new episode begins.
- **RNG:** Random-number generator.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Validate one shared curriculum.** Both training entry points
  use the same validated settings and schedule calculation. Accept finite
  numeric endpoints with `0 <= epsilon_end <= epsilon_start <= 1`. Reject
  booleans, strings in JSON or Python inputs, non-finite values, and values
  outside the interval. `epsilon_decay_steps` must be a positive integer;
  reject booleans, fractional values, and integral floats. Validate before
  learning or writing a new run. CLI flags parse numeric text before validation.
- **REQ-002 — Schedule by accepted orders.** For reset progress `p`, start
  `s`, end `e`, and interval `d`, use `s` at `p = 0`, `e` at `p >= d`, and
  `s + (e - s) * (p / d)` otherwise. Equal endpoints always return that
  exact value. An interval may exceed the training budget. Count in the
  training environment after a successful learner step and before returning
  it to Gym's caller. The vector wrapper can reset before the trainer's step
  callback runs; its eager reset must include the terminal or truncating order.
  Gym reseeding and episode boundaries do not reset progress.
- **REQ-003 — Configure the opponent before play.** At every training reset,
  create a fresh `ScriptedPlayer` through the existing `scripted-live` factory
  with the realized epsilon before core constructs the game. This includes
  the opening turn when the learner is second. Keep epsilon fixed through
  that episode, even if a step crosses the decay boundary. Use the live
  controller for all epsilon values. Retain normal mask validation, callbacks,
  and the explicit failure if reset ends before any learner decision.
- **REQ-004 — Isolate seed streams.** Preserve the model seed and game-seed
  ordering. Campaign reset ordinal indexes the declared training seeds, even
  for the eager final reset; a Gym seed does not override that sequence.
  Standalone training retains its existing sequential game seeds. Derive the
  opponent movement seed as the string
  `battle-hexes:ppo-curriculum:v2:movement:<game_seed>:<opponent_core_seat>`,
  substituting decimal integers, and use it to initialize a fresh
  `random.Random` for positive epsilon. Record the derived seed even at zero,
  where movement consumes no draws. Keep existing seeded openings and core
  RNG consumption separate from movement sampling.
- **REQ-005 — Record and verify provenance.** Record the fully resolved
  curriculum in `plan.json` and in each new checkpoint's
  `training.opponent_policy`. Both trainers retain model and game seeds.
  Record every actual campaign reset in `training.json` under `episodes`
  and the resets seen when each checkpoint was saved in its manifest.
  Verify reset progress against preceding episode decisions, the game seed
  against reset order, and epsilon and movement seed against the curriculum
  and seat. Campaign validation checks each candidate; held-out evaluation
  and audit replay check the frozen selected manifest against the campaign
  training log. Reject inconsistent reset evidence before playing games.
- **REQ-006 — Preserve historical replay.** Reject the old cycle descriptor
  for new campaign training and remove the standalone training
  `--opponent-policy` option. Continue to read historical configuration and
  plans for validation of existing runs and frozen held-out replay; match
  version 1 plans and reset evidence using their original semantics. Keep
  artifact readers compatible with version 1 opponent descriptors and the
  legacy `random`/`hold` strings. Do not rewrite historical plans, manifests,
  freezes, audits or archives. Reproducing historical *training* uses its
  recorded revision.
- **CON-001 — Preserve game and evaluation contracts.** Keep core rules,
  scenario inputs, action masks, observations, rewards, model architecture,
  post-update save cadence and frozen serving unchanged. Preserve the existing
  validation and held-out matchups, seed protocol and ranking. `scripted-live`
  in evaluation uses the existing opening settings and epsilon `0`, independent
  of how the checkpoint was trained. Random and hold remain available in
  inspection and evaluation.

## 4. Interfaces & Data Contracts

The campaign keeps its existing `opponent_schedule` key with a version `2`
descriptor. `scripted_opening` retains its existing schema and is required in
campaign JSON. All three epsilon fields are optional. This minimal descriptor
uses ordinary scripted movement for every episode, with no movement randomness
and no decay:

```json
{
  "version": 2,
  "scripted_opening": {"mode": "randomized", "balanced_probability": 0.5}
}
```

To configure decay, supply explicit settings:

```json
{
  "version": 2,
  "scripted_opening": {"mode": "randomized", "balanced_probability": 0.5},
  "epsilon_start": 1.0,
  "epsilon_end": 0.0,
  "epsilon_decay_steps": 128
}
```

| Setting | Standalone `scenario_train` flag | Default when omitted |
| --- | --- | --- |
| `epsilon_start` | `--epsilon-start` | `0.0` |
| `epsilon_end` | `--epsilon-end` | `0.0` |
| `epsilon_decay_steps` | `--epsilon-decay-steps` | `1` |

Defaults apply to each omitted campaign field and standalone flag. When all
three are omitted, the resolved endpoints are both `0.0`, so the decay
interval is unused and epsilon stays at zero. This does not change opening
randomization. Standalone training uses the existing default scripted opening
(randomized, balanced probability `0.5`). A reset-time opponent epsilon
defaults to zero for existing scenario environment callers and applies only
to the live scripted opponent. Share the schedule in `episode_schedule.py`,
reset progress in `scenario_gym.py`, and construction in `scenario_controllers.py`;
keep campaign verification and persistence in the existing campaign layer.

Keep the checkpoint manifest format version `3`. New manifests add
`training.episode_resets`, an ordered list of objects with `seed`, `opponent`
(`"scripted-live"`), `accepted_orders_at_reset`, `epsilon` and `movement_seed`.
Campaign episode rows include those same fields alongside their existing
opening and outcome records. For the single-environment, post-update
campaign trainer, a checkpoint's reset rows must match the exact campaign
prefix with `accepted_orders_at_reset <= training.actual_timesteps`. This
includes an eager reset at exactly the checkpoint step, even if the learner
has not acted in that episode. Derive the prefix from the validated episode
log, not the checkpoint's recorded reset count, and require that count to match
the derived length. Do not copy future resets or mutable episode outcomes
into snapshot reset provenance.

For a version 2 descriptor, the manifest reader requires a nonempty reset
list with seeds matching `training.episode_seeds` in order. Reset progress
must be integer, start at zero, increase strictly, and never exceed
`training.actual_timesteps`. Verify each row's opponent, epsilon and movement
seed against the descriptor, recorded game seed and seat. These checks do not
require a campaign log. Campaign validation, held-out evaluation and audit
replay additionally reconstruct exact reset progress from preceding episode
decision counts and check seed order against the campaign plan. Older
manifests do not need this field.

Keep the existing evaluation protocol fields and select the saved plan
protocol by opponent descriptor version. Preserve the version 1 protocol
record exactly; the version 2 record declares the curriculum and movement
seed derivation in addition to the existing evaluation settings. Existing
plan, manifest and checkpoint digest checks still apply.

## 5. Acceptance Criteria

- **AC-001 — Configuration:** A campaign descriptor without epsilon fields
  and a standalone invocation without epsilon flags both resolve to zero
  epsilon at every reset. Both trainers accept fixed and decaying examples
  and reject invalid settings before creating artifacts. New training rejects
  legacy opponent selection.
- **AC-002 — Timing and endpoints:** A controlled episode starting before the
  decay boundary keeps its epsilon beyond that boundary. The following reset
  includes the previous episode's last accepted order, including when it
  triggers automatic reset. At both epsilon endpoints the opponent is a
  `ScriptedPlayer`. For learner seat 1, verify the configured epsilon at the
  first opponent order; for learner seat 0, verify it at the later handoff.
- **AC-003 — Replay:** Two bounded runs with the same settings, seeds and CPU
  runtime match reset progress, epsilon, opening and action traces; seeded
  opponent orders reproduce with the same live inputs. Changing epsilon does
  not change initial scripted assignments or spend core RNG draws when
  selecting a destination on a fixed board.
- **AC-004 — Artifacts:** Reload a changed post-update checkpoint and verify
  legal deterministic predictions and matching weights. Reject mismatched
  reset provenance, including an omitted eager reset at the checkpoint step
  and an extra future reset. Verify that held-out evaluation and audit replay
  reject disagreement between the frozen selected manifest and campaign
  training log before playing games. Load the committed serving checkpoint and
  reproduce the 36 retained 09c audit games without altering the historical
  evidence.

## 6. Test Automation Strategy

Use focused Python tests for validation, interpolation, RNG isolation, and
reset counting, including invalid actions, holds, a terminal step and a
truncating step. Exercise both training entry points and campaign validation
and held-out replay through their normal commands. Retain coverage for legacy
records, freeze and digest guards, and the existing evaluation controls.

## 7. Rationale & Context

The 09c PPO checkpoint beat random and hold Airborne in every held-out game
but lost every game against scripted Airborne. The curriculum changes only
how often the live opponent follows its objective script. An episode-level
setting keeps each game's opponent consistent; counting accepted orders
measures actual exposure regardless of episode length or optimizer cadence.

## 8. Dependencies & External Integrations

Depends on increment 13's `ScriptedPlayer` epsilon and dedicated movement RNG,
09a's live controller, and 09b's scenario campaign. Use the existing
Gymnasium and SB3-Contrib `MaskablePPO` runtime and artifact loader.

## 9. Examples & Edge Cases

With `epsilon_start = 1`, `epsilon_end = 0.25` and `epsilon_decay_steps = 100`,
resets at progress `0`, `40`, `100` and `140` use `1`, `0.70`, `0.25` and
`0.25`. If the episode starting at `40` continues to `140`, all its orders use
`0.70`. If the last training order triggers a reset at `140`, record that
reset even if the learner never acts in the new episode.

## 10. Validation Criteria

Run a bounded masked Crossroads campaign with learner seat `1`, for example
256 accepted orders, rollout size 64, batch size 32, a snapshot after each
update, and the example curriculum in §4. Show only live scripted training
opponents, schedule-correct epsilon at every actual reset, legal rollouts
and changed, reloadable weights. Use controlled reset tests to demonstrate
initial, intermediate and clamped epsilon; the Crossroads smoke need not
hit all three ranges because episode lengths determine when resets occur.
Repeat in a fresh directory on the same CPU runtime. Retain the commands, config, reset comparisons and
checkpoint checks as implementation evidence. Run `./server-side-checks.sh`.
After verification, update the strength schedule, `PPO.md` and
`PPO-EXPLAINER.md` with delivery status and current training commands.
The smoke does not establish a strength gain.

## 11. Related Specifications / Further Reading

- [Crossroads playing-strength schedule](crossroads-strength-schedule.md)
- [13: Stochastic scripted player](13-stochastic-scripted-player.md)
- [09: Crossroads training and held-out evaluation](09-crossroads-training-setup.md)
- [09c: Retained benchmark and replay instructions](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
