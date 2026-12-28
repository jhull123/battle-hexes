"""Train, validate, and evaluate the predeclared Crossroads comparison."""

import argparse
from pathlib import Path
import sys

from battle_agent_rl.ppo.artifacts import compatible_versions
from battle_agent_rl.ppo.crossroads_artifact import CAMPAIGN_DIR
from .curriculum_evaluation import (
    evaluate, read_comparison_training, regenerate_report, validate,
)
from .curriculum_metrics import comparison_report
from .curriculum_plan import ComparisonPlan, comparison_root
from .runtime import configure_cpu, runtime_record
from .store import read_json
from .training import train_campaign


def main(argv=None):
    comparison_main(argv, f"{__package__}.curriculum_comparison", __doc__,
                    ComparisonPlan)


def comparison_main(argv, module, description, plan_type, *,
                    record_runtime=runtime_record, compare=comparison_report):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("stage", choices=("train", "validate", "held-out",
                                          "report"))
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--replay-audit", action="store_true")
    args = parser.parse_args(argv)
    if args.replay_audit and args.stage != "held-out":
        parser.error("--replay-audit is only supported in held-out")
    try:
        command = list(sys.argv[1:] if argv is None else argv)
        print(_run(args, [sys.executable, "-m", module, *command],
                   plan_type, record_runtime, compare), flush=True)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Crossroads comparison: {error}\n")


def _run(args, command, plan_type, record_runtime, compare):
    configure_cpu()
    root = comparison_root(args.run_dir)
    if args.stage == "report":
        return regenerate_report(plan_type.open(root), compare=compare)

    runtime = record_runtime(command)
    if args.stage == "train":
        manifest = read_json(CAMPAIGN_DIR / "selected" / "manifest.json")
        if (runtime["architecture"] != "x86_64" or not compatible_versions(
                manifest["versions"], runtime["versions"])):
            raise ValueError("Training requires the pinned x86 CPU runtime")
        plan_type.start(root, runtime)
        plan = plan_type.open(root, runtime=record_runtime(command))
        for name, run in plan.runs.items():
            result = train_campaign(run)
            print(f'{name}: {result["accepted_orders"]} legal training orders',
                  flush=True)
        read_comparison_training(plan)
        return root / "plan.json"

    plan = plan_type.open(root, runtime=runtime)
    if args.stage == "validate":
        return validate(plan, runtime)
    return evaluate(plan, runtime, replay_audit=args.replay_audit,
                    compare=compare)


if __name__ == "__main__":
    main()
