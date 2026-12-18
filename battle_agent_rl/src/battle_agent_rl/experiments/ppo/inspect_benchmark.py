"""Inspect a Crossroads benchmark workspace or retained bundle."""

import argparse
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys


def _record(directory, name):
    path = directory / name
    opener = open
    compressed = path.with_suffix(".json.gz")
    if not path.exists() and compressed.is_file():
        path, opener = compressed, gzip.open
    try:
        with opener(path, mode="rt", encoding="utf-8") as source:
            record = json.load(source)
    except FileNotFoundError:
        return None
    except (EOFError, OSError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(record, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return record


def _sha256(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def _check_workspace(workspace):
    result = subprocess.run(
        ["sha256sum", "--check", "--quiet", "verified.sha256"],
        cwd=workspace, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False,
    )
    if result.returncode:
        raise ValueError(result.stdout.strip() or "Checksum check failed")


def _check_bundle(bundle, freeze, report):
    checkpoint = freeze["checkpoint"]
    for name, expected in (
        ("plan.json", freeze["plan_sha256"]),
        ("selected/checkpoint.zip", checkpoint["checkpoint_sha256"]),
        ("selected/manifest.json", checkpoint["manifest_sha256"]),
    ):
        if _sha256(bundle / name) != expected:
            raise ValueError(f"{name}: does not match the freeze record")
    if (report["freeze_sha256"] != _sha256(bundle / "freeze.json")
            or report["checkpoint"] != checkpoint):
        raise ValueError("held-out/report.json: does not match the freeze")


def _show_training(plan, training, freeze):
    if plan is not None:
        runtime = plan["runtime"]
        versions = runtime["versions"]
        print(f"Runtime:    {runtime['architecture']} · "
              f"SB3 {versions['stable_baselines3']} / "
              f"SB3-Contrib {versions['sb3_contrib']} · "
              f"PyTorch {versions['torch']}")
    if training is None:
        print("Training:   no completed training record")
    else:
        print(f"Training:   {training['accepted_orders']:,} legal orders · "
              f"{len(training['candidates'])} candidates")
    if freeze is None:
        print("Selection:  not frozen")
    else:
        checkpoint = freeze["checkpoint"]
        print(f"Selection:  step {checkpoint['steps']:,} · "
              f"checkpoint {checkpoint['checkpoint_sha256'][:12]}…")


def _seed_label(plan):
    seeds = sorted(plan["config"]["held_out_seeds"])
    if seeds and seeds[-1] - seeds[0] + 1 == len(seeds):
        return f"seeds {seeds[0]}–{seeds[-1]} · "
    return f"{len(seeds)} nonconsecutive seeds · "


def _show_evaluation(plan, report):
    if report is None:
        print("Held-out:   no completed report")
        return
    rows = report["matchups"]
    completed = sum(row["completed"] for row in rows)
    scheduled = sum(row["scheduled"] for row in rows)
    cutoffs = sum(row["cutoff_count"] for row in rows)
    seeds = _seed_label(plan) if plan is not None else ""
    print(f"Held-out:   {seeds}{completed}/{scheduled} completed · "
          f"{cutoffs} cutoffs")
    outcomes = []
    for row in rows:
        if row["policy"] == "ppo":
            counts = row["outcomes"]
            outcomes.append(
                f"{row['opponent']} "
                f"{counts['win']}/{counts['loss']}/{counts['draw']}")
    print(f"PPO W/L/D:  {' · '.join(outcomes)}")
    primary = report["primary"]["match_points"]
    conclusion = report["verdict"]
    if primary is not None:
        low, high = primary["interval_95"]
        conclusion += (f" · {primary['mean']:+.3f} match points "
                       f"[{low:+.3f}, {high:+.3f}]")
    print(f"Primary:    {conclusion}")


def _show_report(directory):
    path = directory / "held-out/report.txt"
    if path.is_file():
        print(f"\n{path.read_text(encoding='utf-8').rstrip()}")
    else:
        print("\nFull held-out report not available.")


def _install_status(bundle, workspace, directory):
    installed = bundle / "freeze.json"
    if (installed.is_file()
            and _sha256(installed) == _sha256(directory / "freeze.json")):
        return "matches the canonical freeze"
    backup = workspace / "previous-bundle"
    if backup.exists() or backup.is_symlink():
        return "blocked: previous-bundle already exists in the workspace"
    if not bundle.is_dir() or bundle.is_symlink():
        return "blocked: canonical bundle is missing or is a symlink"
    return "ready for replace"


def _inspect(bundle, workspace, full_report):
    directory = workspace / "run" if workspace is not None else bundle
    source = workspace if workspace is not None else bundle
    print(f"Crossroads benchmark — {source}")
    verified = (workspace is not None
                and (workspace / "verified.sha256").is_file())
    if verified:
        _check_workspace(workspace)

    plan = _record(directory, "plan.json")
    training = _record(directory, "training.json")
    freeze = _record(directory, "freeze.json")
    report = _record(directory, "held-out/report.json")
    _show_training(plan, training, freeze)
    _show_evaluation(plan, report)
    replay = directory / "held-out/replay-verification.txt"
    audit = (replay.read_text(encoding="utf-8").strip()
             if replay.is_file() else "")
    audit_status = f"{audit} (recorded)" if audit else "no replay record"
    print(f"Audit:      {audit_status}")
    if report is not None and report["valid"] is not True:
        raise ValueError(report["error"] or "Held-out report is invalid")
    if workspace is None or verified:
        if any(record is None for record in (plan, training, freeze, report)):
            raise ValueError("Benchmark is missing a required campaign record")
    if workspace is None:
        _check_bundle(bundle, freeze, report)
        print("Checksums:  checkpoint, manifest and plan match freeze")
    elif verified:
        print("Checksums:  verified")
        print(f"Install:    {_install_status(bundle, workspace, directory)}")
    else:
        print("Checksums:  no verified checksum record")
        print("Install:    blocked: finish run verification")
    if full_report:
        _show_report(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="replace-crossroads-benchmark.sh inspect", description=__doc__)
    parser.add_argument("work_dir", nargs="?", type=Path,
                        help="Run workspace (default: canonical bundle).")
    parser.add_argument("--report", action="store_true",
                        help="Include the full held-out table.")
    parser.add_argument("--bundle", required=True, type=Path,
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    workspace = args.work_dir.resolve() if args.work_dir is not None else None
    if workspace is not None and not workspace.is_dir():
        parser.error(f"workspace not found: {workspace}")
    try:
        _inspect(args.bundle, workspace, args.report)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        if workspace is not None:
            print("Install:    blocked: verification failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
