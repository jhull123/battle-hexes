"""The predeclared Crossroads objective-control experiment."""

from .curriculum_plan import (
    PROTOCOL as CURRICULUM_PROTOCOL,
    ComparisonPlan, crossroads_config, run_id,
)
from .runtime import pinned_runtime_binding


WEIGHTS = {"terminal-only": 0.0, "half-weight": 0.5, "unit-weight": 1.0}
TRAINING_SEEDS = {9012: 300000, 9013: 310000, 9014: 320000}
PRIMARY = ("half-weight", "terminal-only")
PROTOCOL = {
    **CURRICULUM_PROTOCOL,
    "experiment": "objective-control-reward-shaping",
    "primary": "half-weight minus terminal-only, held-out match points",
    "other_contrasts": [
        "half-weight minus terminal-only final margin",
        "unit-weight minus terminal-only, both metrics",
        "each arm minus each baseline, both metrics",
    ],
    "objective_control_boundaries": [
        "cycle_start conditional on reaching the cycle", "terminal",
    ],
    "tactical_comparator": {
        "controller": CURRICULUM_PROTOCOL["evaluation_opponent"],
        "seat": 1, "epsilon": 0.0,
    },
    "verdict": {
        "positive": "half-weight shaping supported",
        "negative": "terminal-only favored",
        "otherwise": "inconclusive",
    },
}


def declared_configs():
    return {
        run_id(arm, seed): dict(
            crossroads_config(seed, first_game, "330000:330024",
                              "340000:340064", 0.25, 0.25),
            objective_control_weight=weight,
        )
        for arm, weight in WEIGHTS.items()
        for seed, first_game in TRAINING_SEEDS.items()
    }


class ShapingPlan(ComparisonPlan):
    protocol = PROTOCOL

    @staticmethod
    def configs():
        return declared_configs()

    runtime_binding = staticmethod(pinned_runtime_binding)
