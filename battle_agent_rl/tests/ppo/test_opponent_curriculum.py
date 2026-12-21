"""Curriculum settings and the order/reset boundary in the live trainer."""

from random import Random

import numpy as np
import pytest
from stable_baselines3.common.vec_env import DummyVecEnv

from battle_agent_rl.ppo import scenario_train
from battle_agent_rl.ppo.decision_controller import choose_action
from battle_agent_rl.ppo.episode_schedule import (
    DEFAULT_CURRICULUM, OpponentCurriculum,
)
from battle_agent_rl.ppo.scenario_gym import MaskedScenarioEnv
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_agent_rl.scripted import ScriptedPlayer


def curriculum(**settings):
    return OpponentCurriculum(
        scripted_opening=DEFAULT_CURRICULUM.scripted_opening, **settings,
    )


@pytest.mark.parametrize("settings,expected", [
    ({}, [0.0, 0.0, 0.0, 0.0]),
    ({"epsilon_start": 1}, [1.0, 0.0, 0.0, 0.0]),
    ({"epsilon_decay_steps": 4}, [0.0, 0.0, 0.0, 0.0]),
    ({"epsilon_start": 1, "epsilon_decay_steps": 2}, [1.0, 0.5, 0.0, 0.0]),
    ({"epsilon_start": 1, "epsilon_end": 0.5, "epsilon_decay_steps": 2},
     [1.0, 0.75, 0.5, 0.5]),
    ({"epsilon_start": 0.25, "epsilon_end": 0.25}, [0.25, 0.25, 0.25, 0.25]),
])
def test_curriculum_at_initial_interpolated_boundary_and_later_orders(
        settings, expected):
    assert [curriculum(**settings).epsilon_at(p) for p in range(4)] == expected


@pytest.mark.parametrize("settings", [
    {"epsilon_start": True}, {"epsilon_start": "0.5"},
    {"epsilon_start": float("nan")}, {"epsilon_start": float("inf")},
    {"epsilon_start": 1.01}, {"epsilon_end": -0.01}, {"epsilon_end": 0.25},
    {"epsilon_end": False}, {"epsilon_end": float("-inf")},
    {"epsilon_decay_steps": True}, {"epsilon_decay_steps": 2.0},
    {"epsilon_decay_steps": 2.5}, {"epsilon_decay_steps": 0},
    {"epsilon_decay_steps": -1}, {"epsilon_decay_steps": "2"},
])
def test_invalid_settings_fail_before_learning_or_writing(
        settings, crossroads_task, tmp_path, monkeypatch):
    monkeypatch.setattr(scenario_train, "fit", lambda *a, **kw:
                        pytest.fail("invalid settings reached learning"))
    run = tmp_path / "run"
    with pytest.raises(ValueError):
        scenario_train.train(17, 2, 2, 2, run, task=crossroads_task,
                             **settings)
    assert not run.exists()


def hold_action(env):
    game = env.game_env
    action = choose_action(game.binding, game.pending, "hold", None)
    assert env.action_masks()[action]
    return action


@pytest.mark.parametrize("learner_seat", [0, 1])
@pytest.mark.parametrize("epsilon", [0.0, 1.0])
def test_first_opponent_order_uses_episode_epsilon(
        crossroads_task, monkeypatch, learner_seat, epsilon):
    observed = []
    original = ScriptedPlayer.live_destination

    def observe(player, unit):
        observed.append(player.epsilon)
        return original(player, unit)

    monkeypatch.setattr(ScriptedPlayer, "live_destination", observe)
    task = ScenarioTask(crossroads_task.scenario, learner_seat)
    env = MaskedScenarioEnv(task, training_seed=17,
                            curriculum=curriculum(epsilon_start=epsilon))
    env.reset()
    assert bool(observed) == (learner_seat == 1)
    while not observed:
        env.step(hold_action(env))
    assert set(observed) == {epsilon}


@pytest.mark.parametrize("cap", [None, 1], ids=["terminal", "truncation"])
def test_vec_auto_reset_counts_ending_order(crossroads_task, cap):
    env = MaskedScenarioEnv(crossroads_task, cap, training_seed=17,
                            curriculum=curriculum(epsilon_start=1))
    vector = DummyVecEnv([lambda: env])
    vector.reset()
    first_opponent = env.game_env.binding.opponent
    with pytest.raises(ValueError):
        env.step(-1)
    orders = 0
    while True:
        assert first_opponent.epsilon == 1
        _, _, done, infos = vector.step(np.array([hold_action(env)]))
        orders += 1
        if done[0]:
            break
    assert infos[0]["TimeLimit.truncated"] == (cap is not None)
    assert env.game_env.binding.opponent is not first_opponent
    assert env.game_env.binding.opponent.epsilon == 0.0
    first, eager = env.episode_resets
    assert [first["seed"], eager["seed"]] == [17, 18]
    assert [first["accepted_orders_at_reset"],
            eager["accepted_orders_at_reset"]] == [0, orders]
    _, info = env.reset(seed=99)
    assert info["episode_seed"] == 99
    assert env.episode_resets[-1]["accepted_orders_at_reset"] == orders
    assert env.reset()[1]["episode_seed"] == 100


def test_live_resets_use_initial_intermediate_and_clamped_epsilon(
        small_scenario):
    task = ScenarioTask(small_scenario, 0)
    env = MaskedScenarioEnv(
        task, cycle_limit=1,
        curriculum=curriculum(epsilon_start=1, epsilon_decay_steps=2),
    )
    vector = DummyVecEnv([lambda: env])
    vector.reset()
    for epsilon in (1.0, 0.5, 0.0, 0.0):
        assert env.game_env.binding.opponent.epsilon == epsilon
        _, _, done, _ = vector.step(np.array([hold_action(env)]))
        assert done[0]
    assert [row["accepted_orders_at_reset"] for row in env.episode_resets] \
        == [0, 1, 2, 3, 4]


def test_seeded_movement_isolated_from_core_and_opening(crossroads_task):
    task = ScenarioTask(crossroads_task.scenario, 0)
    env = MaskedScenarioEnv(task, curriculum=curriculum(epsilon_start=1))
    _, first = env.reset(seed=17)
    game = env.game_env
    opponent = game.binding.opponent
    unit = next(u for u in game.opponent_binding.learner_slots
                if u.get_coords() is not None and u.move > 0)
    seed = "battle-hexes:ppo-curriculum:v2:movement:17:1"
    assert env.episode_resets[0]["movement_seed"] == seed
    assert opponent.movement_rng_state() == Random(seed).getstate()
    core_state = game.rng.getstate()
    opponent.live_destination(unit)
    assert opponent.movement_rng_state() != Random(seed).getstate()
    assert game.rng.getstate() == core_state

    ordinary = MaskedScenarioEnv(task, curriculum=curriculum())
    _, at_zero = ordinary.reset(seed=17)
    assert at_zero["scripted_openings"] == first["scripted_openings"]
    assert ordinary.game_env.binding.opponent.movement_rng_state() is None
    assert ordinary.game_env.rng.getstate() == core_state
    _, next_opening = ordinary.reset()
    assert next_opening["scripted_openings"][0]["assignments"] != (
        at_zero["scripted_openings"][0]["assignments"])
