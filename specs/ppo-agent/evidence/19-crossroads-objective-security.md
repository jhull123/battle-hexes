# 19 — Crossroads objective-security evaluation

The [increment 19 evaluator](../19-objective-security-evaluation.md) reads
a core game and reports tactical security for each objective. The mean
combines independent scores; it does not select objectives or commit units.

## Position checks

The timed sample includes these first movement decisions for seed `0`.
Live points are Wehrmacht–Airborne (learner–opponent); security is from Wehrmacht's perspective.

| Round | Live points | `(2, 3)` | `(3, 15)` | `(6, 9)` | Mean |
| ---: | :---: | ---: | ---: | ---: | ---: |
| 1 | 3–0 | 0.815951 | 0.887153 | 0.770241 | 0.824448 |
| 2 | 3–0 | 0.885671 | 0.861338 | 0.664430 | 0.803813 |
| 3 | 2–1 | 0.884793 | 0.892704 | 0.259259 | 0.678919 |
| 6 | 2–1 | 0.856597 | 0.782609 | 0.137931 | 0.592379 |

Airborne's first two turns leave live credit unchanged but reduce Wehrmacht's
security at `(6, 9)`. Once Airborne occupies it, Wehrmacht still has some
prospect of regaining credit.

The [focused tests](../../../battle_hexes_core/tests/analysis/test_objective_security.py)
also construct a controlled Crossroads position. Start from the core
scenario at seed `17`, set the round to `8` with Airborne moving first, and
place Airborne units in ID order at `(17, 0)` through `(17, 5)`. All Airborne
orders are unspent. With the objective `(2, 3)` empty and out of reach, its
security is `1.0`. Move the first Airborne unit to `(2, 2)` and that same
empty objective scores `7/12`; Wehrmacht still gets live credit for all
three objectives. Move the unit onto `(2, 3)` and the objective changes
credit, but its security for Wehrmacht is `4/19` because it can still
counterattack. The corresponding means are `1.0`, `31/36` and `14/19`.
Other tests isolate stronger defensive terrain, friendly support, legal
follow-up after contact, pinned attackers and projected reinforcement entry.

## Reproduce the positions and benchmark

From the repository root, activate the
[pinned x86 CPU runtime](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete).
This command plays seeds `0` through `5` with both seats using live scripted
play at epsilon zero and the default seeded openings. It scores every
Wehrmacht movement decision up to core completion. A label of `0/3/0` means
seed 0, round 3, no learner orders accepted in that round's movement phase.
The seed, controllers and accepted-order count are enough to recreate the
position and its pending orders.

The first episode reset is used for five untimed warm-up calls. Timings
measure the existing PPO entry point, which calls the shared evaluator.
Game setup, policy actions, output and a direct core parity check for each
state are outside the timing. The 95th percentile uses the nearest rank
(`ceil(0.95 × sample_count)`).

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python - <<'PY'
from collections import Counter
from math import ceil
from statistics import median
from time import perf_counter_ns

from battle_hexes_core.analysis import evaluate_objective_security

from battle_agent_rl.ppo.objective_security import (
    evaluate_objective_security as evaluate_for_ppo,
)
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_task import ScenarioTask

task = ScenarioTask.load("d_day_crossroads", learner_seat=1)
env = ScenarioEnvironment(task, opponent_policy="scripted-live")
env.reset(0, learner_policy="scripted-live")
for _ in range(5):
    evaluate_for_ppo(env.binding, env.pending)

timings = []
round_counts = Counter()
for seed in range(6):
    transition = env.reset(seed, learner_policy="scripted-live")
    decisions = Counter()
    while not env.done:
        turn = env.game.turn_number
        start = perf_counter_ns()
        result = evaluate_for_ppo(env.binding, env.pending)
        timings.append((perf_counter_ns() - start) / 1_000_000)
        assert result == evaluate_objective_security(
            env.game, env.learner, env.pending)
        if seed == 0 and decisions[turn] == 0:
            scores = [(row.coords, int(row.credited), round(row.security, 6))
                      for row in result.objectives]
            print(f"{seed}/{turn}/0", transition.info["scores"], scores,
                  round(result.aggregate, 6))
        decisions[turn] += 1
        round_counts[turn] += 1
        transition = env.step(env.choose_learner_action())
    assert transition.terminated

ordered = sorted(timings)
p95 = ordered[ceil(0.95 * len(ordered)) - 1]
print("movement states:", len(ordered), sorted(round_counts.items()))
print(f"median: {median(ordered):.3f} ms; p95: {p95:.3f} ms")
assert len(ordered) >= 100 and p95 <= 20
PY
```

The sample covered 133 movement decisions across all eight rounds, with
18, 14, 25, 23, 17, 14, 12 and 10 decisions per round. On Linux x86_64
with an Intel Core i5-1230U, Python 3.12.16, NumPy 2.5.4, PyTorch `2.5.1+cpu`,
Gymnasium 1.2.3 and Stable-Baselines3/SB3-Contrib 2.8.0, median evaluation
time was **9.963 ms** and p95 was **14.353 ms**, below the 20 ms gate.
The adapter and direct core calls agreed on every state. The position scores
and aggregate from all 133 states matched the original implementation at
`d7c7586`. Both runs produced SHA-256
`347d50cfe788951fc018e815492c0d2d9c7a1f06c0d494e41e08b6a2600f86af`
over the results converted with `dataclasses.asdict` in seed and decision
order, serialized with `json.dumps(rows, sort_keys=True)`.
An additional comparison across both perspectives, using seeds `0`–`2`
with a two-round cutoff and with the full horizon, matched all 247 results,
including the cutoff and completed states.

## Regression checks

`./server-side-checks.sh` passed: 235 core, 476 agent and 326 API tests
(11 API integration skips), plus the inspection smokes and all linters.

The 21 focused metric tests run with only core on `PYTHONPATH`:

```sh
(cd battle_hexes_core && PYTHONPATH="$PWD/src" python -m pytest tests/analysis)
```

A separate `python -S` smoke test evaluated a game built from core classes
with no installed packages on the import path. The three PPO tests cover
adapter parity at live, cutoff and completed boundaries, and preserve the
binding's objective order when it differs from core's presentation order.
The [retained 09c audit](09c-crossroads-benchmark.md#reproduce-and-inspect)
also replayed all 36 games exactly after the refactor.
