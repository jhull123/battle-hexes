"""Shared live-plan execution and ordinary core phase/scoring transitions."""

from battle_hexes_core.combat.combat import Combat
from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer


def close_movement(game):
    ObjectiveScorer().award_hold_objectives(game)
    if not game.finalize_completed_phase():
        game.end_movement()


def resolve_combat(game, rng):
    results = Combat(game, rng=rng).resolve_combat()
    game.end_combat()
    ObjectiveScorer().award_hold_objectives_after_combat(game, results)
    game.update_game_status(finalize=True)
    game.finalize_completed_phase()
    return results


def end_side(game):
    ObjectiveScorer().recalculate_scenario_victory(game)
    if not game.finalize_completed_phase():
        game.end_turn()


def finish_side(game, rng):
    """Close movement, resolve combat once if needed, and end through core."""
    if game.current_phase == "movement":
        close_movement(game)
    if game.current_phase == "combat":
        resolve_combat(game, rng)
    if game.current_phase == "end_turn":
        end_side(game)


def apply_live_plan(game, plan, pending, rng, *, finish_when_spent=True):
    """Apply an already validated order, consume its ID even on interruption.

    Pending is a mutable set of identities, independent of movement points.
    All callers validate their representation before entering this workflow.
    """
    resolution = game.apply_movement_plans([plan])
    pending.discard(plan.unit.id)
    pending.intersection_update(
        u.id for u in game.board.get_units() if u.get_coords() is not None)
    if (not game.finalize_completed_movement()
            and not pending and finish_when_spent):
        finish_side(game, rng)
    return resolution
