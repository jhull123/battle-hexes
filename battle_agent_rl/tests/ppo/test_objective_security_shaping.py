"""Security shaping uses the real learner's mean at each live boundary."""

import json

import numpy as np
import pytest

from battle_agent_rl.ppo import reward_shaping
from battle_agent_rl.ppo.decision_actions import pending_at_movement_start
from battle_agent_rl.ppo.decision_controller import choose_action
from battle_agent_rl.ppo.objective_security import evaluate_objective_security
from battle_agent_rl.ppo.reward_shaping import TrainingReward
from battle_agent_rl.ppo.scenario_gym import MaskedScenarioEnv
from battle_agent_rl.ppo.scenario_inspection import inspect
from battle_agent_rl.ppo.scenario_task import ScenarioTask


@pytest.mark.parametrize("seat", [0, 1])
def test_hold_discount_and_reset_use_learner_perspective(small_scenario, seat):
    payload = small_scenario.model_dump(mode="json")
    payload["units"] = [dict(unit, movement=0) for unit in payload["units"]]
    payload["hex_data"] = [
        {"coords": [4, 0], "units": ["Scout"]},
        {"coords": [4, 1], "units": ["Support"]},
        {"coords": [0, 6], "units": ["Guard"]},
        {"coords": [0, 5], "units": ["Reserve"]},
    ]
    payload["objectives"] = [{"coords": [4, 0] if seat == 0 else [1, 0],
                              "points": 1, "type": "occupy"}]
    payload["reinforcements"] = []
    task = ScenarioTask(small_scenario.model_validate(payload), seat)
    env = MaskedScenarioEnv(task, opponent_policy="hold",
                            training_reward=TrainingReward(
                                gamma=0.75, objective_security_weight=0.5))
    for seed in (17, 18):
        env.reset(seed=seed)
        game_env = env.game_env
        expected = evaluate_objective_security(
            game_env.binding, game_env.pending).aggregate
        assert expected == 1.0
        action = env.action_masks().nonzero()[0][0]
        _, reward, terminated, truncated, _ = env.step(action)
        assert not terminated and not truncated
        assert env.last_reward_step["security_phi_before"] == expected
        assert env.last_reward_step["security_phi_after"] == expected
        assert reward == -0.125


def test_security_responds_before_live_credit_changes(crossroads_task):
    lines = []
    inspect(crossroads_task, seed=0, policy="scripted-live",
            opponent_policy="scripted-live", cycle_limit=2,
            training_reward=TrainingReward(0.5, 1.0, 1.0), output=lines.append)
    rows = [json.loads(line) for line in lines]
    steps = [row for row in rows if row["kind"] == "transition"]
    assert any(
        row["phi_before"] == row["phi_after"] == 1
        and row["objective_control_shaping_reward"] == 0
        and row["objective_security_shaping_reward"] != 0
        for row in steps
    )


def _paired_steps(shaped, baseline):
    while not shaped.game_env.done:
        env = baseline.game_env
        action = choose_action(env.binding, env.pending, "hold", None)
        obs, base, *ending = baseline.step(action)
        adjusted, reward, *shaped_ending = shaped.step(action)
        row = shaped.last_reward_step
        assert base == row["base_reward"]
        assert reward == base + row["shaping_reward"]
        assert shaped_ending == ending
        np.testing.assert_equal(adjusted, obs)
        np.testing.assert_equal(shaped.action_masks(), baseline.action_masks())
        assert shaped.game_env.rng.getstate() == env.rng.getstate()
        yield row


@pytest.mark.parametrize("cap", [2, None], ids=["cutoff", "completion"])
@pytest.mark.parametrize("seat", [0, 1])
def test_security_telescope_and_boundary_availability(
        crossroads_task, cap, seat, monkeypatch):
    calls = []

    def evaluate(binding, pending):
        calls.append(frozenset(pending))
        return evaluate_objective_security(binding, pending)

    monkeypatch.setattr(
        reward_shaping, "evaluate_objective_security", evaluate)
    task = ScenarioTask(crossroads_task.scenario, learner_seat=seat)
    baseline = MaskedScenarioEnv(task, cap)
    settings = TrainingReward(0.5, objective_security_weight=0.5)
    shaped = MaskedScenarioEnv(task, cap, training_reward=settings)
    baseline.reset(seed=17)
    shaped.reset(seed=17)
    with pytest.raises(ValueError):
        shaped.step(-1)
    assert len(calls) == 1
    rows = list(_paired_steps(shaped, baseline))
    assert len(calls) == len(rows) + int(cap is not None)
    assert calls[1] < calls[0]  # The first hold spends an order.
    last = rows[-1]
    if cap is None:
        assert last["terminated"] and last["security_phi_after"] == 0.0
    else:
        env = shaped.game_env
        assert last["truncated"] and not env.pending
        current = env.binding if seat == 0 else env.opponent_binding
        assert calls[-1] == pending_at_movement_start(current)
        assert calls[-1]
    for prefix, term in (("", "control"), ("security_", "security")):
        key = f"objective_{term}_shaping_reward"
        total = sum(settings.gamma ** i * row[key]
                    for i, row in enumerate(rows))
        assert total == pytest.approx(0.5 * (
            settings.gamma ** len(rows) * last[f"{prefix}phi_after"]
            - rows[0][f"{prefix}phi_before"]))


def test_disabled_security_does_not_evaluate(crossroads_task, monkeypatch):
    def fail(*args):
        pytest.fail("Disabled security evaluated the board")

    monkeypatch.setattr(reward_shaping, "evaluate_objective_security", fail)
    env = MaskedScenarioEnv(
        crossroads_task, 1, training_reward=TrainingReward(0.5),
    )
    env.reset(seed=17)
    while not env.game_env.done:
        env.step(env.action_masks().nonzero()[0][0])
        row = env.last_reward_step
        assert row["objective_security_shaping_reward"] == 0
        assert row["security_phi_before"] is None
        assert row["security_phi_after"] is None
