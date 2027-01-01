"""Exact runtime provenance and deterministic CPU setup for campaign stages."""

from importlib.metadata import distributions
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

import torch

from battle_agent_rl.ppo.artifacts import versions


_ENVIRONMENT_KEYS = ("PYTHONHASHSEED", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
_TEXT_KEYS = ("python_executable", "platform", "architecture", "cpu",
              "torch_build")
_THREAD_KEYS = ("torch_threads", "torch_interop_threads")
_BINDING_KEYS = (
    "git_commit", "architecture", "versions", "dependencies", "torch_build",
    *_THREAD_KEYS, "torch_deterministic", "environment",
)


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
        "environment": {k: os.environ.get(k) for k in _ENVIRONMENT_KEYS},
    }


def pinned_runtime_binding(runtime):
    """Extract runtime settings shared by a deterministic comparison."""
    if (not isinstance(runtime, dict)
            or runtime.get("git_dirty") is not False
            or not isinstance(runtime.get("git_commit"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", runtime["git_commit"])):
        raise ValueError("A clean source commit binding is required")
    if (not all(key in runtime for key in _BINDING_KEYS)
            or runtime["architecture"] != "x86_64"
            or runtime["torch_threads"] != 1
            or runtime["torch_interop_threads"] != 1
            or runtime["torch_deterministic"] is not True):
        raise ValueError("A pinned deterministic CPU runtime is required")
    return {key: runtime[key] for key in _BINDING_KEYS}


def require_runtime_binding(runtime, expected):
    verify_runtime_record(runtime)
    if pinned_runtime_binding(runtime) != expected:
        raise ValueError(
            "Source commit or runtime differs from the experiment"
        )


def verify_runtime_record(record):
    """Validate recorded provenance without comparing environments."""
    if not isinstance(record, dict):
        raise ValueError("Expected a campaign runtime record")
    for key in _TEXT_KEYS:
        if not _nonempty_text(record.get(key)):
            raise ValueError(f"Invalid campaign runtime {key}")
    command = record.get("command")
    if (not isinstance(command, list) or not command
            or not _nonempty_text(command[0])
            or any(not isinstance(arg, str) for arg in command)):
        raise ValueError("Invalid campaign runtime command")
    revision = record.get("git_commit")
    if (not isinstance(revision, str)
            or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision)
            or type(record.get("git_dirty")) is not bool):
        raise ValueError("Invalid campaign runtime source revision")
    for key in _THREAD_KEYS:
        if type(record.get(key)) is not int or record[key] < 1:
            raise ValueError(f"Invalid campaign runtime {key}")
    if type(record.get("torch_deterministic")) is not bool:
        raise ValueError("Invalid campaign runtime torch_deterministic")
    _verify_runtime_versions(record)
    environment = record.get("environment")
    if not isinstance(environment, dict) or any(
        key not in environment
        or (environment[key] is not None
            and not isinstance(environment[key], str))
        for key in _ENVIRONMENT_KEYS
    ):
        raise ValueError("Invalid campaign runtime environment")


def _nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def _verify_runtime_versions(record):
    required = versions().keys()
    for key in ("versions", "dependencies"):
        entries = record.get(key)
        if not isinstance(entries, dict) or not all(
            _nonempty_text(name) and _nonempty_text(version)
            for name, version in entries.items()
        ):
            raise ValueError(f"Invalid campaign runtime {key}")
    if not required <= record["versions"].keys():
        raise ValueError("Missing campaign runtime versions")
    dependencies = {
        name.lower().replace("-", "_") for name in record["dependencies"]
    }
    if not required - {"python"} <= dependencies:
        raise ValueError("Missing campaign runtime dependencies")
