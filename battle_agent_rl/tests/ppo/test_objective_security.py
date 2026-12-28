"""The objective-security public contract on bound, real core boards."""

from dataclasses import replace
from random import Random

import pytest

from battle_hexes_core.game.terrain import Terrain

from battle_agent_rl.ppo.decision_actions import pending_at_movement_start
from battle_agent_rl.ppo.objective_security import evaluate_objective_security
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_task import ScenarioTask


@pytest.fixture
def security_task(small_scenario):
    def make(*, learner=0, scoring="Red", horizon=1, objectives=((2, 2),),
             scout=(2, 1), guard=(0, 6), waves=(), placed=None):
        payload = small_scenario.model_dump(mode="json")
        payload["turn_limit"] = horizon
        payload["victory"]["scoring_side"] = scoring
        payload["objectives"] = [
            {"coords": coords, "points": 1, "type": "occupy"}
            for coords in objectives
        ]
        placements = {"Scout": scout, "Guard": guard, **(placed or {})}
        payload["hex_data"] = [
            {"coords": coords, "units": [unit]}
            for unit, coords in placements.items()
        ]
        entries = {unit: (turn, coords) for unit, turn, coords in waves}
        payload["reinforcements"] = []
        for unit in ("Support", "Reserve"):
            if unit not in placements:
                turn, coords = entries.get(unit, (horizon + 1, (4, 6)))
                payload["reinforcements"].append({
                    "id": unit, "units": [unit], "arrival_turn": turn,
                    "entry_location": {"mode": "fixed", "coords": coords},
                })
        return ScenarioTask(small_scenario.model_validate(payload), learner)

    return make


def _unit(binding, name):
    return next(unit for unit in binding.slots if unit.id == name)


def _score(binding, *pending):
    return evaluate_objective_security(binding, pending).objectives[0]


def test_adjacent_denial_support_does_not_require_a_hostile_garrison(
        security_task):
    binding = security_task(learner=1, guard=(2, 3)).create_game(Random(0))
    objective = _score(binding, "Scout")
    assert objective.credited
    assert objective.security == pytest.approx(8 / 11)
    _unit(binding, "Guard").set_coords(0, 6)
    threatened = _score(binding, "Scout")
    assert threatened.credited
    assert threatened.security == pytest.approx(4 / 7)
    _unit(binding, "Scout").set_coords(4, 6)
    assert _score(binding, "Scout").security == 1.0


def test_garrison_defense_uses_combat_terrain(security_task):
    binding = security_task(
        learner=1, horizon=2, guard=(2, 2)).create_game(Random(0))
    assert _score(binding, "Scout").security == pytest.approx(2 / 3)
    binding.game.board.get_hex(2, 2).set_terrain(
        Terrain("Hills", "gray", combat_odds_shift=-1))
    assert _score(binding, "Scout").security == pytest.approx(3 / 4)


def test_recovery_depends_on_scoring_role_and_follow_up_window(security_task):
    scoring = security_task(guard=(2, 2)).create_game(Random(0))
    assert not _score(scoring, "Scout").credited
    assert _score(scoring, "Scout").security == 0.0
    denial = security_task(
        learner=1, scout=(2, 2), guard=(2, 1)).create_game(Random(0))
    assert not _score(denial, "Scout").credited
    assert _score(denial, "Scout").security == 0.5


def test_follow_up_clears_only_the_target_stack(security_task):
    binding = security_task(
        horizon=2, guard=(2, 2), placed={"Reserve": (4, 5)},
    ).create_game(Random(0))
    assert _score(binding).security == pytest.approx(1 / 3)
    _unit(binding, "Reserve").set_coords(3, 1)
    assert _score(binding).security == 0.0


def test_existing_units_can_hold_in_an_over_capacity_stack(security_task):
    binding = security_task(horizon=2, guard=(2, 2),
                            placed={"Support": (2, 1)}).create_game(Random(0))
    # Core does not evict existing units from a hex that is closed to entry.
    assert not binding.game.board.can_unit_enter_hex(
        _unit(binding, "Scout"), 2, 1)
    assert _score(binding).security == pytest.approx(1 / 3)


def test_reach_respects_budget_pending_and_seat_order(security_task):
    binding = security_task().create_game(Random(0))
    scout = _unit(binding, "Scout")
    tile = binding.game.board.get_hex(2, 2)
    tile.set_terrain(Terrain("Mud", "gray", move_cost=2))
    assert _score(binding, "Scout").security == pytest.approx(3 / 8)
    scout.current_turn_movement_points_remaining = 1
    assert _score(binding, "Scout").security == 0.0
    scout.current_turn_movement_points_remaining = scout.get_move()
    assert _score(binding).security == 0.0
    binding.game.current_player = binding.opponent
    assert _score(binding, "Scout").security == 0.0


def test_phases_cannot_combine_budget_for_an_expensive_step(security_task):
    binding = security_task(horizon=4).create_game(Random(0))
    binding.game.board.get_hex(2, 2).set_terrain(
        Terrain("Mud", "gray", move_cost=4))
    assert _score(binding, "Scout").security == 0.0


def test_cutoff_uses_current_occupancy_and_true_horizon(security_task):
    task = security_task(learner=1, horizon=2)
    env = ScenarioEnvironment(task, cycle_limit=1, opponent_policy="hold")
    env.reset(0, learner_policy="hold")
    ending = env.step(env.choose_learner_action())
    assert ending.truncated and env.game.turn_number == 2
    pending = pending_at_movement_start(env.opponent_binding)
    assert _score(env.binding, *pending).security == pytest.approx(4 / 7)
    assert _score(env.binding).security == 1.0


def test_reserve_fills_entry_before_an_on_board_unit_arrives(security_task):
    binding = security_task(
        horizon=2, waves=(("Support", 2, (2, 2)),),
    ).create_game(Random(0))
    _unit(binding, "Guard").move = 0
    without_spent_order = _score(binding, "Scout")
    assert without_spent_order.security == pytest.approx(3 / 7)
    # Scout holds this phase; the immobile reserve gets there first in round 2.
    with_reserve = _score(binding)
    assert not with_reserve.credited
    assert with_reserve.security == pytest.approx(1 / 5)
    group = next(g for g in binding.reinforcement_groups if g.id == "Support")
    group.arrival_turn = 3
    assert _score(binding).security == pytest.approx(3 / 10)


@pytest.mark.parametrize("entry", [(2, 2), (3, 1)])
def test_enemy_reserve_blocks_entry_or_pins_the_attacker(security_task, entry):
    binding = security_task(
        horizon=2, waves=(("Reserve", 2, entry),),
    ).create_game(Random(0))
    assert _score(binding, "Scout").security > 0
    assert _score(binding).security == 0.0


@pytest.mark.parametrize("guard", [(2, 2), (0, 6)])
def test_hostile_entry_blocks_projected_group(security_task, guard):
    task = security_task(
        horizon=2, scout=(4, 6), guard=guard,
        waves=(("Support", 2, (2, 2)), ("Reserve", 2, (2, 2))),
    )
    binding = task.create_game(Random(0))
    _unit(binding, "Scout").move = 0
    # An enemy already there blocks Support; otherwise Reserve gets the hex
    # first in core deployment order and blocks Support from the same entry.
    env_groups = binding.game.reinforcements_deployer.groups
    env_groups.reverse()
    assert _score(binding).security == 0.0
    assert all(not group.entered for group in env_groups)


def test_an_over_capacity_group_is_not_projected_partially(security_task):
    task = security_task(horizon=2, waves=(("Support", 2, (2, 2)),))
    payload = task.scenario.model_dump(mode="json")
    support = next(u for u in payload["units"] if u["id"] == "Support")
    payload["units"].append(dict(support, id="Extra", name="Extra"))
    payload["reinforcements"][0]["units"].append("Extra")
    scenario = task.scenario.model_validate(payload)
    binding = ScenarioTask(scenario, 0).create_game(Random(0))
    _unit(binding, "Scout").move = 0
    assert _score(binding).security == 0.0


def test_entered_group_only_contributes_surviving_units(security_task):
    binding = security_task(
        horizon=2, scout=(4, 6), waves=(("Support", 2, (2, 2)),),
    ).create_game(Random(0))
    _unit(binding, "Scout").move = 0
    binding.game.turn_number = 2
    arrivals = binding.game.reinforcements_deployer.deploy_due(2)
    assert [group.id for group in arrivals] == ["Support"]
    assert _score(binding).credited
    binding.game.board.remove_units(arrivals[0].units)
    assert _score(binding).security == 0.0


def test_mean_reuses_a_unit_and_preserves_duplicate_entries(security_task):
    objectives = ((2, 1), (2, 2), (2, 2), (4, 6), (3, 1))
    expanded = security_task(objectives=objectives).create_game(Random(0))
    base = security_task(objectives=objectives[:2]).create_game(Random(0))
    result = evaluate_objective_security(expanded, {"Scout"})
    assert tuple(row.coords for row in result.objectives) == objectives
    scores = [row.security for row in result.objectives]
    assert scores == pytest.approx([1, 3 / 7, 3 / 7, 0, 3 / 7])
    assert evaluate_objective_security(
        base, {"Scout"}).objectives == result.objectives[:2]
    assert result.aggregate == pytest.approx(16 / 35)


def test_scenario_scoring_side_changes_credit_and_local_support(security_task):
    red = security_task(scoring="Red").create_game(Random(0))
    blue = security_task(scoring="Blue").create_game(Random(0))
    assert not _score(red).credited
    assert _score(red).security == 0.0
    assert _score(blue).credited
    assert _score(blue).security == 1.0
    assert _score(red, "Scout").security == pytest.approx(3 / 7)


def test_empty_objectives_and_invalid_live_binding(security_task):
    empty = security_task(objectives=()).create_game(Random(0))
    result = evaluate_objective_security(empty, ())
    assert (result.aggregate, result.objectives) == (0.0, ())
    binding = security_task().create_game(Random(0))
    with pytest.raises(ValueError, match="scoring side"):
        evaluate_objective_security(replace(binding, scoring_player=None), ())
    binding.game.end_movement()
    with pytest.raises(ValueError, match="movement phase"):
        evaluate_objective_security(binding, ())


def test_completed_scores_are_final_credit_without_projection(security_task):
    task = security_task(learner=1, objectives=((2, 1), (2, 2), (2, 2)))
    env = ScenarioEnvironment(task, opponent_policy="hold")
    env.reset(0, learner_policy="hold")
    assert env.step(env.choose_learner_action()).terminated
    result = evaluate_objective_security(env.binding, ())
    assert [row.security for row in result.objectives] == [0.0, 1.0, 1.0]
    assert result.aggregate == pytest.approx(2 / 3)


def test_crossroads_empty_objective_can_be_safe_or_threatened(crossroads):
    binding = crossroads
    game = binding.game
    game.turn_number = game.turn_limit
    airborne = sorted(game.board.get_units_for_player(binding.opponent),
                      key=lambda unit: unit.id)
    for column, unit in enumerate(airborne):
        unit.set_coords(17, column)
    pending = {unit.id for unit in airborne}
    safe = evaluate_objective_security(binding, pending)
    airborne[0].set_coords(2, 2)
    threatened = evaluate_objective_security(binding, pending)
    assert tuple(row.credited for row in safe.objectives) == (True,) * 3
    assert tuple(row.credited for row in threatened.objectives) == (True,) * 3
    assert not game.board.get_units_at(2, 3)
    assert safe.objectives[0].security == 1.0
    assert threatened.objectives[0].security == pytest.approx(7 / 12)
    airborne[0].set_coords(2, 3)
    recoverable = evaluate_objective_security(binding, pending)
    assert not recoverable.objectives[0].credited
    assert recoverable.objectives[0].security == pytest.approx(4 / 19)


def test_crossroads_evaluation_is_repeatable_and_read_only(crossroads_task):
    env = ScenarioEnvironment(crossroads_task, opponent_policy="scripted-live")
    env.reset(17, learner_policy="scripted-live")

    def snapshot():
        game = env.game
        deployer = game.reinforcements_deployer
        return (
            game.turn_number, game.current_player, game.current_phase,
            tuple(game.board.get_units()),
            [vars(unit).copy() for unit in env.binding.slots],
            tuple(game.score_tracker.get_score(p) for p in game.players),
            game.get_game_status(), set(env.pending), env.rng.getstate(),
            [(g.id, g.entered) for g in deployer.groups],
            tuple(game.defensive_fire_log), tuple(game.combat_log),
            tuple(deployer.game_log),
        )

    before = snapshot()
    first = evaluate_objective_security(env.binding, env.pending)
    assert evaluate_objective_security(env.binding, env.pending) == first
    assert snapshot() == before
    assert 0 <= first.aggregate <= 1
    assert all(0 <= row.security <= 1 for row in first.objectives)
