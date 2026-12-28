"""The predeclared Crossroads objective-control experiment."""

import re

from .curriculum_plan import (
    PROTOCOL as CURRICULUM_PROTOCOL,
    ComparisonPlan, crossroads_config, run_id,
)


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
_RUNTIME_KEYS = (
    "git_commit", "architecture", "versions", "dependencies", "torch_build",
    "torch_threads", "torch_interop_threads", "torch_deterministic",
    "environment",
)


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

    @staticmethod
    def runtime_binding(runtime):
        if (not isinstance(runtime, dict)
                or runtime.get("git_dirty") is not False
                or not isinstance(runtime.get("git_commit"), str)
                or not re.fullmatch(r"[0-9a-f]{40}", runtime["git_commit"])):
            raise ValueError("A clean source commit binding is required")
        if (not all(key in runtime for key in _RUNTIME_KEYS)
                or runtime["architecture"] != "x86_64"
                or runtime["torch_threads"] != 1
                or runtime["torch_interop_threads"] != 1
                or runtime["torch_deterministic"] is not True):
            raise ValueError("A pinned deterministic CPU runtime is required")
        return {key: runtime[key] for key in _RUNTIME_KEYS}
