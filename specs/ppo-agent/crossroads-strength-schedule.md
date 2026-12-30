# PPO Schedule 3 — Crossroads Playing Strength

This schedule covers measurable improvements to Crossroads PPO playing
strength, including tactical play and objective control. The playable
Crossroads release is complete in [Schedule 2](playable-player-schedule.md).
Write a focused numbered specification for each increment before implementation.

## Opponent curriculum (13–15)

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

**Status: complete.** Both training entry points use the shared reset-time
epsilon curriculum. New campaign plans and snapshots bind the actual reset
history; validation and frozen replay reject mismatches before playing.
The [completion evidence](evidence/14-crossroads-curriculum.md) records two
matching 256-order Crossroads runs, four changed and reloadable snapshots,
and exact replay of all 36 retained 09c audit games.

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

**Specification:** [15-evaluate-stochastic-scripted-curriculum.md](15-evaluate-stochastic-scripted-curriculum.md).

**Status: complete.** Three paired model seeds produced six frozen
selections from 576 validation games. All 512 held-out games completed and
24 audit games replayed exactly. Decay versus fixed epsilon was
**inconclusive** (+0.021 match points per game, paired 95% interval
[−0.0208, +0.0625]). Both arms trailed scripted Wehrmacht. The
[completion evidence](evidence/15-crossroads-curriculum-evaluation.md)
includes objective control and reproducible reports. The 09c serving
checkpoint remains in place.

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
  on the evidence. Review the results before specifying the next change to
  improve playing strength.

**Dependencies:** 14.

**Observable completion evidence:** Run the declared experiment with multiple
training seeds, legal masked rollouts, post-update checkpoints, separate
validation and held-out games, and reproducible frozen-policy replay.
Add and update unit tests for changed evaluation and reporting behavior.
Publish the outcome, including inconclusive or negative results. A win-rate
increase against a decaying training opponent alone does not demonstrate
improved play.

## Objective-control reward shaping (16–18)

Keep the terminal win/loss/draw reward and use intermediate objective control
to improve credit assignment. Crossroads credits Wehrmacht for every
objective Airborne does not occupy, including empty ones. Shape actual
control under that rule. Objective security (positioning, threats, and
reinforcement potential) and combat-power shaping are outside this scope.

## 16 — Objective-control reward shaping

**Specification:** [16-objective-control-reward-shaping.md](16-objective-control-reward-shaping.md).

**Status: complete.** The Gym training adapter supports opt-in shaping
from live objective control and defaults to terminal-only rewards. The
[completion evidence](evidence/16-objective-control-reward-shaping.md)
verifies both seats, discounted totals, reward-only parity and SB3's
bootstrap from the post-arrival cutoff observation. Server-side checks pass.

**Objective:** Give PPO meaningful feedback when control improves or worsens
during a game.

**Bounded scope:** Implement an optional potential-based shaping term using
normalized learner-relative objective margin. Read current occupation at
learner decision boundaries, including intervening opponent actions and
resolved combat; respect the configured scoring side and core scoring rules.
Use the PPO discount factor, zero potential at true termination, and correct
bootstrapping semantics at external truncation. Initialize from the first
actual learner state after opening play. Keep the base terminal reward, core
rules, observations and inference unchanged. Leave the exact potential scale
and transition handling to the specification.

**Dependencies:** 15.

**Observable completion evidence:** Add and update unit tests for both seats,
empty objectives, gains and losses, holds, terminal and truncated transitions,
reset isolation, and discounted shaping totals. Zero shaping reproduces the
existing reward contract.

## 17 — Configure and inspect shaped training

**Specification:** [17-configure-and-inspect-shaped-training.md](17-configure-and-inspect-shaped-training.md).

**Status: complete.** Both trainers expose objective-control weights and record
raw reward components and checkpoint provenance. The inspector can show the
same components without training. Versioned campaigns preflight every loaded
candidate before validation; historical plans still replay. The
[completion evidence](evidence/17-configure-and-inspect-shaped-training.md)
records repeated Crossroads runs, new and historical audit replay, and passing
server-side checks.

**Objective:** Make shaping tunable and reproducible in both PPO training
entry points.

**Bounded scope:** Add a validated shaping weight, with zero selecting the
terminal-only baseline. Record the reward definition, weight and discount
factor in campaign and checkpoint provenance. Expose base and shaping reward
components separately in training and inspection evidence. Preserve existing
artifact loading and historical audit replay. Update training documentation.

**Dependencies:** 16.

**Observable completion evidence:** Add and update unit tests for settings,
reward accounting and artifact compatibility. Seeded masked training runs
with shaping enabled and disabled produce legal orders, reproducible reward
traces and reloadable checkpoints.

## 18 — Evaluate objective-control reward shaping

**Specification:** [18-evaluate-objective-control-reward-shaping.md](18-evaluate-objective-control-reward-shaping.md).

**Status: complete.** All nine runs and 864 validation games completed.
The [official comparison](evidence/18-crossroads-objective-control-evaluation.md)
completed all 704 held-out games and replayed all 33 audit games exactly.
Half-weight shaping versus terminal-only was **inconclusive** (−0.0208
match points per game, paired 95% interval [−0.0573, +0.0156]). Both
shaping arms improved final margin descriptively. The serving checkpoint
remains in place.

**Objective:** Determine whether shaping improves Crossroads playing strength.

**Bounded scope:** Compare terminal-only training with objective-control
shaping under the same opponent curriculum, training budget, model seeds and
architecture. Predeclare shaping weights and selection criteria; select on
validation games and freeze before fresh held-out evaluation against fully
scripted Airborne. Report win/loss/draw, final objective margin, objective
control over time and paired uncertainty. Keep the serving checkpoint unchanged
pending a separate promotion decision.

**Dependencies:** 17.

**Observable completion evidence:** Run the declared comparison across
multiple training seeds, retain reproducible evidence and report positive,
negative or inconclusive results using actual game outcomes. Add and update
unit tests for any changed evaluation and reporting behavior.

## Objective-security reward shaping (19–21)

Objective control alone cannot distinguish a secure objective from one about
to be lost. Evaluate each objective's tactical position before the score
changes. Core victory rules and terminal rewards give PPO the incentive to
learn where to commit forces, including when economy of force pays off.

## 19 — Objective-security evaluation

**Specification:** [19-objective-security-evaluation.md](19-objective-security-evaluation.md).

**Status: complete.** The shared read-only evaluator in
`battle_hexes_core.analysis` returns independent scores and their arithmetic
mean. PPO delegates through its existing adapter.
[Crossroads evidence](evidence/19-crossroads-objective-security.md) shows
equal credit with different security and verifies the 20 ms p95 gate.

**Objective:** Evaluate how securely the learner can retain or recover
objective credit within the remaining game horizon.

**Bounded scope:** Use a read-only evaluator to score each objective
independently from the learner's perspective on a scale of `0` to `1`.
Consider occupation, friendly support, enemy threats, combat strength, terrain,
movement costs and remaining turns, including feasible reinforcements and
counterattacks. Use core movement
and scenario-defined occupation and denial rules. The initial aggregate is the
arithmetic mean of all individual scores, with no force allocation or victory
threshold in the evaluator. Keep it inexpensive enough for training and
independent of any particular scenario.

**Dependencies:** 18.

**Observable completion evidence:** Add and update unit tests for individual
scores, mean aggregation, scenario independence and equal-control positions
with different security. Verify deterministic, bounded scores and no mutation
of core state. Inspect Crossroads examples covering safe empty objectives,
threatened defenders, supporting forces, recoverable objectives and late play.

## 20 — Objective-security reward shaping

**Specification:** [20-objective-security-reward-shaping.md](20-objective-security-reward-shaping.md).

**Status: complete.** Both trainers and the inspector support independent
control and security weights. The
[completion evidence](evidence/20-crossroads-objective-security-shaping.md)
records zero-security backward parity, repeatable bounded training, and exact
replays for the new campaign and the retained 09c and increment 18 audits.

**Objective:** Encourage improvements in objective security during PPO play.

**Bounded scope:** Extend the shaping mechanism from 16–17 with a separate,
configurable potential using increment 19's mean security and a separate
weight. Reuse the discount, reset, termination and truncation semantics.
Support security shaping alone or combined with objective-control shaping;
a zero security weight preserves the existing rewards. Record both components
separately in training and inspection evidence and checkpoint provenance.
Keep terminal rewards, core rules, observation/action spaces and frozen
inference unchanged. Within each campaign, preflight all candidates before
its first validation game and preflight the frozen selection before held-out
or audit replay. Increment 21 owns preflight across comparison arms.

**Dependencies:** 19 and 17.

**Observable completion evidence:** Add and update unit tests for potential
changes, independent weights, combined rewards, episode boundaries and
artifact compatibility. Seeded training produces reproducible reward traces,
legal orders and reloadable checkpoints. Verify disabled-shaping regressions,
including zero-security parity against pre-20 control-only behavior. Verify
historical reader compatibility on the new implementation separately from
exact replay on the recorded source and runtime.

## 21 — Evaluate objective-security reward shaping

**Specification:** [21-evaluate-objective-security-reward-shaping.md](21-evaluate-objective-security-reward-shaping.md).

**Status: complete.** All six runs, 576 validation games and 512 held-out
games completed; all 24 audit games replayed exactly without unselected
checkpoint archives. The [official comparison](evidence/21-crossroads-objective-security-evaluation.md)
supports security shaping (+0.09375 match points per game, paired 95%
interval [+0.05729, +0.13021]). Most of the gain came from one model seed;
both arms trailed scripted Wehrmacht. The 09c serving checkpoint remains in
place.

**Objective:** Determine whether security shaping improves play against
competent opposition.

**Bounded scope:** Compare the baseline informed by increment 18 with otherwise
identical training that adds objective-security shaping. Hold the opponent
curriculum, objective-control weight, training budget, model architecture and
model seeds constant. Predeclare weights and checkpoint selection; freeze on
validation before fresh held-out Crossroads games against fully scripted
Airborne. Measure actual outcomes, objective margin and control over time.
Inspect how policies position units and respond to threats without requiring
a particular strategy. Retain paired uncertainty and evidence; preserve the
serving checkpoint pending a promotion decision.

Preflight all campaigns in all comparison arms before any arm plays a
validation game or freezes a selection. Each campaign uses increment 20's
candidate checks; the comparison enforces the all-arm gate.

**Dependencies:** 20.

**Observable completion evidence:** Complete the comparison across multiple
training seeds and report positive, negative or inconclusive results.
Add and update unit tests for changed evaluation or reporting behavior.
Verify that a malformed checkpoint in a later arm prevents every arm from
playing or freezing.
Do not use improved security scores alone as evidence of stronger play.

## Further strength work

Later increments should be chosen using the evidence. The broader goals
remain defining good Crossroads play beyond win rate, addressing measured
tactical and objective-control weaknesses, conducting structured human play,
and preserving human-versus-PPO parity as stronger checkpoints become
available. Candidates include combat-power shaping, richer observations, self-play,
and additional scenarios.

After each increment is implemented and verified, update this schedule with
its specification, delivery status and evidence, and update
[PPO.md](../../battle_agent_rl/PPO.md) and
[PPO-EXPLAINER.md](../../battle_agent_rl/PPO-EXPLAINER.md) as appropriate.

## Open Questions

No questions.
