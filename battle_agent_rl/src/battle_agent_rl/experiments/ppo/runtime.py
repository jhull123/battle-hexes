"""Exact runtime provenance and deterministic CPU setup for campaign stages."""

from importlib.metadata import distributions
import os
from pathlib import Path
import platform
import subprocess
import sys

import torch

from battle_agent_rl.ppo.artifacts import versions


def configure_cpu():
    if os.environ.get("PYTHONHASHSEED") != "0":
        raise ValueError("Start campaign processes with PYTHONHASHSEED=0")
    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)


def _git(*args):
    result = subprocess.run(
        ["git", "-C", str(Path(__file__).resolve().parent), *args],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        error = result.stderr.strip()
        raise RuntimeError(f"Cannot record code revision: {error}")
    return result.stdout.strip()


def _cpu():
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or platform.machine()


def runtime_record(command, *, include_revision=True, require_checkout=False):
    if require_checkout:
        from battle_hexes_core.scenario import scenario_loader

        root = Path(_git("rev-parse", "--show-toplevel")).resolve()
        core_source = root / "battle_hexes_core" / "src"
        loader_path = Path(scenario_loader.__file__).resolve()
        if not loader_path.is_relative_to(core_source):
            raise ValueError("Campaign requires core from the same checkout")
    revision = (
        {"git_commit": _git("rev-parse", "HEAD"),
         "git_dirty": bool(_git("status", "--porcelain",
                                "--untracked-files=normal",
                                "--ignore-submodules=none"))}
        if include_revision else {}
    )
    return {
        "command": command, "python_executable": sys.executable,
        **revision,
        "platform": platform.platform(), "architecture": platform.machine(),
        "cpu": _cpu(), "versions": versions(),
        "dependencies": {d.metadata["Name"]: d.version for d in distributions()
                         if d.metadata["Name"]},
        "torch_build": torch.__config__.show(),
        "torch_threads": torch.get_num_threads(),
        "torch_interop_threads": torch.get_num_interop_threads(),
        "torch_deterministic": torch.are_deterministic_algorithms_enabled(),
        "environment": {k: os.environ.get(k) for k in (
            "PYTHONHASHSEED", "OMP_NUM_THREADS", "MKL_NUM_THREADS")},
    }
