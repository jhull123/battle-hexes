"""PPO input and output mapping for the shared objective-security metric."""

from random import Random

import pytest

from battle_hexes_core.analysis import evaluate_objective_security

from battle_agent_rl.ppo.decision_actions import pending_at_movement_start
from battle_agent_rl.ppo.objective_security import (
    evaluate_objective_security as evaluate_for_ppo,
)
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_task import ScenarioTask


@pytest.mark.parametrize("cycle_limit", [2, None], ids=["cutoff", "completed"])
def test_adapter_matches_core_at_live_and_ending_boundaries(
        crossroads_task, cycle_limit):
    env = ScenarioEnvironment(
        crossroads_task, cycle_limit=cycle_limit, opponent_policy="hold")
    transition = env.reset(0, learner_policy="hold")
    while not env.done:
        assert evaluate_for_ppo(env.binding, env.pending) == (
            evaluate_objective_security(env.game, env.learner, env.pending))
        transition = env.step(env.choose_learner_action())

    if cycle_limit is not None:
        assert transition.truncated
        assert env.game.turn_number == 3
        assert env.game.current_player is not env.learner
        assert all(group.entered for group in env.binding.reinforcement_groups)
        available = pending_at_movement_start(env.opponent_binding)
        assert available
    else:
        assert transition.terminated
        available = frozenset()
    assert evaluate_for_ppo(env.binding, available) == (
        evaluate_objective_security(env.game, env.learner, available))


def test_adapter_keeps_binding_order_when_it_differs(small_scenario):
    task = ScenarioTask(small_scenario, learner_seat=0)
    game = task.create_game(Random(0)).game
    variant = small_scenario.model_copy(
        update={"objectives": list(reversed(small_scenario.objectives))})
    binding = ScenarioTask(variant, learner_seat=0).bind_game(game)
    available = pending_at_movement_start(binding)
    shared = evaluate_objective_security(game, binding.learner, available)
    adapted = evaluate_for_ppo(binding, available)
    assert adapted.objectives == shared.objectives[::-1]
    assert adapted.aggregate == shared.aggregate
