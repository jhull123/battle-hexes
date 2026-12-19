"""Board and unit builders shared by scripted-player tests."""

from battle_agent_rl.scripted import ScriptedPlayer
from battle_hexes_core.game.board import Board
from battle_hexes_core.game.objective import Objective
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.unit.faction import Faction
from battle_hexes_core.unit.unit import Unit


def setup_board(rows, columns, objectives=(), limit=None, **scripted_options):
    board = Board(rows, columns)
    board.set_stacking_limit(limit)
    for coords in objectives:
        board.get_hex(*coords).objectives.append(Objective(coords, 1, "hold"))
    red = Faction("red", "Red", "#C81010")
    blue = Faction("blue", "Blue", "#1010C8")
    scripted = ScriptedPlayer(
        "Scripted", factions=[red], board=board, **scripted_options,
    )
    opponent = Player("Opponent", PlayerType.HUMAN, [blue])
    return board, scripted, opponent


def add_unit(board, player, unit_id, coords, move=1):
    unit = Unit(unit_id, unit_id, player.factions[0], player, "Infantry",
                2, 2, move)
    board.add_unit(unit, *coords)
    return unit


def hex_coords(hex_):
    return hex_.row, hex_.column


def destinations(plans):
    return [(plan.unit.get_id(), hex_coords(plan.path[-1])) for plan in plans]
