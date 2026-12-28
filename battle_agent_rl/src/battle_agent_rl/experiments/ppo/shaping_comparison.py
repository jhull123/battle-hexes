"""Train, freeze, and evaluate the Crossroads objective-control comparison."""

from functools import partial

from .curriculum_comparison import comparison_main
from .curriculum_metrics import comparison_report
from .runtime import runtime_record
from .shaping_plan import PRIMARY, PROTOCOL, WEIGHTS, ShapingPlan


def shaping_verdict(interval_sums):
    lower, upper = interval_sums
    labels = PROTOCOL["verdict"]
    if lower > 0:
        return labels["positive"]
    if upper < 0:
        return labels["negative"]
    return labels["otherwise"]


shaping_report = partial(comparison_report, arms=tuple(WEIGHTS),
                         primary=PRIMARY, decide=shaping_verdict, horizon=8)


def main(argv=None):
    comparison_main(
        argv, f"{__package__}.shaping_comparison", __doc__, ShapingPlan,
        record_runtime=partial(runtime_record, require_checkout=True),
        compare=shaping_report,
    )


if __name__ == "__main__":
    main()
