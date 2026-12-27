# 16 — Objective-control reward shaping verification

The [implementation specification](../16-objective-control-reward-shaping.md)
was verified with Python 3.12.16, Gymnasium 1.2.3 and SB3/SB3-Contrib 2.8.0.

| Criterion | Evidence |
| --- | --- |
| AC-001 | Controlled scenarios test both learner seats and a second-seat scoring side, empty objectives, stacked units, colocated and zero-point objectives, no objectives, and occupation changes before the scores refresh. |
| AC-002 | Opening play initializes potential. A learner order resolves combat that eliminates an objective occupant; the opponent then occupies a different objective before the next learner decision. Tests also cover gains, losses, holds, invalid actions, and explicit and automatic resets. |
| AC-003 | Win, loss and draw keep their base rewards and use zero terminal potential. The two-order SB3 rollout below verifies cutoff bootstrapping and core completion on the cycle cap. |
| AC-004 | Seed-17 Crossroads runs compare default, explicitly disabled and shaped rewards. Observations, masks, info, endings and core RNG states match at every step. Discounted shaping totals telescope for completion and cutoff. Invalid discount inputs are rejected. |

In the cutoff test, the second-seat learner's potential starts at `1`. On
the wrap into turn 2, a scoring-side reinforcement occupies one of three
objectives. The cutoff observation has potential `1/3` and the raw Gym
reward is `-0.67`. The automatic reset returns an observation with zero
occupied objectives; SB3 instead uses the cutoff's occupied objective
to get the test critic's value of `3`, adding `0.99 * 3` once. The rollout
buffer holds `2.30` for each cutoff. In the core-completion case the base
win reward `+1` and terminal shaping `-1` sum to `0`, and the buffer holds
`0` without a bootstrap.

The focused suite passed **35 tests**. The full server-side check passed:
**212 core, 439 agent, and 326 API tests**, with 11 DynamoDB integration
skips, both inspection smokes, Flake8, Ruff and the Pylint module-length
check. This verifies the reward contract. Strength evaluation belongs to
increment 18.

## Reproduce

From the repository root, activate the
[pinned Python 3.12 CPU environment](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete):

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
python -m pytest -q battle_agent_rl/tests/ppo/test_objective_control_shaping.py \
  battle_agent_rl/tests/ppo/test_scenario_gym_policy.py
./server-side-checks.sh
```
