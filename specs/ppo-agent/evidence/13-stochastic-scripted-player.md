# 13 — Stochastic scripted player

[Increment 13](../13-stochastic-scripted-player.md) adds epsilon to
`ScriptedPlayer` for ordinary batch plans and live single orders. Both use
the same destination selector and core reachability. At zero epsilon, the
player follows its script without creating or drawing from a movement RNG.

## Seeded live replay

From the repository root with Python 3.12 and the server test dependencies:

```sh
PYTHONPATH=battle_hexes_core/src:battle_agent_rl/src \
  python -m pytest -q battle_agent_rl/tests/ppo/test_scenario_scripted.py \
  -k seeded_stochastic_crossroads_replay
```

The test replaces the environment's scripted player factory for Airborne
only. Both seats use randomized openings at the existing default balanced
probability (`0.5`), derived from game seed `17`. Core uses its usual
`Random(17)`; stochastic Airborne uses a fresh `Random(1700)` at epsilon
`0.5`; Wehrmacht stays at zero epsilon. The task runs all eight Crossroads
turns from the Wehrmacht learner perspective.

On Python 3.12.16 / NumPy 2.5.4, two fresh runs matched opening assignments,
all 79 orders, eight defensive-fire events, three combat events, one
reinforcement deployment, and the core ending. Wehrmacht won 3–0 on
objective control. With explicit zero epsilon the trace matched the default
factory's full trace; with `0.5` the opening assignments still matched and
the opening turn orders differed.

## Completion checks

| Criteria | Verified |
| --- | --- |
| AC-001–AC-003 | Validation, no movement draws at zero, sampling at one, the intermediate threshold, stable legal candidates including hold, and movement with no assigned objective or no objectives on the board. |
| AC-004 | Batch reachability reflects earlier projected plans. A controlled fire outcome changes the next live choice. Live holds spend the pending order, empty turns issue no orders, and delayed reinforcements sample only after deployment and normal assignment. |
| AC-005 | Seeded replay matches; movement selection does not advance core RNG or change the opening assignments. All 36 retained [09c audit games](09c-crossroads-benchmark.md#reproduce-and-inspect) replay exactly. |

`./server-side-checks.sh` passed: **212 core, 346 agent, and 314 API tests**
with 11 DynamoDB integration skips. The inspection smokes, Flake8, Ruff and
Pylint checks passed.
