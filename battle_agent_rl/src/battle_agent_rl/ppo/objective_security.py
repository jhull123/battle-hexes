"""Translate the PPO decision boundary to the shared core metric."""

from collections.abc import Collection
from dataclasses import replace

from battle_hexes_core.analysis import (
    ObjectiveSecurity, ObjectiveSecurityResult,
    evaluate_objective_security as evaluate_game_security,
)

from .decision_binding import DecisionBinding

__all__ = [
    "ObjectiveSecurity", "ObjectiveSecurityResult",
    "evaluate_objective_security",
]


def evaluate_objective_security(
        binding: DecisionBinding, pending_ids: Collection[str],
) -> ObjectiveSecurityResult:
    """Evaluate from the learner's seat with the current seat's pending IDs."""
    result = evaluate_game_security(binding.game, binding.learner, pending_ids)
    core_order = tuple(row.coords for row in result.objectives)
    if core_order == binding.objective_coords:
        return result
    # A binding can specify a different presentation order for the same board.
    by_coords = {row.coords: row for row in result.objectives}
    return replace(result, objectives=tuple(
        by_coords[coords] for coords in binding.objective_coords))
