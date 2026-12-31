"""Configure and run notebook campaigns through the existing campaign CLI."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from .config import CampaignConfig
from .notebook_evidence import read_run, verify_openings
from .store import non_serving_path, write_once


_PREREQUISITE = {"train": None, "validate": "train", "held-out": "validate"}


def read_archived_json(path, member):
    """Read an exact JSON member without unpacking the archive."""
    with tarfile.open(path, "r:gz") as archive:
        entry = archive.getmember(member)
        if not entry.isfile():
            raise ValueError(f"{member} is not a regular file in {path}")
        with archive.extractfile(entry) as stream:
            return json.load(stream)


def _invoke_campaign(repo, stage, config_path, directory):
    environment = dict(
        os.environ, PYTHONHASHSEED="0",
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join(str(repo / project / "src") for project in (
            "battle_agent_rl", "battle_hexes_core",
        )),
    )
    command = [
        sys.executable, "-m", "battle_agent_rl.experiments.ppo.cli", stage,
        "--config", str(config_path), "--run-dir", str(directory),
    ]
    if stage != "train":
        command.append("--scripted-only")
    result = subprocess.run(
        command, cwd=repo, env=environment, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode:
        raise RuntimeError(
            f"{directory.name} {stage}: campaign exited {result.returncode} "
            f"({config_path}): {result.stdout.strip()}"
        )


class NotebookCampaigns:
    """Keep configuration, paths and execution mode fixed across cells."""

    def __init__(self, repo, output, configs, *, mode=None):
        self.mode = mode if mode is not None else os.environ.get(
            "BATTLE_HEXES_NOTEBOOK_MODE", "pilot",
        )
        if self.mode not in ("pilot", "load-only"):
            raise ValueError(
                "BATTLE_HEXES_NOTEBOOK_MODE must be 'pilot' or 'load-only'"
            )
        self.repo = Path(repo).resolve()
        self.output = self._outside_checkout(Path(output).expanduser())
        self.configs = {}
        for run_id, config in configs.items():
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", run_id):
                raise ValueError(f"Invalid campaign run ID: {run_id!r}")
            try:
                self.configs[run_id] = CampaignConfig.model_validate(config)
            except ValueError as error:
                raise ValueError(f"{run_id} configuration: {error}") from error
        self.run_dirs = {name: self.output / "runs" / name
                         for name in self.configs}

    def run_stage(self, stage):
        """Run or load one stage and return validated records by run ID."""
        prerequisite = _PREREQUISITE[stage]
        evidence = {name: self._read(name) for name in self.configs}
        verify_openings(evidence, self.configs)
        pending = [
            name for name, stages in evidence.items()
            if stage not in stages
            and (prerequisite is None or prerequisite in stages)
        ]
        if self.mode == "pilot" and pending:
            if stage == "held-out" and any(
                "validate" not in stages for stages in evidence.values()
            ):
                raise ValueError(
                    "Freeze all configured runs before held-out play"
                )
            for name in sorted(pending):
                evidence[name] = self._invoke(stage, name)
                verify_openings(evidence, self.configs)
        return {name: stages[stage] for name, stages in evidence.items()
                if stage in stages}

    def _outside_checkout(self, path):
        resolved = non_serving_path(path)
        if resolved.is_relative_to(self.repo):
            raise ValueError(
                f"Notebook output must be outside the checkout: {path}"
            )
        return resolved

    def _paths(self, name):
        config_path = self.output / "configs" / f"{name}.json"
        run_dir = self.run_dirs[name]
        for path in (config_path, run_dir):
            if (self._outside_checkout(path) != path
                    or path.is_symlink() or path.parent.is_symlink()):
                raise ValueError(
                    f"{name}: unexpected notebook path link: {path}"
                )
            if path.parent.exists() and not path.parent.is_dir():
                raise ValueError(f"{name}: not a directory: {path.parent}")
        return config_path, run_dir

    def _read(self, name):
        return read_run(self.configs[name], *self._paths(name))

    def _invoke(self, stage, name):
        config_path, run_dir = self._paths(name)
        try:
            if stage == "train" and not config_path.exists():
                config_path.parent.mkdir(parents=True, exist_ok=True)
                write_once(config_path, self.configs[name].model_dump())
            print(f"{stage} {name}…", flush=True)
            _invoke_campaign(self.repo, stage, config_path, run_dir)
        except OSError as error:
            raise RuntimeError(
                f"{name} {stage} ({run_dir}): {error}"
            ) from error
        result = self._read(name)
        if stage not in result:
            raise ValueError(
                f"{name} {stage}: missing evidence after campaign at {run_dir}"
            )
        return result
