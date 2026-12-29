---
title: "PPO Agent 21: Evaluate objective-security reward shaping"
date_created: 2026-12-29
tags: [process, ppo, crossroads, evaluation]
---

# Introduction

Test whether the objective-security feedback delivered in increment 20 improves
Crossroads play against fully scripted Airborne. Use game outcomes on fresh
seeds to decide the comparison.

## 1. Purpose & Scope

Run one predeclared, paired Proximal Policy Optimization (PPO) experiment.
Change only the security shaping weight within each matched model seed.
Reuse the existing campaign, reward and frozen-policy paths. Core rules,
scenario data, model inputs, actions, masks and the published 09c serving
bundle stay fixed. Combined shaping, weight tuning and checkpoint promotion
are outside this increment.

## 2. Definitions

- **Objective security:** The existing read-only estimate of the learner's
  ability to retain or recover objective credit. The shaping potential is the
  mean of the individual objective scores; it is not a win probability.
- **Match points:** `1` for a core win, `0.5` for a draw and `0` for a loss,
  from Wehrmacht's perspective. **Final objective margin** is Wehrmacht's
  final core score minus Airborne's. Wehrmacht receives credit for every
  objective Airborne does not occupy, including empty ones.
- **Accepted order:** One legal learner action consumed by the environment,
  including hold. Opponent orders and resets do not count.
- **Held-out seed block:** All official matchups on one game seed, each with
  fresh game and controller state.

## 3. Requirements, Constraints & Guidelines

### REQ-001 — Fix the training protocol

Use `d_day_crossroads` version `1`, raw scenario SHA-256
`325d4c799884b1b15251b2ea167a32868e82d5d2627dd7d08fb5793b0b5bfe68`
from scenario revision `ff04321c81956ad420ca158f17748fbe400ab399`.
PPO plays Wehrmacht (seat `1`); Airborne opens (seat `0`). Use the full
eight-turn scenario with no external cycle cap in any stage.

| Setting | Predeclared value |
| --- | --- |
| Arms | `terminal-only`: `objective_security_weight: 0.0`; `security-half-weight`: `objective_security_weight: 0.5` |
| Shared reward settings | `objective_control_weight: 0.0`, PPO and shaping `gamma: 0.99` |
| Model seeds | `9022`, `9023`, `9024` in both arms; initialize from scratch |
| Budget and architecture | `8192` accepted orders per run, one CPU environment, rollout `128`, batch `64`, `10` epochs; `MultiInputPolicy`, separate `[64, 64]` Tanh policy/value networks |
| Eligible checkpoints | Post-update at `2048`, `4096`, `6144`, `8192` orders (`checkpoint_interval: 16` rollouts) |
| Training opponent | `scripted-live` Airborne, schedule version `2`, `epsilon_start: 0.25`, `epsilon_end: 0.25`, `epsilon_decay_steps: 4096` |
| Scripted openings | `{"mode": "randomized", "balanced_probability": 0.5}` in training and evaluation |
| Training pools by model seed | `9022`: `350000:358193`; `9023`: `360000:368193`; `9024`: `370000:378193` |
| Shared validation seeds | `380000:380024` |
| Shared held-out seeds | `390000:390064` |

Ranges are start-inclusive and stop-exclusive. Use the remaining algorithm
settings and reset/seed protocol of increment 18. Require equal initial
policy tensor digests within each model-seed pair and use the same ordered
training seed pool for both runs; episode lengths may differ.

Before training, write a versioned experiment plan binding all six resolved
format-2 campaign plans, the evaluation protocol, the full clean source commit
and the pinned x86_64 CPU runtime, including dependency versions and builds,
deterministic Torch operations and one intra-op and one inter-op thread.
Verify these bindings before training, validation, held-out play and audit
replay. Reject mismatches before playing and keep the plan fixed regardless
of results.

### REQ-002 — Preflight the whole comparison, then validate and freeze

Before the first validation game or any selection write, check all six
campaigns and all 24 candidates. Verify the declared run and candidate sets,
matched initial digests and availability of all validation destinations.
Apply increment 20's campaign preflight to every candidate: training logs,
reward fields and arithmetic, checkpoint identities and compatibility,
reset provenance and loaded model discount. Finish this pass across both
arms before entering any campaign's validation loop. Use the preflighted
models or reload only artifacts with the same verified identities. A failure
in any run produces zero validation games and no per-run or experiment freeze
for that attempt.

Play all 24 validation seeds per candidate with deterministic masked inference
against `scripted-live` Airborne at epsilon `0`. Rank within each run by
descending total match points, descending total final objective margin,
ascending checkpoint step, then lexicographic relative candidate path.
Require all **576 validation games** to reach core completion. Freeze one
checkpoint per run. Bind each per-run freeze to the retained validation
results for all four candidates and to the stored ranking by digest. Bind
the six per-run freezes and artifact identities, the published 09c serving
reference and the scripted comparator protocol to the experiment plan before
held-out play.

Before any held-out or audit replay game, verify every frozen selection and
comparator binding. For each run, verify the validation record digests and
require exactly one core-completed result, with core outcome and final scores,
for every declared `(candidate identity, validation seed)` pair: 24 games
per candidate. Check candidate identities against the retained manifests and
training record. Reject missing, duplicate, unexpected or externally cut-off
results. Recompute the full ranking from those game rows using the tie-breakers
above. Reject any mismatch with the stored ranking or if its recomputed
first-place candidate does not match the frozen checkpoint. This verification
must work from retained records and the selected artifacts without any
unselected checkpoint archives.

### REQ-003 — Run the held-out matrix and inspect actual play

- Play all six frozen policies, 09c PPO and `scripted-live` Wehrmacht at
  epsilon `0` against `scripted-live` Airborne at epsilon `0` on each of the
  64 held-out seeds (**512 games**). Use deterministic masked inference for
  PPO with no learning. Require matching Airborne opening assignments,
  orders and events through the opening handoff or a core ending within
  each block. Later play and rolls may diverge.
- Reject missing, duplicate or unexpected cells, illegal orders, external
  cutoffs, opening mismatches and artifact or policy mutations. Retain
  failure evidence and issue no strength verdict for an invalid experiment.
- Retain full audit traces for the first three held-out blocks (**24 games**).
  For both policies in each of the nine matched training-policy pairs, review
  the opening Wehrmacht movement phase separately. For each policy
  independently, define its **first Wehrmacht response** using the earliest
  cycle whose cycle-start sample shows Airborne occupying at least one
  objective. Record which objectives Airborne occupied at that sample, then
  review the entire Wehrmacht movement phase in that cycle, including holds.
  Record the response as absent if no cycle qualifies or core ends before
  that movement phase starts. If the phase starts with no available orders,
  record it as a phase with zero orders. Mark the opening phase absent if it
  did not occur. Record the game seed, model seed, policy, cycle, relevant unit
  positions or resolved orders, and any resulting control change, fire,
  retreat or combat. Note identical behavior as well as differences. These
  observations are descriptive and cannot change the strength verdict.

### REQ-004 — Compute the primary effect and report diagnostics

- Report scheduled and completed games, core win/loss/draw counts and rates,
  and final margin distribution and mean per policy and arm. Sample objective
  control after arrivals at the start of each Airborne movement phase, before
  its first order or empty-turn advance, and separately at core completion.
  Show per-objective Airborne occupation rates, mean credit for each side and
  contributing game counts. Label cycle-start results conditional on reaching
  the cycle; do not fill unreached cycles with terminal values.
- The primary effect is `security-half-weight − terminal-only` in held-out
  match points per game. For each game seed, difference the two policies at
  each matched model seed and average the three differences equally. Average
  these effects over all 64 blocks and report individual model-seed effects.
  Report final-margin differences and each arm's differences from 09c PPO
  and scripted Wehrmacht as descriptive paired contrasts on the same blocks.
- Reuse the increment 18 percentile bootstrap: 10,000 samples of 64 whole
  seed blocks with replacement from ascending seed order, using a fresh
  `random.Random(0)` per contrast. Sum in integer half-point units for match
  points and whole points for margin; use sorted replicate indices `249` and
  `9749` (zero-based) for the 95% interval. Divide by `2 × 3 × 64` for match
  points or `3 × 64` for margin. This interval measures game-seed variation
  conditional on these trained policies; it does not cover new training runs.
- **Security shaping supported** if the primary interval's lower endpoint is
  strictly positive; **terminal-only favored** if its upper endpoint is
  strictly negative; **inconclusive** otherwise. Use unrounded endpoint sums.
  Margin, control, security scores, training rewards and tactical observations
  cannot override the verdict.

## 4. Interfaces & Data Contracts

Provide `train`, `validate`, `held-out`, `held-out --replay-audit` and `report`
via `battle_agent_rl.experiments.ppo.security_comparison`, with an explicit
non-serving `--run-dir`. Reuse the existing campaign and comparison records;
preserve the historical command interfaces and evidence formats.

| Evidence | Required contents |
| --- | --- |
| Experiment plan and freeze | Versioned protocol, source/runtime and scenario bindings, resolved campaign plan digests keyed by arm and model seed, selection and reporting rules, frozen artifact and comparator bindings; per-run freeze binds all four candidates' validation results and the stored ranking by digest |
| Training and validation | Format-2 reward rows, reset logs, initial and candidate policy digests, and candidate manifests; per-run validation rows keyed by candidate identity and declared game seed, with core completion, outcome and final scores; full ranking and frozen manifest and checkpoint archive |
| Held-out games and audit | One result per `(game_seed, policy_id)` with policy identity, opening record, core outcome and ending, final scores and ordered per-objective control samples; audited Wehrmacht movement phase boundaries, legal indices, selected actions, resolved orders (including holds) and events |
| Reports | `held-out/report.json` and `held-out/report.txt` with validity, paired block inputs, estimates, intervals and verdict; retain the trace review alongside the completion evidence |

## 5. Acceptance Criteria

- **AC-001:** Six runs each collect 8,192 legal orders with one format-2
  reward row per order and four updated, reloadable checkpoints. Initial
  digests match within pairs. Logs and manifests verify both declared weights
  and the shared discount; the baseline reward equals the base reward.
- **AC-002:** A malformed candidate in the last run of the later arm,
  with all earlier candidates valid, causes zero validation games and no
  per-run or experiment freeze. With valid evidence, all 576 games complete
  and the six selections are bound before held-out play.
- **AC-003:** All 512 held-out games complete with matching openings within
  blocks. A fresh process exactly replays all 24 audit games without unselected
  checkpoint archives. Reports regenerate from retained records without play
  and the 09c serving bundle matches its published identity before and after.
- **AC-004:** Both report formats preserve cycle denominators and separate
  terminal samples. The primary verdict uses all 64 blocks. The documented
  trace review covers both policies in all nine matched pairs. For each policy
  it records the opening phase separately and identifies the earliest
  qualifying response cycle, its Airborne-occupied objectives and the full
  Wehrmacht movement phase including holds, or the reason the response was
  absent. The review is separate from the verdict.
- **AC-005:** Held-out and audit replay preflight verify all six rankings and
  frozen winners from the complete retained validation matrices without
  unselected checkpoint archives. Given valid validation results and a valid
  candidate incorrectly recorded as the winner, both entry points reject the
  selection before any game, even when the stored digests agree with the
  retained files.

## 6. Test Automation Strategy

Use focused Python tests and a bounded command fixture for changed behavior.
Exercise the all-arm gate through the normal validation entry point with a
late invalid checkpoint and observable game/freeze checks. Exercise held-out
and audit replay preflight with no unselected archives, incomplete or invalid
validation matrices, a mismatched stored ranking, and a valid nonwinner
recorded as selected despite internally consistent digests. Assert zero games
on rejection. Cover split and pairing integrity, ranking ties, early endings,
invalid held-out matrices, source/runtime and frozen-binding rejection, and
report regeneration. Use audit fixtures where paired policies first qualify
in different cycles, a phase includes holds or has zero orders, no cycle
qualifies, and core ends before a qualifying cycle's Wehrmacht phase starts.
Use synthetic outcomes for paired arithmetic and positive, negative and
exact-zero interval boundaries. Keep the official experiment out of routine
tests.

## 7. Rationale & Context

Increment 18 found better margins descriptively but did not establish a
match-outcome benefit from objective-control shaping. Use terminal-only
training as the fresh baseline and keep control weight at zero in both arms.
One fractional security weight, already exercised in increment 20, tests the
new signal within a comparable budget without selecting a weight on held-out
results. The serving and scripted comparators provide context for the size of
the effect. Conclusions apply to this scenario, training budget and opponent.

## 8. Dependencies & External Integrations

Requires increment 20's reward evidence and campaign preflight, the existing
comparison runner and paired metrics from increments 15 and 18, and the pinned
x86 CPU PPO runtime. No new package or external service is required.

## 9. Examples & Edge Cases

- Matched differences of `+1`, `0` and `−0.5` on one held-out seed give a block
  effect of `+1/6` match points per game.
- A primary interval with endpoint sums `[0, 12]` is inconclusive even if
  final margins improve. A game ending in cycle 4 contributes its recorded
  cycle-4 start and terminal samples separately and no starts for cycles 5–8.

## 10. Validation Criteria

Pass the acceptance criteria and `./server-side-checks.sh`. Verify historical
reader compatibility for any shared evaluation changes; check exact
historical replay on the recorded source/runtime where required by its
bindings. Publish `evidence/21-crossroads-objective-security-evaluation.md`
with the verdict, trace review, executed commands, source/runtime identity,
evidence locations, and instructions for replay and report regeneration.
A positive, negative or inconclusive result can complete the increment.
Update Schedule 3 and both PPO guides after implementation and verification.

## 11. Related Specifications / Further Reading

- [Schedule 3: Increment 21](crossroads-strength-schedule.md#21--evaluate-objective-security-reward-shaping)
- [18: Objective-control comparison](18-evaluate-objective-control-reward-shaping.md) and [result](evidence/18-crossroads-objective-control-evaluation.md)
- [19: Objective-security evaluation](19-objective-security-evaluation.md)
- [20: Objective-security reward shaping](20-objective-security-reward-shaping.md)
- [09c: Serving checkpoint identity and benchmark](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
