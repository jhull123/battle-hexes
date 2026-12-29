"""Live control rewards at learner, completion and cycle-cap boundaries."""

import numpy as np
import pytest
from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import ConvertCallback

from battle_agent_rl.ppo.decision_controller import choose_action
from battle_agent_rl.ppo.decision_actions import pending_at_movement_start
from battle_agent_rl.ppo.objective_security import evaluate_objective_security
from battle_agent_rl.ppo.reward_shaping import TrainingReward
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_gym import MaskedScenarioEnv
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_agent_rl.ppo.scenario_train import Recorder, fit, train


GAMMA = 0.99


def objective(coords, points=1):
    return {"coords": coords, "points": points, "type": "occupy"}


def task_from(scenario, seat, *, objectives, **changes):
    payload = scenario.model_dump(mode="json")
    payload.update(objectives=objectives, **changes)
    return ScenarioTask(scenario.model_validate(payload), seat)


def order(binding, unit_id, row, column):
    slot = binding.spec.learner_ids.index(unit_id)
    cell = row * binding.spec.board_size[1] + column
    return slot * binding.spec.cells + cell


def hold_action(env):
    game_env = env.game_env
    return choose_action(game_env.binding, game_env.pending, "hold", None)


@pytest.mark.parametrize("invalid", [
    True, False, "0.99", -0.01, 1.01, float("nan"), float("inf"),
    float("-inf"),
])
def test_invalid_discount_rejected_at_construction(crossroads_task, invalid):
    with pytest.raises(ValueError, match="objective_control_gamma"):
        MaskedScenarioEnv(crossroads_task, objective_control_gamma=invalid)


@pytest.mark.parametrize("invalid", [
    True, "0.5", None, -0.01, 1.01, float("nan"), float("inf"),
])
@pytest.mark.parametrize("field", [
    "objective_control_weight", "objective_security_weight",
])
def test_invalid_training_weight_does_not_publish(
        crossroads_task, tmp_path, invalid, field):
    directory = tmp_path / "run"
    with pytest.raises(ValueError, match=field):
        train(17, 2, 2, 2, directory, task=crossroads_task, **{field: invalid})
    assert not directory.exists()


def test_fit_shares_programmatic_discount(crossroads_task):
    model, env, recorder, _ = fit(
        17, 2, 2, 2, task=crossroads_task, objective_control_weight=0.5,
        objective_security_weight=1.0,
        algorithm_kwargs={"gamma": 0.25, "n_epochs": 1},
    )
    assert env.training_reward == TrainingReward(0.5, model.gamma, 1.0)
    assert model.gamma == 0.25
    for step in recorder.reward_steps:
        assert step["objective_control_shaping_reward"] == pytest.approx(
            0.5 * (0.25 * step["phi_after"] - step["phi_before"]))
        assert step["objective_security_shaping_reward"] == pytest.approx(
            0.25 * step["security_phi_after"] - step["security_phi_before"])


@pytest.mark.parametrize("seat,scoring_side,bits,reward", [
    (0, "Red", [1, 1, 0], -1 / 3),
    (1, "Red", [1, 1, 0], 1 / 3),
    (1, "Blue", [0, 0, 0], 1),
])
def test_roles_count_objectives_instead_of_units_or_points(
        small_scenario, seat, scoring_side, bits, reward):
    task = task_from(
        small_scenario, seat,
        objectives=[objective([4, 0], 0), objective([4, 0], 7),
                    objective([1, 5], 19)],
        victory={"method": "objective_control", "scoring_side": scoring_side},
        hex_data=[{"coords": [4, 0], "units": ["Scout", "Support"]},
                  {"coords": [0, 6], "units": ["Guard"]}],
        reinforcements=small_scenario.model_dump(mode="json")[
            "reinforcements"][:1],
        stacking_limit=2,
    )
    env = MaskedScenarioEnv(task, opponent_policy="hold",
                            objective_control_gamma=0)
    obs, _ = env.reset(seed=17)
    assert obs["objective_control"].tolist() == bits
    assert env.step(hold_action(env))[1] == pytest.approx(reward)


def test_no_objectives_requires_no_scoring_side(small_scenario):
    task = task_from(small_scenario, 0, objectives=[], victory=None)
    env = MaskedScenarioEnv(
        task, cycle_limit=1, opponent_policy="hold",
        training_reward=TrainingReward(1, 1, 1),
    )
    obs, _ = env.reset(seed=17)
    assert not obs["objective_control"].size
    _, reward, terminated, truncated, _ = env.step(hold_action(env))
    assert reward == 0.0 and truncated and not terminated
    assert env.last_reward_step["security_phi_before"] == 0.0
    assert env.last_reward_step["security_phi_after"] == 0.0


def test_live_gains_and_losses_with_stale_scores(small_scenario):
    task = task_from(
        small_scenario, 0, objectives=[objective([3, 0])],
        hex_data=[{"coords": [4, 0], "units": ["Scout"]},
                  {"coords": [4, 1], "units": ["Support"]},
                  {"coords": [0, 6], "units": ["Guard"]}],
        reinforcements=small_scenario.model_dump(mode="json")[
            "reinforcements"][:1],
    )
    env = MaskedScenarioEnv(task, opponent_policy="hold",
                            objective_control_gamma=GAMMA)
    env.reset(seed=17)
    binding = env.game_env.binding

    obs, reward, *_ = env.step(order(binding, "Scout", 3, 0))
    assert obs["scores"].tolist() == [0, 1]
    assert obs["objective_control"].tolist() == [1]
    assert reward == pytest.approx(GAMMA + 1)

    obs, reward, *_ = env.step(hold_action(env))
    assert obs["scores"].tolist() == [1, 0]
    assert reward == pytest.approx(GAMMA - 1)

    obs, reward, *_ = env.step(order(binding, "Scout", 4, 0))
    assert obs["scores"].tolist() == [1, 0]
    assert obs["objective_control"].tolist() == [0]
    assert reward == pytest.approx(-GAMMA - 1)


def test_reset_opening_and_last_order_include_resolved_play(small_scenario):
    payload = small_scenario.model_dump(mode="json")
    for unit in payload["units"]:
        if unit["id"] == "Support":
            unit["movement"] = 3
    task = task_from(
        small_scenario, 1,
        objectives=[objective([3, 3]), objective([3, 3]),
                    objective([3, 0]), objective([1, 5])],
        hex_data=[{"coords": [3, 2], "units": ["Scout"]},
                  {"coords": [4, 0], "units": ["Support"]},
                  {"coords": [3, 5], "units": ["Guard"]}],
        reinforcements=[],
        units=[unit for unit in payload["units"] if unit["id"] != "Reserve"],
    )

    def red_order(binding, pending):
        if binding.game.turn_number == 1 and "Scout" in pending:
            return order(binding, "Scout", 3, 3)
        if binding.game.turn_number == 2:
            return order(binding, "Support", 3, 0)
        return choose_action(binding, pending, "hold", None)

    env = MaskedScenarioEnv(task, opponent_policy=red_order,
                            objective_control_gamma=GAMMA)
    obs, info = env.reset(seed=17)
    assert obs["objective_control"].tolist() == [1, 1, 0, 0]
    assert info["decision_count"] == 0
    env.game_env.rng.random = lambda: 0.99
    env.game_env.rng.randint = lambda *args: 1  # Defender eliminated at 2:1.
    obs, reward, terminated, truncated, info = env.step(
        order(env.game_env.binding, "Guard", 3, 4))
    assert not terminated and not truncated
    assert info["combats"][0].eliminated_units == ("Scout",)
    assert obs["objective_control"].tolist() == [0, 0, 1, 0]
    assert reward == pytest.approx(GAMMA / 2)

    env.game_env.opponent_policy = "hold"
    obs, _ = env.reset(seed=17)
    assert obs["objective_control"].tolist() == [0, 0, 0, 0]
    assert env.step(hold_action(env))[1] == pytest.approx(GAMMA - 1)


@pytest.mark.parametrize("outcome,extra,move,base", [
    ("win", [], True, 1),
    ("loss", [], False, -1),
    ("draw", [objective([1, 5])], True, 0),
])
def test_core_outcomes_zero_the_successor_potential(
        small_scenario, outcome, extra, move, base):
    task = task_from(small_scenario, 0, turn_limit=1,
                     objectives=[objective([3, 0]), *extra])
    env = MaskedScenarioEnv(task, cycle_limit=1, opponent_policy="hold",
                            objective_control_gamma=GAMMA)
    obs, _ = env.reset(seed=17)
    assert not obs["objective_control"].any()
    action = (order(env.game_env.binding, "Scout", 3, 0)
              if move else hold_action(env))
    _, reward, terminated, truncated, info = env.step(action)
    assert terminated and not truncated and info["outcome"] == outcome
    assert reward == pytest.approx(base + 1)


def _security_boundary_values(task, cutoff):
    shadow = ScenarioEnvironment(task, cycle_limit=1, opponent_policy="hold")
    shadow.reset(17, learner_policy="hold")
    initial = evaluate_objective_security(shadow.binding, shadow.pending)
    shadow.step(shadow.choose_learner_action())
    final_security = 0.0
    if cutoff:
        pending = pending_at_movement_start(shadow.opponent_binding)
        assert "Support" in pending  # Newly arrived on the current seat.
        final_security = evaluate_objective_security(
            shadow.binding, pending).aggregate
    return initial.aggregate, final_security


def _post_arrival_task(small_scenario, cutoff):
    units = small_scenario.model_dump(mode="json")["units"]
    next(unit for unit in units if unit["id"] == "Guard")["movement"] = 0
    return task_from(
        small_scenario, 1, turn_limit=4 if cutoff else 1, units=units,
        objectives=[objective(coords) for coords in ([4, 1], [1, 5], [2, 3])],
    )


@pytest.mark.parametrize("cutoff", [True, False], ids=["cutoff", "completed"])
def test_real_rollout_bootstraps_from_post_arrival_cutoff(
        small_scenario, monkeypatch, cutoff):
    task = _post_arrival_task(small_scenario, cutoff)
    initial_security, final_security = _security_boundary_values(task, cutoff)
    env = MaskedScenarioEnv(
        task, cycle_limit=1, opponent_policy="hold",
        training_reward=TrainingReward(0.5, GAMMA, 0.5),
    )
    model = MaskablePPO("MultiInputPolicy", env, gamma=GAMMA, seed=17,
                        n_steps=2, batch_size=2, n_epochs=1, device="cpu")

    def value(obs):
        # The output differs between the cutoff and the reset observation.
        return 2.0 + obs["objective_control"].sum(dim=1, keepdim=True)

    monkeypatch.setattr(model.policy, "predict_values", value)
    raw_rewards = []

    def capture(data, _globals):
        adapter = env.last_reward_step
        assert data["rewards"].dtype == np.float32
        assert data["rewards"][0] == np.float32(adapter["reward"])
        raw_rewards.append(adapter["reward"])
        info = data["infos"][0]
        assert data["dones"][0] and info["TimeLimit.truncated"] == cutoff
        assert [row["role"] for row in info["orders"]] == ["learner"]
        assert adapter["security_phi_before"] == initial_security
        assert adapter["security_phi_after"] == final_security
        assert not data["new_obs"]["objective_control"].any()
        final_obs = info["terminal_observation"]
        assert final_obs["objective_control"].tolist() == [int(cutoff), 0, 0]
        assert final_obs["remaining_cycles"].tolist() == [3 if cutoff else 1]
        assert not final_obs["pending"].any()
        assert len(info["reinforcements"]) == (2 if cutoff else 0)
        return True

    recorder = Recorder()
    model.learn(total_timesteps=2,
                callback=[recorder, ConvertCallback(capture)])
    raw_reward = 0.5 * (GAMMA / 3 - 1) if cutoff else 0.5
    raw_reward += 0.5 * (GAMMA * final_security - initial_security)
    assert raw_rewards == pytest.approx([raw_reward] * 2, abs=1e-12, rel=0)
    expected = np.float32(raw_reward) + GAMMA * 3 if cutoff else raw_reward
    assert model.rollout_buffer.rewards[:, 0] == pytest.approx([expected] * 2)
    assert [row["reward"] for row in recorder.reward_steps] == raw_rewards
    assert [row["accepted_order"] for row in recorder.reward_steps] == [1, 2]
    assert len(env.episode_seeds) == 3
    if cutoff:
        assert float(np.float32(raw_rewards[0])) != raw_rewards[0]


@pytest.mark.parametrize("cap", [None, 2], ids=["completed", "cutoff"])
@pytest.mark.parametrize("weight", [0.5, 1.0])
def test_discounted_total_and_reward_only_seeded_parity(
        crossroads_task, cap, weight):
    baseline = MaskedScenarioEnv(crossroads_task, cap)
    disabled = MaskedScenarioEnv(crossroads_task, cap,
                                 objective_control_gamma=None)
    shaped = MaskedScenarioEnv(
        crossroads_task, cap, training_reward=TrainingReward(weight),
    )
    obs, start_info = baseline.reset(seed=17)
    initial_potential = previous = 1 - 2 * obs["objective_control"].sum() / 3
    for env in (disabled, shaped):
        other, info = env.reset(seed=17)
        assert info == start_info
        np.testing.assert_equal(other, obs)

    with pytest.raises(ValueError):
        shaped.step(-1)
    discounted_shaping = 0.0
    orders = 0
    while True:
        action = hold_action(baseline)
        obs, base, terminated, truncated, info = baseline.step(action)
        assert base == {"win": 1, "loss": -1}.get(info["outcome"], 0)
        for env in (disabled, shaped):
            other, reward, *end = env.step(action)
            np.testing.assert_equal(other, obs)
            np.testing.assert_equal(env.action_masks(),
                                    baseline.action_masks())
            assert end == [terminated, truncated, info]
            assert (env.game_env.rng.getstate()
                    == baseline.game_env.rng.getstate())
            if env is disabled:
                assert reward == base
        current = 0.0 if terminated else 1 - 2 * (
            obs["objective_control"].sum()) / 3
        assert reward - base == pytest.approx(
            weight * (GAMMA * current - previous))
        discounted_shaping += GAMMA ** orders * (reward - base)
        previous = current
        orders += 1
        if terminated or truncated:
            break

    assert (terminated, truncated) == (cap is None, cap is not None)
    assert discounted_shaping == pytest.approx(
        weight * (-initial_potential + GAMMA ** orders * current))
