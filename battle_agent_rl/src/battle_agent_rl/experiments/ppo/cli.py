"""Train, validate, and evaluate checkpoints for a scenario PPO campaign."""

import argparse
from pathlib import Path
import sys

from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE

from .evaluation import held_out_campaign, validate_campaign
from .fixed_checkpoints import FIXED_CHECKPOINTS, evaluate_fixed_checkpoints
from .runtime import (
    configure_cpu, pinned_runtime_binding, require_runtime_binding,
    runtime_record,
)
from .scripted_evaluation import evaluate_scripted_campaign
from .store import CampaignRun, non_serving_path, read_json
from .training import train_campaign


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(
        "train", "validate", "held-out", FIXED_CHECKPOINTS,
    ))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--replay-audit", action="store_true")
    parser.add_argument("--scripted-only", action="store_true",
                        help="use only PPO versus live scripted play")
    parser.add_argument("--step", type=int, action="append",
                        help="recorded checkpoint step (repeatable)")
    parser.add_argument("--experiment-plan", type=Path,
                        help="require the notebook experiment runtime binding")
    args = parser.parse_args(argv)
    if args.replay_audit and args.stage != "held-out":
        parser.error("--replay-audit is only supported in held-out")
    if args.scripted_only and (args.stage not in ("validate", "held-out")
                               or args.replay_audit):
        parser.error("--scripted-only requires validation or fresh held-out")
    if args.stage == FIXED_CHECKPOINTS and not args.step:
        parser.error("fixed-checkpoints requires at least one --step")
    if args.stage != FIXED_CHECKPOINTS and args.step is not None:
        parser.error("--step is only supported in fixed-checkpoints")
    try:
        result = _run(args, list(sys.argv[1:] if argv is None else argv))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Campaign: {error}\n")
    print(result)


def _run(args, argv):
    configure_cpu()
    root = non_serving_path(args.run_dir)
    command = [
        sys.executable, "-m", "battle_agent_rl.experiments.ppo.cli", *argv,
    ]
    runtime = runtime_record(
        command, require_checkout=args.experiment_plan is not None,
    )
    if args.experiment_plan is not None:
        expected = pinned_runtime_binding(
            read_json(args.experiment_plan)["runtime"],
        )
        require_runtime_binding(runtime, expected)
    if args.stage == "train":
        run = CampaignRun.start(root, args.config, runtime)
        result = train_campaign(run)
        return f'{root}: {result["accepted_orders"]} legal training orders'
    run = CampaignRun.open(root, args.config)
    if args.stage == FIXED_CHECKPOINTS:
        result = evaluate_fixed_checkpoints(run, runtime, steps=args.step)
        games = len(result["games"])
        return f'{root / FIXED_CHECKPOINTS / "report.json"}: {games} games'
    if args.stage == "validate":
        if args.scripted_only:
            freeze = validate_campaign(
                run, runtime, opponents=(SCRIPTED_LIVE,),
            )
        else:
            freeze = validate_campaign(run, runtime)
        return f'{root / "freeze.json"}: {freeze["checkpoint"]["path"]}'
    if args.scripted_only:
        result = evaluate_scripted_campaign(run, runtime)
        games = result["completed"]
        return f'{root / "held-out" / "report.json"}: {games} completed games'
    result = held_out_campaign(run, runtime, replay_audit=args.replay_audit)
    if args.replay_audit:
        games = result["audited_games"]
        return f"Replayed {games} held-out audit games exactly"
    return f'{root / "held-out" / "report.txt"}: {result["verdict"]}'


if __name__ == "__main__":
    main()
