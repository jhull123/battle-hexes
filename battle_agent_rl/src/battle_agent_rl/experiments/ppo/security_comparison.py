"""Train, freeze and evaluate the Crossroads objective-security comparison."""

from functools import partial

from .curriculum_comparison import comparison_main
from .curriculum_metrics import comparison_report
from .curriculum_plan import crossroads_config, run_id
from .runtime import runtime_record
from .shaping_plan import PROTOCOL as CONTROL_PROTOCOL, ShapingPlan
from .store import PLAN_FORMAT_VERSION


WEIGHTS = {"terminal-only": 0.0, "security-half-weight": 0.5}
TRAINING_SEEDS = {9022: 350000, 9023: 360000, 9024: 370000}
PRIMARY = ("security-half-weight", "terminal-only")
PROTOCOL = {
    **CONTROL_PROTOCOL,
    "experiment": "objective-security-reward-shaping",
    "primary": "security-half-weight minus terminal-only, held-out match "
               "points",
    "other_contrasts": [
        "security-half-weight minus terminal-only final margin",
        "each arm minus each baseline, both metrics",
    ],
    "bind_validation_results": True,
    "tactical_review": {
        "arms": list(WEIGHTS),
        "opening": "first-cycle Wehrmacht movement",
        "response": "earliest cycle-start with any Airborne occupation",
    },
    "verdict": {
        "positive": "security shaping supported",
        "negative": "terminal-only favored",
        "otherwise": "inconclusive",
    },
}


def declared_configs():
    return {
        run_id(arm, seed): dict(
            crossroads_config(seed, first_game, "380000:380024",
                              "390000:390064", 0.25, 0.25),
            objective_control_weight=0.0, objective_security_weight=weight,
        )
        for arm, weight in WEIGHTS.items()
        for seed, first_game in TRAINING_SEEDS.items()
    }


class SecurityPlan(ShapingPlan):
    protocol = PROTOCOL
    configs = staticmethod(declared_configs)

    @classmethod
    def open(cls, root, *, runtime=None):
        plan = super().open(root, runtime=runtime)
        if any(run.plan_format_version != PLAN_FORMAT_VERSION
               for run in plan.runs.values()):
            raise ValueError("Security comparison requires format-2 campaigns")
        return plan


def security_verdict(interval_sums):
    lower, upper = interval_sums
    labels = PROTOCOL["verdict"]
    if lower > 0:
        return labels["positive"]
    if upper < 0:
        return labels["negative"]
    return labels["otherwise"]


security_report = partial(comparison_report, arms=tuple(WEIGHTS),
                          primary=PRIMARY, decide=security_verdict, horizon=8)


def main(argv=None):
    comparison_main(
        argv, f"{__package__}.security_comparison", __doc__, SecurityPlan,
        record_runtime=partial(runtime_record, require_checkout=True),
        compare=security_report,
    )


if __name__ == "__main__":
    main()
