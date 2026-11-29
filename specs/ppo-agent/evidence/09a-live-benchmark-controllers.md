# 09a — Live benchmark controllers

09a integrates `scripted-live` with 08's structural environment. No campaign
training, checkpoint selection, held-out evaluation or serving change was run.
The [increment 09 spec](../09-crossroads-training-setup.md#3-opponents-and-live-order-integration)
defines the benchmark.

## Replay

From the repository root on Python 3.12.16 / NumPy 2.5.4:

```sh
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
for seat in 0 1; do
  for run in first repeat; do
    python -m battle_agent_rl.ppo.scenario_inspection \
      --scenario d_day_crossroads --learner-seat "$seat" --seed 17 \
      --policy scripted-live --opponent-policy scripted-live \
      --expect-ending completed > "/tmp/opencode/09a-$seat-$run.jsonl"
  done
  cmp "/tmp/opencode/09a-$seat-first.jsonl" "/tmp/opencode/09a-$seat-repeat.jsonl"
done
```

Both pairs matched byte-for-byte. With both seats scripted this is the same
game from two learner perspectives, not two independent samples. The orders
and events also match across those perspectives when orders are labeled by
core seat instead of learner/opponent. Core finished turn 8 (`objective_control`),
scoring Wehrmacht 2 and Airborne 1. Each trace
contains 63 orders, 13 defensive-fire events, 8 combat events and 1 successful
reinforcement deployment (counted once, before the final summary). The seed,
opening settings and realized assignments for both seats appear on reset.

| Learner seat | Learner orders | Replay SHA-256 |
| --- | ---: | --- |
| 0 / Airborne | 36 | `456ca3e74ac07769032ad524417f1e696c585a22f117daada94462b0fd9d441d` |
| 1 / Wehrmacht | 27 | `206d8e1a8869b02c7372708d9116877b62553001f6535584985aefdc81bd7306` |

All three historical 08b [inspection traces](08-executable-environment.md#exact-inspection-commands)
also match their original hashes, including the capped hold game.

## Acceptance checks

| Gate | Observable result |
| --- | --- |
| Fresh seats and seeded openings | Actual scripted players own the scenario units, including reserves. Switching one of the seats to hold does not change the other seat's opening. Reusing the environment creates fresh players, and a new seed can change the assignment. Turn-one arrivals are included in opening assignments. |
| Preparation before selection | In a controlled full-objective fixture the mobile unit takes the alternative objective on its first order, rather than moving toward the old target. The fixed defender explicitly holds. |
| Live second order | When Scout is forced to retreat from `(2, 1)`, Support takes that hex on the next order. If fire has no effect, Scout stays and Support holds. A missing target also holds; a deliberately illegal destination fails rather than becoming hold. Empty turns produce no orders. |
| Actual reinforcement notification | The scripted Wehrmacht receives no assignments with entry blocked on turns 3 and 4. When unblocked, the assignment is recorded during the wrap into turn 5, before Airborne moves. Both arrivals are then eligible for Wehrmacht orders. |
| Regression coverage | Focused scripted/inspection tests also prove the inspector does not import Gymnasium or trainer libraries. The full server checks cover legacy PPO and ordinary batch ScriptedPlayer behavior. |

Focused scripted/inspection checks: **19 passed**. `./server-side-checks.sh`:
**213 core, 360 RL and 282 API tests passed**, with 11 API integration skips.
Flake8, Ruff, the Pylint module-size check and the two legacy inspection smokes
passed.
