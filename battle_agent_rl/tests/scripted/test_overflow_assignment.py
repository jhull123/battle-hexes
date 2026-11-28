import pytest

from battle_agent_rl.scripted import ScriptedPlayer
from battle_hexes_core.game.game import Game
from battle_hexes_core.game.gameplayer import GamePlayer

from .board_helpers import add_unit, destinations, setup_board


@pytest.mark.parametrize("reverse", [False, True])
def test_overflow_uses_current_distance_counts_and_stable_order(reverse):
    board, player, enemy = setup_board(
        10, 1, [(0, 0), (4, 0), (8, 0)], limit=2,
    )
    starts = [("a", 6), ("b", 5), ("c", 7), ("d", 7), ("h1", 0), ("h2", 0)]
    for unit_id, row in reversed(starts) if reverse else starts:
        add_unit(board, player, unit_id, (row, 0))
    add_unit(board, enemy, "enemy", (9, 0))
    if reverse:
        objectives = board.get_objectives()
        board.get_objectives = lambda: objectives[::-1]
    game = Game([player, enemy], board)
    player.restore_objective_assignments(
        dict.fromkeys((unit_id for unit_id, _ in starts), (0, 0)),
    )

    game.prepare_movement_phase()

    assert player.objective_assignments() == {
        "a": (4, 0), "b": (8, 0), "c": (8, 0), "d": (4, 0),
        "h1": (0, 0), "h2": (0, 0),
    }


@pytest.mark.parametrize(("limit", "friendly", "opposing", "held_elsewhere"), [
    (None, 2, 0, False),  # Unlimited stacking.
    (2, 2, 0, True),      # No unheld alternative.
    (2, 1, 0, False),     # Held but not full; the path is blocked.
    (2, 0, 2, False),     # Enemy-held source.
    (2, 2, 1, False),     # Even a mixed stack with two friendly units.
])
def test_overflow_does_not_redirect_without_a_source_and_destination(
    limit, friendly, opposing, held_elsewhere,
):
    board, player, enemy = setup_board(11, 1, [(0, 0), (8, 0)], limit=limit)
    assignments = {"mover": (0, 0)}
    add_unit(board, player, "mover", (3, 0))
    for i in range(friendly):
        unit_id = f"holder{i}"
        add_unit(board, player, unit_id, (0, 0))
        assignments[unit_id] = (0, 0)
    for i in range(opposing):
        add_unit(board, enemy, f"opponent{i}", (0, 0))
    add_unit(board, enemy, "roadblock", (1, 0))
    if held_elsewhere:
        add_unit(board, player, "unassigned", (8, 0))
    game = Game([player, enemy], board)
    player.restore_objective_assignments(assignments)

    game.prepare_movement_phase()

    assert player.objective_assignments() == assignments


def test_overflow_targets_enemy_objective_without_illegal_entry():
    board, player, enemy = setup_board(8, 1, [(0, 0), (5, 0)], limit=2)
    add_unit(board, player, "holder1", (0, 0), move=0)
    add_unit(board, player, "holder2", (0, 0), move=0)
    add_unit(board, player, "mover", (2, 0), move=5)
    add_unit(board, enemy, "enemy", (5, 0))
    game = Game([player, enemy], board)
    player.restore_objective_assignments({
        "holder1": (0, 0), "holder2": (0, 0), "mover": (0, 0),
    })

    game.prepare_movement_phase()

    assert player.objective_assignments()["mover"] == (5, 0)
    assert destinations(player.movement()) == [("mover", (4, 0))]


def test_runner_redirects_before_planning_and_keeps_targets_when_slot_opens():
    board, player, enemy = setup_board(10, 1, [(0, 0), (4, 0)], limit=2)
    enemy = ScriptedPlayer(enemy.name, enemy.factions, board)
    add_unit(board, player, "holder", (0, 0), move=0)
    visitor = add_unit(board, player, "visitor", (0, 0), move=0)
    mobile = add_unit(board, player, "mobile", (1, 0))
    add_unit(board, player, "immobile", (3, 0), move=0)
    add_unit(board, enemy, "enemy", (9, 0), move=0)
    game = Game([player, enemy], board)
    opening = {
        "holder": (0, 0), "visitor": (4, 0),
        "mobile": (0, 0), "immobile": (0, 0),
    }
    player.restore_objective_assignments(opening)

    assert player.movement() == []  # Preview does not consume the pass.
    holds = {"holder": (0, 0), "visitor": (0, 0)}
    assert player.objective_assignments() == {**holds, "mobile": (0, 0)}
    GamePlayer(game).play(max_turns=1)

    assert mobile.get_coords() == (2, 0)
    assert board.get_unit_by_id("immobile").get_coords() == (3, 0)
    expected = {**holds, "mobile": (4, 0)}
    assert player.objective_assignments() == expected
    board.remove_units([visitor])
    game.next_player()
    game.prepare_movement_phase()
    del expected["visitor"]
    assert player.objective_assignments() == expected
