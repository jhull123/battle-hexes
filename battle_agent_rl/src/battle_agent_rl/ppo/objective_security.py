"""Independent tactical objective scores; no game transitions or rewards."""

from collections.abc import Collection
from dataclasses import dataclass
from statistics import fmean

from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.objective_state import live_objective_state
from battle_hexes_core.unit.unit import Unit

from .decision_binding import DecisionBinding
from .decision_bounds import terrain_values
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
        binding: DecisionBinding, pending_ids: Collection[str],
) -> ObjectiveSecurityResult:
    """Read tactical security at a movement boundary or a core ending."""
    game = binding.game
    completed = game.game_status.state == "completed"
    if not completed and game.current_phase != "movement":
        raise ValueError("Objective security requires a live movement phase")
    if not binding.objective_coords:
        return ObjectiveSecurityResult(0.0, ())
    if (binding.scoring_player is not binding.learner
            and binding.scoring_player is not binding.opponent):
        raise ValueError(
            "Objective security requires an unambiguous scoring side")
    scoring_seat = next(seat for seat, player in enumerate(game.players)
                        if player is binding.scoring_player)
    learner_scores = binding.learner is binding.scoring_player
    credit = {state.objective.coords:
              (scoring_seat in state.occupying_seats) == learner_scores
              for state in live_objective_state(game)}
    scores = ({coords: float(credited) for coords, credited in credit.items()}
              if completed else _live_scores(binding, pending_ids, credit))
    rows = tuple(ObjectiveSecurity(coords, credit[coords], scores[coords])
                 for coords in binding.objective_coords)
    return ObjectiveSecurityResult(_aggregate(rows), rows)


def _aggregate(rows):
    return fmean(row.security for row in rows)


def _live_scores(binding, pending_ids, credit):
    projection = SecurityProjection(binding.game, pending_ids)
    tiles = tuple(projection.board.get_hex(*coords) for coords in credit)
    support = _best_support(projection, binding, tiles)
    scores = {}
    for tile in tiles:
        coords = (tile.row, tile.column)
        friendly, enemy = _local_strengths(
            binding, projection, tile, support[tile])
        scores[coords] = (credit[coords] + friendly) / (1 + friendly + enemy)
    return scores


def _best_support(projection, binding, tiles):
    best = {tile: [0.0, 0.0] for tile in tiles}
    for origin in projection.origins:
        unit = origin.unit
        side = int(unit.player is not binding.learner)
        targets = _support_targets(
            projection, unit, unit.player is binding.scoring_player, tiles)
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


def _local_strengths(binding, projection, tile, support):
    strengths = list(support)
    scale = 1 + max(0, -terrain_values(tile)[2])
    for unit in projection.live.get(tile, ()):
        side = int(unit.player is not binding.learner)
        strengths[side] += scale * unit.get_defense()
    return strengths
