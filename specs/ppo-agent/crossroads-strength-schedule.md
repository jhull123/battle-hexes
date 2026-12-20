# PPO Schedule 3 — Crossroads Playing Strength

This schedule covers measurable improvements to Crossroads PPO playing
strength, including tactical play and objective control. The playable
Crossroads release is complete in [Schedule 2](playable-player-schedule.md).
Write a focused numbered specification for each increment before implementation.

## First intervention: Opponent curriculum (13–15)

In the [09c benchmark](evidence/09c-crossroads-benchmark.md), PPO won every
held-out game against random and hold Airborne but lost every game against
scripted Airborne. Increments 13–15 test whether a gradual shift toward scripted
play improves performance against that opponent.

Keep the reusable scenario environment, masked action contract, core rules,
frozen-policy inference path, terminal rewards and model architecture unchanged
for this experiment.

## 13 — Stochastic scripted player

**Specification:** [13-stochastic-scripted-player.md](13-stochastic-scripted-player.md).

**Status: complete.** `ScriptedPlayer` supports per-order epsilon sampling
with a dedicated movement RNG in both batch and live play. The default
remains zero. The [completion evidence](evidence/13-stochastic-scripted-player.md)
records seeded replay, all 36 matching 09c audit games, and full server-side
checks.

**Browser follow-up: complete.** New browser games can set epsilon per
Scripted seat. Saves preserve the setting and its dedicated movement RNG.
Title-screen tests cover the controls and request; a seeded API game verifies
the actual destination, replay of a retried command, and the next choice after
reload. Manual and automatic rematches reuse the loaded seat settings with
fresh movement streams. The frontend build and Python 3.12 server-side
checks passed.

**Objective:** Extend the existing `ScriptedPlayer` with an epsilon (ε)
parameter representing the probability of sampling a random action.

**Bounded scope:**

- Expose `epsilon` in the range [0, 1], defaulting to 0 to preserve existing
  scripted movement and objective-assignment behavior. Retain the existing
  opening-randomization settings independently of epsilon.
- Use an epsilon-greedy-style decision for each eligible unit order during
  movement. With probability ε, sample a legal destination for that unit,
  including hold. With probability 1 − ε, use the existing scripted choice.
  A randomly sampled destination may coincide with the scripted destination.
  At ε = 1 all eligible choices use random sampling.
- Extend the existing player and reuse its destination-selection logic in
  the ordinary and live-order paths. Preserve objective assignments,
  reinforcement callbacks, phase preparation, unit-order consumption and
  the live path's use of the resolved board after each order. Keep random
  movement separate from opening and core combat RNG so seeded runs can be
  reproduced. Preserve existing scripted behavior and RNG consumption at
  ε = 0.
- No new rules, player type, browser controls or PPO-specific script.

**Dependencies:** 09a and 12.

**Observable completion evidence:** Add and update unit tests covering
epsilon validation, both endpoints, intermediate probabilities with a seeded
or controlled RNG, legal destinations including holds, immobile units,
reinforcements and repeated live decisions after resolution. Demonstrate
seeded reproducibility and unchanged ε = 0 scripted behavior. Existing
scripted, core and API regressions pass.

## 14 — PPO opponent curriculum and epsilon decay

**Specification:** [14-ppo-opponent-curriculum-and-epsilon-decay.md](14-ppo-opponent-curriculum-and-epsilon-decay.md).

**Objective:** Replace the alternating opponent schedule with a curriculum
using stochastic scripted play for every new PPO training episode.

**Bounded scope:**

- Extend the existing campaign and training configuration with
  `epsilon_start`, `epsilon_end` and `epsilon_decay_steps`. Use a linear decay
  over accepted learner orders, evaluated at each episode reset and held
  constant until the next reset. Once the decay interval is exhausted, hold
  epsilon at its configured end value. Equal start and end values support
  fixed-epsilon training. Specify validation, defaults and boundary behavior
  in the numbered spec.
- Apply the configured epsilon before the opponent's first order, including
  the opening turn when PPO plays second. Do not reset decay at episode
  boundaries or count opponent orders or optimizer updates as learner steps.
- Remove random/hold opponent selection and alternation from active PPO
  training workflows. Use the same stochastic scripted implementation even
  at ε = 0 or ε = 1. Preserve random and hold as independent evaluation and
  inspection controls, and preserve the historical 09 artifacts and replay
  semantics.
- Record the versioned curriculum configuration, seeds, actual epsilon and
  learner progress at each reset in campaign evidence and checkpoint
  provenance. Update training commands and documentation. Maintain
  compatibility with the existing frozen serving checkpoint.

**Dependencies:** 13 and 09b.

**Observable completion evidence:** Add and update unit tests covering decay
boundaries, constant epsilon, invalid settings, reset timing, seeded
reproducibility and artifact compatibility. A bounded masked PPO run uses
only stochastic scripted opponents, records the configured monotonic decay,
executes legal orders and produces updated, reloadable checkpoint weights.

## 15 — Evaluate the stochastic scripted curriculum

**Objective:** Establish whether gradually increasing opponent strength
improves Crossroads playing strength.

**Bounded scope:**

- Predeclare a bounded Crossroads experiment with PPO as Wehrmacht and
  stochastic scripted Airborne. Declare the training budget, model seeds,
  epsilon settings and checkpoint-selection criteria. Compare the decay
  curriculum with a fixed-epsilon control under a comparable budget and
  with the existing frozen Crossroads PPO player.
- Evaluate candidates against a common, fixed scripted opponent at ε = 0,
  regardless of their training epsilon. Select checkpoints using validation
  games only. Freeze the selection before evaluating on fresh held-out
  seeds. Retain scripted Wehrmacht as the tactical comparator.
- Report win/loss/draw, objective margin, objective control over time,
  outcomes by training epsilon and uncertainty across paired evaluation
  seeds. Retain the configuration, traces and reproducible comparison
  evidence. Random/hold evaluation may remain as diagnostic controls.
- Preserve the serving checkpoint until a separate promotion decision based
  on the evidence. Review the results before specifying the next strength
  intervention.

**Dependencies:** 14.

**Observable completion evidence:** Run the declared experiment with multiple
training seeds, legal masked rollouts, post-update checkpoints, separate
validation and held-out games, and reproducible frozen-policy replay.
Add and update unit tests for changed evaluation and reporting behavior.
Publish the outcome, including inconclusive or negative results. A win-rate
increase against a decaying training opponent alone does not demonstrate
improved play.

## Further strength work

Later increments should be chosen using the evidence. The broader goals
remain defining good Crossroads play beyond win rate, addressing measured
tactical and objective-control weaknesses, conducting structured human play,
and preserving human-versus-PPO parity as stronger checkpoints become
available. Candidates include reward shaping, richer observations, self-play,
and additional scenarios.

After each increment is implemented and verified, update this schedule with
its specification, delivery status and evidence, and update
[PPO.md](../../battle_agent_rl/PPO.md) and
[PPO-EXPLAINER.md](../../battle_agent_rl/PPO-EXPLAINER.md) as appropriate.

## Open Questions

No questions.
