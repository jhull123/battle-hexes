"""Train, validate, then test one frozen scenario PPO campaign."""

import argparse
from pathlib import Path
import sys

from .campaign_evaluation import held_out_campaign, validate_campaign
from .campaign_runtime import configure_cpu, runtime_record
from .campaign_store import CampaignRun, non_serving_path
from .campaign_training import train_campaign


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("train", "validate", "held-out"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--replay-audit", action="store_true")
    args = parser.parse_args(argv)
    if args.replay_audit and args.stage != "held-out":
        parser.error("--replay-audit is only supported in held-out")
    try:
        result = _run(args, list(sys.argv[1:] if argv is None else argv))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Campaign: {error}\n")
    print(result)


def _run(args, argv):
    configure_cpu()
    root = non_serving_path(args.run_dir)
    runtime = runtime_record([
        sys.executable, "-m", "battle_agent_rl.ppo.scenario_campaign", *argv,
    ])
    if args.stage == "train":
        run = CampaignRun.start(root, args.config, runtime)
        result = train_campaign(run)
        return f'{root}: {result["accepted_orders"]} legal training orders'
    run = CampaignRun.open(root, args.config)
    if args.stage == "validate":
        freeze = validate_campaign(run, runtime)
        return f'{root / "freeze.json"}: {freeze["checkpoint"]["path"]}'
    result = held_out_campaign(run, runtime, replay_audit=args.replay_audit)
    if args.replay_audit:
        games = result["audited_games"]
        return f"Replayed {games} held-out audit games exactly"
    return f'{root / "held-out" / "report.txt"}: {result["verdict"]}'


if __name__ == "__main__":
    main()
