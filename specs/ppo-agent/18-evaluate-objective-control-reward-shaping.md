---
title: "PPO Agent 18: Evaluate objective-control reward shaping"
date_created: 2026-12-28
tags: [process, ppo, crossroads, evaluation]
---

# Introduction

Test whether the objective-control feedback delivered in increments 16–17
improves Crossroads play against fully scripted Airborne. Measure strength
using core game outcomes on fresh seeds.

## 1. Purpose & Scope

Deliver one predeclared, replayable Proximal Policy Optimization (PPO)
experiment. Vary only the objective-control shaping weight within each
matched training seed. Keep core rules, scenario data, the reward formula,
model architecture, observation/action contracts and serving unchanged.
Objective-security shaping, tuning after results and checkpoint promotion
are outside this increment.

## 2. Definitions

- **Match points:** `1` for a core win, `0.5` for a draw and `0` for a loss,
  from Wehrmacht's perspective.
- **Objective margin:** Wehrmacht's final core objective score minus
  Airborne's. Crossroads credits Wehrmacht for every objective Airborne
  does not occupy, including empty ones.
- **Accepted order:** A legal learner action consumed by the environment,
  including hold. Opponent orders and resets do not count.
- **Held-out seed block:** All official matchups on the same game seed,
  each with fresh game and controller state.

## 3. Requirements, Constraints & Guidelines

### REQ-001 — Fix the training protocol

Use `d_day_crossroads` version `1`, raw scenario SHA-256
`325d4c799884b1b15251b2ea167a32868e82d5d2627dd7d08fb5793b0b5bfe68`
from revision `ff04321c81956ad420ca158f17748fbe400ab399`. PPO plays
Wehrmacht (seat `1`); Airborne opens (seat `0`). Use the full eight-turn
scenario horizon with no external cycle cap in any stage.

| Setting | Predeclared value |
| --- | --- |
| Training arms | `terminal-only`: weight `0.0`; `half-weight`: `0.5` (primary); `unit-weight`: `1.0` (descriptive) |
| Model seeds | `9012`, `9013`, `9014` in every arm, initialized from scratch |
| Budget | `8192` accepted orders per run, one CPU environment, rollout `128`, batch `64`, `10` epochs |
| Eligible checkpoints | Post-update at `2048`, `4096`, `6144`, `8192` orders (`checkpoint_interval: 16` rollouts) |
| Training opponent | `scripted-live` Airborne, schedule version `2`, `epsilon_start: 0.25`, `epsilon_end: 0.25`, `epsilon_decay_steps: 4096` |
| Scripted openings | `{"mode": "randomized", "balanced_probability": 0.5}` in training and evaluation |
| Training pools by model seed | `9012`: `300000:308193`; `9013`: `310000:318193`; `9014`: `320000:328193` |
| Shared validation seeds | `330000:330024` |
| Shared held-out seeds | `340000:340064` |

Seed ranges are start-inclusive and stop-exclusive. Use the existing campaign
algorithm settings, including `gamma: 0.99` for both PPO and shaping, and
`MultiInputPolicy` with separate `[64,64]` Tanh policy/value networks. Use the
pinned x86_64 CPU runtime with deterministic Torch operations and one intra-op
and one inter-op thread. Require identical initial policy tensor digests for
the three arms of each model seed. Use the same ordered training pool and
the increment 14 reset and movement RNG protocol; different episode lengths
may cause arms to consume different portions of the pool.

Write a versioned official experiment plan before training. Bind all nine
resolved campaign plans, the evaluation protocol, the full source commit ID
from a clean checkout, and the pinned runtime actually in use. The runtime
binding includes CPU architecture, Python version, resolved dependency versions
and builds, and determinism settings. The source commit identifies the code
running every stage, including the scripted controllers; a controller ID and
the scenario revision alone do not establish that identity.

Before training, validation, held-out evaluation and audit replay, verify that
the running source comes from a clean checkout at the bound commit and that
the runtime matches the plan. Reject a missing or mismatched binding, or a
dirty checkout, before any game starts. Do not rewrite the binding to accept
a different checkout or runtime. Keep budgets and seeds fixed regardless of
intermediate results.

### REQ-002 — Select on validation and freeze

Use increment 17 preflight checks for every candidate before its run's
validation begins, including loaded `gamma`, reward and reset provenance.
Evaluate each candidate deterministically with live masks on all 24
validation seeds against `scripted-live` Airborne at epsilon `0`. Rank
within each run by descending total match points, descending total final
objective margin, ascending checkpoint step, then lexicographic relative
candidate path. Require all **864 validation games** to complete. Select one
checkpoint per run, with no ranking or elimination of arms or model seeds.

Freeze all nine selections and bind their per-run freeze and selected artifact
identities to the experiment plan before any held-out game. Bind the published
09c serving artifact and the scripted Wehrmacht comparator to the same
protocol. Reject missing or inconsistent bindings before play. Freeze
identity and selected artifacts must survive evaluation and replay unchanged.

### REQ-003 — Evaluate the complete held-out matrix

For each of the 64 seeds, play all nine selected policies, the frozen
09c PPO checkpoint and `scripted-live` Wehrmacht at epsilon `0`:
**704 games**. Every game uses `scripted-live` Airborne at epsilon `0`.
Seeded opening variation still applies. Use deterministic masked inference
without learning. Verify identical Airborne assignments, orders and events
through the opening handoff or core ending within each seed block. Later
rolls may diverge with play.

Reject missing, duplicate or unexpected cells, illegal orders, external
cutoffs, opening mismatches and artifact or policy mutations. Preserve
failure evidence and issue no verdict for an invalid experiment.

### REQ-004 — Report outcomes, objective control and paired uncertainty

- For each policy and training arm, report scheduled and completed games,
  core win/loss/draw counts and rates, and final objective margin
  distribution and mean. Core determines the outcome even when final score
  would suggest a different result.
- Reuse the increment 15 objective-control sampling: after arrivals at
  the start of each Airborne movement phase, before its first order or
  empty-turn advance, and separately at the actual core ending. Report each
  objective's Airborne occupation rate and mean objectives credited to
  each side. Label cycle-start summaries **conditional on reaching that
  cycle** and show the number of contributing games for each policy and
  each training arm at every cycle. Explain that late-cycle averages may
  compare different subsets of games because some games end earlier. Keep
  terminal samples and their counts separate; do not carry an ending forward
  into unreached cycles. This conditioning applies only to cycle-start
  summaries; the paired match-point verdict still uses all held-out blocks.
- The **primary contrast** is `half-weight − terminal-only` in held-out
  match points per game. Within each held-out seed, difference the two
  arms at each matched model seed and average the three differences equally.
  Average those block effects across the 64 held-out seeds. Report individual
  model-seed effects as well. Report `unit-weight − terminal-only`,
  arm comparisons to 09c PPO and scripted Wehrmacht, and final-margin
  contrasts as descriptive results. For a comparator with one policy, pair
  each arm policy with that comparator on the same held-out seed.
- For each aggregate contrast, reuse increment 15's paired percentile
  bootstrap: 10,000 draws of 64 whole seed blocks with replacement from
  ascending seed order, using a fresh `random.Random(0)` per contrast. Sum in
  half-point units for match points and whole points for margin. Use sorted
  replicate indices `249` and `9749` (zero-based) for the 95% interval;
  divide by `2 × 3 × 64` for match points and `3 × 64` for margin. This
  interval is conditional on the trained policies; it does not estimate
  uncertainty over new training runs.
- The primary result **supports half-weight shaping** if the lower endpoint
  is strictly positive, **favors terminal-only** if the upper endpoint is
  strictly negative, and is **inconclusive** otherwise. Decide on unrounded
  endpoint sums. The unit-weight result, margins and training rewards cannot
  override the primary verdict. Report them separately and discuss what
  the results imply for later reward-shaping work.

## 4. Interfaces & Data Contracts

Provide `train`, `validate`, `held-out`, `held-out --replay-audit` and
`report` commands in `battle_agent_rl.experiments.ppo`, using an explicit
non-serving `--run-dir`. Reuse campaign training, preflight, selection
and artifact storage, and increment 15's game evaluation, objective sampling
and paired arithmetic where applicable. Preserve historical campaign and
increment 15 command behavior and evidence formats.

| Evidence | Required contents |
| --- | --- |
| Experiment plan and freeze | Protocol version, clean source commit ID and pinned runtime binding, scenario and split identities, resolved campaign plans and digests keyed by arm and model seed, selection/reporting rules, and frozen run and comparator bindings |
| Training and validation | Existing campaign records including reset logs, ordered reward components, initial/candidate policy digests, candidate manifests, per-game validation results and rankings, and each selected manifest and checkpoint |
| Held-out games | One row per `(game_seed, policy_id)` with opening record, core outcome and ending, final scores, and ordered control samples; identify arm, model seed, step and artifact for trained policies |
| Reports and audit | Machine-readable and readable reports with validity, per-seed contrast inputs, estimates, intervals and verdict; full masks, orders, events, scores, endings and objective samples for the first three seed blocks (`340000`–`340002`, **33 games**) |

## 5. Acceptance Criteria

- **AC-001:** All nine runs collect 8,192 legal orders, record an increment
  17 reward row per order and produce four changed, reloadable post-update
  checkpoints each. Matched initial digests agree, and logs and manifests
  verify the declared discount and weight, including zero shaping for the
  control.
- **AC-002:** All 864 validation games complete and establish nine immutable
  selections before the first of 704 held-out games. Every held-out game
  completes under core rules and matches its block's opening.
- **AC-003:** A fresh process reproduces all 33 audit games exactly without
  unselected checkpoint ZIPs. The reports regenerate from retained records;
  the serving bundle matches its published identity before and after.
- **AC-004:** Before training, the official plan binds the clean source commit
  and pinned runtime. Training, validation, held-out evaluation and audit
  replay each verify both before any game. Each rejects a missing binding,
  dirty checkout, different commit (even if controller IDs are unchanged),
  or runtime mismatch with zero games played.
- **AC-005:** Both report formats identify cycle-start summaries as conditional
  on reaching the cycle and show contributing game counts for each policy
  and arm at each cycle, including when games end early. The readable report
  explains why late-cycle subsets can differ. Terminal samples remain
  separate, and the primary verdict still uses all paired held-out blocks.

## 6. Test Automation Strategy

Use focused Python tests for changed orchestration and reporting. Cover exact
weight/seed pairing and disjoint splits, scripted-only ranking and ties,
all-runs freeze and provenance gates (including source and runtime checks
in every stage that plays games), invalid matrix rejection, and report
regeneration. Use early-ending games to verify reporting with different
cycle-start denominators. Use synthetic rows to verify the primary contrast,
paired interval arithmetic and all verdict boundaries, including an exactly zero
endpoint and a descriptive result with the opposite sign. Exercise the
commands on a bounded fixture; keep the full strength experiment out of
routine tests. Run `./server-side-checks.sh` and verify historical audit
replay if shared evaluation or replay code changes.

## 7. Rationale & Context

Increment 15 did not establish that decay improves on fixed `0.25` epsilon.
Keeping the fixed schedule in all arms isolates the reward setting. Weight
`0.5` makes the fractional setting verified in increment 17 the primary
test; weight `1.0` shows how the original unit scale fares without letting
held-out results choose a winner. Serving and scripted comparators put the
effect size in context. The finding applies to Crossroads at this budget
and opponent schedule.

## 8. Dependencies & External Integrations

Requires increment 17's versioned reward evidence and artifact preflight,
the increment 15 comparison utilities, and the pinned Python CPU trainer
used for the 09c benchmark. No external service or new dependency is needed.

## 9. Examples & Edge Cases

- Primary differences of `+1`, `0` and `−0.5` across model seeds on one
  held-out seed yield a block effect of `+1/6` match points per game.
- A primary interval with endpoint sums `[0, 12]` is inconclusive even
  when unit weight's descriptive interval lies entirely above zero.
- A core ending in cycle 4 contributes its cycle-start and terminal
  samples separately and contributes no samples to cycles 5–8.

## 10. Validation Criteria

Publish the realized comparison at `evidence/18-crossroads-objective-control-evaluation.md`
with the executed commands, the official plan's preflight-verified source
and runtime binding, scenario identity, and locations of retained evidence
and reloadable selections. Include fresh-process replay and report-regeneration
instructions.
A positive, negative or inconclusive primary result can complete the increment.
Update the schedule and PPO guides after verification.

## 11. Related Specifications / Further Reading

- [Schedule 3: Crossroads playing strength](crossroads-strength-schedule.md#18--evaluate-objective-control-reward-shaping)
- [15: Evaluate the stochastic scripted curriculum](15-evaluate-stochastic-scripted-curriculum.md)
- [16: Objective-control reward shaping](16-objective-control-reward-shaping.md)
- [17: Configure and inspect shaped training](17-configure-and-inspect-shaped-training.md)
- [09c: Serving checkpoint identity and benchmark](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
