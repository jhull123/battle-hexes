"""Independent tactical objective scores; no game transitions or rewards."""

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from statistics import fmean

from battle_hexes_core.game.game import Game
from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.objective_state import live_objective_state
from battle_hexes_core.game.player import Player
from battle_hexes_core.scoring.objective_control import (
    objective_control_scoring_seats,
)
from battle_hexes_core.unit.unit import Unit

from .security_projection import SecurityProjection


@dataclass(frozen=True)
class ObjectiveSecurity:
    coords: tuple[int, int]
    credited: bool
    security: float


@dataclass(frozen=True)
class ObjectiveSecurityResult:
    aggregate: float
    objectives: tuple[ObjectiveSecurity, ...]


@dataclass(frozen=True)
class _SupportTarget:
    tile: Hex
    endpoints: tuple[Hex, ...]
    strength: int
    # Nonempty only when the scoring side needs follow-up entry.
    hostile_garrison: tuple[Unit, ...] = ()


def evaluate_objective_security(
        game: Game, perspective: Player, available_unit_ids: Collection[str],
) -> ObjectiveSecurityResult:
    """Read tactical security for a player in a live or completed game.

    Supply the IDs still allowed to move for the current seat, even if the
    perspective is the other player. Listed units use their remaining
    movement points. Completed games use only final objective credit.
    """
    completed = (game.game_status is not None
                 and game.game_status.state == "completed")
    if not completed and game.current_phase != "movement":
        raise ValueError("Objective security requires a live movement phase")
    if (len(game.players) != 2
            or not any(p is perspective for p in game.players)):
        raise ValueError(
            "Objective security requires a player in a two-seat game")
    objectives = live_objective_state(game)
    if not objectives:
        return ObjectiveSecurityResult(0.0, ())
    credit, scoring_player = _live_credit(game, perspective, objectives)
    if completed:
        scores = {coords: float(value) for coords, value in credit.items()}
    else:
        _validate_live_horizon(game)
        projection = SecurityProjection(game, available_unit_ids)
        scores = _live_scores(projection, perspective, scoring_player, credit)
    rows = tuple(ObjectiveSecurity(coords, credit[coords], scores[coords])
                 for coords in _objective_order(game, objectives))
    return ObjectiveSecurityResult(_aggregate(rows), rows)


def _live_credit(game, perspective, objectives):
    scoring_seats = objective_control_scoring_seats(game)
    if len(scoring_seats) != 1:
        raise ValueError(
            "Objective security requires an unambiguous scoring side")
    scoring_seat, = scoring_seats
    scoring_player = game.players[scoring_seat]
    scores_by_occupation = perspective is scoring_player
    credit = {state.objective.coords:
              (scoring_seat in state.occupying_seats)
              == scores_by_occupation for state in objectives}
    return credit, scoring_player


def _validate_live_horizon(game):
    if (game.turn_limit is None
            or not any(p is game.current_player for p in game.players)):
        raise ValueError(
            "Live objective security needs a turn limit and current seat")


def _objective_order(game, objectives):
    board_order = tuple(state.objective.coords for state in objectives)
    scenario_order = game.scenario_objective_order
    if scenario_order and Counter(scenario_order) == Counter(board_order):
        return scenario_order
    return board_order


def _aggregate(rows):
    return fmean(row.security for row in rows)


def _live_scores(projection, perspective, scoring_player, credit):
    tiles = tuple(projection.board.get_hex(*coords) for coords in credit)
    support = _best_support(projection, perspective, scoring_player, tiles)
    scores = {}
    for tile in tiles:
        coords = (tile.row, tile.column)
        friendly, enemy = _local_strengths(
            perspective, tile, projection.live.get(tile, ()), support[tile])
        scores[coords] = (credit[coords] + friendly) / (1 + friendly + enemy)
    return scores


def _best_support(projection, perspective, scoring_player, tiles):
    best = {tile: [0.0, 0.0] for tile in tiles}
    for origin in projection.origins:
        unit = origin.unit
        side = int(unit.player is not perspective)
        targets = _support_targets(
            projection, unit, unit.player is scoring_player, tiles)
        if not targets:
            continue
        factor = 1.0 if origin.arrival_round is None else 0.5
        # Even a zero-cost endpoint cannot exceed this phase's discounted
        # strength. As the bound falls, drop targets already at least as good.
        for turn, costs in projection.reachable_phases(origin):
            delay = turn - projection.current_round
            targets = [target for target in targets
                       if _support_ceiling(target, delay, factor)
                       > best[target.tile][side]]
            if not targets:
                break
            for target in targets:
                value = _support_at(projection, unit, target, turn, costs)
                slot = best[target.tile]
                slot[side] = max(slot[side], value * factor)
    return best


def _support_targets(projection, unit, scoring_side, tiles):
    targets = []
    for tile in tiles:
        garrison = projection.live.get(tile, ())
        if unit in garrison:
            continue
        hostile = tuple(u for u in garrison if not u.is_friendly(unit))
        if hostile:
            target = _SupportTarget(
                tile, tuple(projection.neighbors(tile)), unit.get_attack(),
                hostile if scoring_side else ())
        else:
            endpoints = ((tile,) if scoring_side else
                         (tile, *projection.neighbors(tile)))
            target = _SupportTarget(tile, endpoints, unit.get_defense())
        if target.strength > 0:
            targets.append(target)
    return targets


def _support_ceiling(target, delay, factor):
    minimum = 1 + delay + bool(target.hostile_garrison)
    return target.strength / minimum * factor


def _support_at(projection, unit, target, turn, costs):
    candidates = (
        costs[id(tile)] for tile in target.endpoints if id(tile) in costs
        and (not target.hostile_garrison or projection.can_follow_up(
            unit, turn, tile, target.tile, target.hostile_garrison))
    )
    cost = min(candidates, default=None)
    if cost is None:
        return 0.0
    delay = turn - projection.current_round + bool(target.hostile_garrison)
    return target.strength / (1 + delay + cost / max(1, unit.get_move()))


def _local_strengths(perspective, tile, garrison, support):
    strengths = list(support)
    shift = 0 if tile.terrain is None else tile.terrain.combat_odds_shift
    scale = 1 + max(0, -shift)
    for unit in garrison:
        side = int(unit.player is not perspective)
        strengths[side] += scale * unit.get_defense()
    return strengths
