"""The objective-security public contract on core games."""

from random import Random

import pytest

from battle_hexes_core.analysis import evaluate_objective_security
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.game.terrain import Terrain
from battle_hexes_core.gamecreator.gamecreator import GameCreator
from battle_hexes_core.scenario.scenario_loader import ScenarioData
from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer


def _create_game(scenario, seed=0):
    players = [Player(f"Player {seat}", PlayerType.HUMAN) for seat in (1, 2)]
    _, _, _, game = GameCreator().build_game_components(scenario, players)
    game.defensive_fire_resolver.rng = Random(seed)
    return game


@pytest.fixture
def security_game():
    def make(*, scoring="Red", horizon=1, objectives=((2, 2),),
             scout=(2, 1), guard=(0, 6), waves=(), placed=None, extra=False):
        placements = {"Scout": scout, "Guard": guard, **(placed or {})}
        seats = (("Red", "Player 1"), ("Blue", "Player 2"))
        units = [
            {"id": unit, "name": unit, "faction": faction, "type": "Infantry",
             "attack": 2, "defense": 1, "movement": move}
            for unit, faction, move in (("Scout", "Red", 3),
                                        ("Support", "Red", 0),
                                        ("Guard", "Blue", 2),
                                        ("Reserve", "Blue", 1))
        ]
        if extra:
            units.append(dict(units[1], id="Extra", name="Extra"))
        entries = {unit: (turn, coords) for unit, turn, coords in waves}
        reinforcements = []
        for unit in ("Support", "Reserve"):
            if unit not in placements:
                turn, coords = entries.get(unit, (horizon + 1, (4, 6)))
                members = [unit]
                if extra and unit == "Support":
                    members.append("Extra")
                reinforcements.append({
                    "id": unit, "units": members, "arrival_turn": turn,
                    "entry_location": {"mode": "fixed", "coords": coords},
                })
        scenario = ScenarioData.model_validate({
            "id": "security-test", "version": "1", "name": "Security test",
            "description": "Objective security fixture",
            "board_size": [5, 7], "turn_limit": horizon, "stacking_limit": 1,
            "victory": {
                "method": "objective_control", "scoring_side": scoring,
            },
            "factions": [
                {"id": color, "name": color, "color": color, "player": player}
                for color, player in seats
            ],
            "units": units,
            "hex_data": [{"coords": coords, "units": [unit]}
                         for unit, coords in placements.items()],
            "objectives": [{"coords": coords, "points": 1, "type": "occupy"}
                           for coords in objectives],
            "reinforcements": reinforcements,
        })
        return _create_game(scenario.to_core())

    return make


def _unit(game, name):
    return game.board.get_unit_by_id(name)


def _score(game, *available, seat=0):
    return evaluate_objective_security(
        game, game.players[seat], available).objectives[0]


def _complete_round_with_holds(game):
    for _ in game.players:
        game.end_movement()
        ObjectiveScorer().recalculate_scenario_victory(game)
        game.end_turn()


def test_adjacent_denial_support_does_not_require_a_hostile_garrison(
        security_game):
    game = security_game(guard=(2, 3))
    objective = _score(game, "Scout", seat=1)
    assert objective.credited
    assert objective.security == pytest.approx(8 / 11)
    _unit(game, "Guard").set_coords(0, 6)
    threatened = _score(game, "Scout", seat=1)
    assert threatened.credited
    assert threatened.security == pytest.approx(4 / 7)
    _unit(game, "Scout").set_coords(4, 6)
    assert _score(game, "Scout", seat=1).security == 1.0


def test_garrison_defense_uses_combat_terrain(security_game):
    game = security_game(horizon=2, guard=(2, 2))
    assert _score(game, "Scout", seat=1).security == pytest.approx(2 / 3)
    game.board.get_hex(2, 2).set_terrain(
        Terrain("Hills", "gray", combat_odds_shift=-1))
    assert _score(game, "Scout", seat=1).security == pytest.approx(3 / 4)


def test_recovery_depends_on_scoring_role_and_follow_up_window(security_game):
    scoring = security_game(guard=(2, 2))
    assert not _score(scoring, "Scout").credited
    assert _score(scoring, "Scout").security == 0.0
    denial = security_game(scout=(2, 2), guard=(2, 1))
    assert not _score(denial, "Scout", seat=1).credited
    assert _score(denial, "Scout", seat=1).security == 0.5


def test_follow_up_clears_only_the_target_stack(security_game):
    game = security_game(horizon=2, guard=(2, 2), placed={"Reserve": (4, 5)})
    assert _score(game).security == pytest.approx(1 / 3)
    _unit(game, "Reserve").set_coords(3, 1)
    assert _score(game).security == 0.0


def test_existing_units_can_hold_in_an_over_capacity_stack(security_game):
    game = security_game(horizon=2, guard=(2, 2), placed={"Support": (2, 1)})
    # Core does not evict existing units from a hex that is closed to entry.
    assert not game.board.can_unit_enter_hex(_unit(game, "Scout"), 2, 1)
    assert _score(game).security == pytest.approx(1 / 3)


def test_reach_respects_budget_availability_and_seat_order(security_game):
    game = security_game()
    scout = _unit(game, "Scout")
    tile = game.board.get_hex(2, 2)
    tile.set_terrain(Terrain("Mud", "gray", move_cost=2))
    assert _score(game, "Scout").security == pytest.approx(3 / 8)
    scout.current_turn_movement_points_remaining = 1
    assert _score(game, "Scout").security == 0.0
    scout.current_turn_movement_points_remaining = scout.get_move()
    assert _score(game).security == 0.0
    game.current_player = game.players[1]
    assert _score(game, "Guard").security == 0.0


def test_phases_cannot_combine_budget_for_an_expensive_step(security_game):
    game = security_game(horizon=4)
    game.board.get_hex(2, 2).set_terrain(
        Terrain("Mud", "gray", move_cost=4))
    assert _score(game, "Scout").security == 0.0


def test_round_wrap_accepts_availability_for_the_fresh_seat(security_game):
    game = security_game(horizon=2)
    _complete_round_with_holds(game)
    assert game.turn_number == 2 and game.current_player is game.players[0]
    assert _score(game, "Scout", seat=1).security == pytest.approx(4 / 7)
    assert _score(game, seat=1).security == 1.0


def test_reserve_fills_entry_before_an_on_board_unit_arrives(security_game):
    game = security_game(horizon=2, waves=(("Support", 2, (2, 2)),))
    _unit(game, "Guard").move = 0
    without_spent_order = _score(game, "Scout")
    assert without_spent_order.security == pytest.approx(3 / 7)
    # Scout holds this phase; the immobile reserve gets there first in round 2.
    with_reserve = _score(game)
    assert not with_reserve.credited
    assert with_reserve.security == pytest.approx(1 / 5)
    group = next(g for g in game.reinforcements_deployer.groups
                 if g.id == "Support")
    group.arrival_turn = 3
    assert _score(game).security == pytest.approx(3 / 10)


@pytest.mark.parametrize("entry", [(2, 2), (3, 1)])
def test_enemy_reserve_blocks_entry_or_pins_the_attacker(security_game, entry):
    game = security_game(horizon=2, waves=(("Reserve", 2, entry),))
    assert _score(game, "Scout").security > 0
    assert _score(game).security == 0.0


@pytest.mark.parametrize("guard", [(2, 2), (0, 6)])
def test_hostile_entry_blocks_projected_group(security_game, guard):
    game = security_game(
        horizon=2, scout=(4, 6), guard=guard,
        waves=(("Support", 2, (2, 2)), ("Reserve", 2, (2, 2))),
    )
    _unit(game, "Scout").move = 0
    # An enemy already there blocks Support; otherwise Reserve gets the hex
    # first in core deployment order and blocks Support from the same entry.
    groups = game.reinforcements_deployer.groups
    groups.reverse()
    assert _score(game).security == 0.0
    assert all(not group.entered for group in groups)


def test_an_over_capacity_group_is_not_projected_partially(security_game):
    game = security_game(
        horizon=2, waves=(("Support", 2, (2, 2)),), extra=True)
    _unit(game, "Scout").move = 0
    assert _score(game).security == 0.0


def test_entered_group_only_contributes_surviving_units(security_game):
    game = security_game(
        horizon=2, scout=(4, 6), waves=(("Support", 2, (2, 2)),),
    )
    _unit(game, "Scout").move = 0
    game.turn_number = 2
    arrivals = game.reinforcements_deployer.deploy_due(2)
    assert [group.id for group in arrivals] == ["Support"]
    assert _score(game).credited
    game.board.remove_units(arrivals[0].units)
    assert _score(game).security == 0.0


def test_mean_reuses_a_unit_and_preserves_duplicate_entries(security_game):
    objectives = ((2, 1), (2, 2), (4, 6), (2, 2), (3, 1))
    expanded = security_game(objectives=objectives)
    base = security_game(objectives=objectives[:2])
    result = evaluate_objective_security(
        expanded, expanded.players[0], {"Scout"})
    assert tuple(row.coords for row in result.objectives) == objectives
    scores = [row.security for row in result.objectives]
    assert scores == pytest.approx([1, 3 / 7, 0, 3 / 7, 3 / 7])
    assert evaluate_objective_security(
        base, base.players[0], {"Scout"}).objectives == result.objectives[:2]
    assert result.aggregate == pytest.approx(16 / 35)


def test_scenario_scoring_side_changes_credit_and_local_support(security_game):
    red = security_game(scoring="Red")
    blue = security_game(scoring="Blue")
    assert not _score(red).credited
    assert _score(red).security == 0.0
    assert _score(blue).credited
    assert _score(blue).security == 1.0
    assert _score(red, "Scout").security == pytest.approx(3 / 7)


def test_empty_objectives_and_invalid_live_game(security_game):
    empty = security_game(objectives=())
    result = evaluate_objective_security(empty, empty.players[0], ())
    assert (result.aggregate, result.objectives) == (0.0, ())
    game = security_game()
    perspective = game.players[0]
    with pytest.raises(ValueError, match="player in a two-seat game"):
        evaluate_objective_security(game, empty.players[0], ())
    game.turn_limit = None
    with pytest.raises(ValueError, match="turn limit"):
        evaluate_objective_security(game, perspective, ())
    game.victory = None
    with pytest.raises(ValueError, match="scoring side"):
        evaluate_objective_security(game, perspective, ())
    game.end_movement()
    with pytest.raises(ValueError, match="movement phase"):
        evaluate_objective_security(game, perspective, ())


def test_completed_scores_are_final_credit_without_projection(security_game):
    game = security_game(objectives=((2, 1), (2, 2), (2, 2)))
    _complete_round_with_holds(game)
    assert game.get_game_status().state == "completed"
    result = evaluate_objective_security(game, game.players[1], ())
    assert [row.security for row in result.objectives] == [0.0, 1.0, 1.0]
    assert result.aggregate == pytest.approx(2 / 3)


def test_crossroads_empty_objective_can_be_safe_or_threatened():
    game = _create_game("d_day_crossroads", seed=17)
    game.turn_number = game.turn_limit
    airborne = sorted(game.board.get_units_for_player(game.players[0]),
                      key=lambda unit: unit.id)
    for column, unit in enumerate(airborne):
        unit.set_coords(17, column)
    available = {unit.id for unit in airborne}
    perspective = game.players[1]
    safe = evaluate_objective_security(game, perspective, available)
    airborne[0].set_coords(2, 2)
    threatened = evaluate_objective_security(game, perspective, available)
    assert tuple(row.credited for row in safe.objectives) == (True,) * 3
    assert tuple(row.credited for row in threatened.objectives) == (True,) * 3
    assert not game.board.get_units_at(2, 3)
    assert safe.objectives[0].security == 1.0
    assert threatened.objectives[0].security == pytest.approx(7 / 12)
    airborne[0].set_coords(2, 3)
    recoverable = evaluate_objective_security(game, perspective, available)
    assert not recoverable.objectives[0].credited
    assert recoverable.objectives[0].security == pytest.approx(4 / 19)


def test_crossroads_evaluation_is_repeatable_and_read_only():
    game = _create_game("d_day_crossroads", seed=17)
    rng = game.defensive_fire_resolver.rng
    available = {unit.id for unit in game.board.get_units_for_player(
        game.current_player)}

    def snapshot():
        deployer = game.reinforcements_deployer
        units = game.board.get_known_units() + [
            unit for group in deployer.groups for unit in group.units
            if not group.entered
        ]
        return (
            game.turn_number, game.current_player, game.current_phase,
            tuple(game.board.get_units()),
            [vars(unit).copy() for unit in units],
            tuple(game.score_tracker.get_score(p) for p in game.players),
            game.get_game_status(), set(available), rng.getstate(),
            [(g.id, g.entered) for g in deployer.groups],
            tuple(game.defensive_fire_log), tuple(game.combat_log),
            tuple(deployer.game_log),
        )

    before = snapshot()
    first = evaluate_objective_security(game, game.players[1], available)
    again = evaluate_objective_security(game, game.players[1], available)
    assert again == first
    assert snapshot() == before
    assert 0 <= first.aggregate <= 1
    assert all(0 <= row.security <= 1 for row in first.objectives)
