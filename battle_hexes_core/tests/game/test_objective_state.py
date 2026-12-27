from random import Random

import pytest

from battle_hexes_core.game.objective_state import live_objective_state
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.gamecreator.gamecreator import GameCreator
from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer


@pytest.fixture
def crossroads_human_game():
    airborne = Player("Alice", PlayerType.HUMAN)
    wehrmacht = Player("Bob", PlayerType.HUMAN)
    _, _, _, game = GameCreator().build_game_components(
        "d_day_crossroads", (airborne, wehrmacht)
    )
    game.defensive_fire_resolver.rng = Random(17)
    return game


def test_crossroads_human_game_reads_live_occupancy_without_scoring(
    crossroads_human_game,
):
    game = crossroads_human_game
    board = game.get_board()
    rng = game.defensive_fire_resolver.rng
    scorer = ObjectiveScorer()
    scorer.recalculate_scenario_victory(game)
    score_tracker = game.get_score_tracker()
    assert score_tracker.get_scores() == {"Alice": 0, "Bob": 3}

    opening = live_objective_state(game)
    empty, german_held, _ = opening
    assert empty.objective.coords == (2, 3)
    assert empty.occupying_unit_ids == empty.occupying_seats == ()
    assert german_held.objective.coords == (3, 15)
    assert german_held.occupying_unit_ids == ("A / Inf. Zug",)
    assert german_held.occupying_seats == (1,)

    german_unit = board.get_unit_at(*german_held.objective.coords)
    german_unit.set_coords(*empty.objective.coords)
    assert live_objective_state(game)[0].occupying_seats == (1,)
    assert scorer.recalculate_scenario_victory(game) == 0
    assert score_tracker.get_scores() == {"Alice": 0, "Bob": 3}

    paratrooper = board.get_units_for_player(game.get_players()[0])[0]
    paratrooper.set_coords(3, 15)
    before_units = [(unit.get_id(), unit.get_coords())
                    for unit in board.get_units()]
    before_turn = game.turn_number, game.current_player, game.current_phase
    before_status = game.game_status
    before_rng = rng.getstate()
    current = live_objective_state(game)
    assert [state.occupying_seats for state in current] == [(1,), (0,), (1,)]
    assert opening[0].occupying_seats == ()
    assert [(unit.get_id(), unit.get_coords())
            for unit in board.get_units()] == before_units
    assert (game.turn_number, game.current_player,
            game.current_phase) == before_turn
    assert game.game_status is before_status
    assert rng.getstate() == before_rng
    assert score_tracker.get_scores() == {"Alice": 0, "Bob": 3}

    assert scorer.recalculate_scenario_victory(game) == 1
    assert score_tracker.get_scores() == {"Alice": 1, "Bob": 2}
