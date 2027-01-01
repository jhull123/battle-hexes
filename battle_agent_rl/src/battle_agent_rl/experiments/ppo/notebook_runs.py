"""Configure and run notebook campaigns through the existing campaign CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

from .config import CampaignConfig
from .fixed_checkpoints import FIXED_CHECKPOINTS
from .notebook_design import valid_run_id
from .notebook_evidence import (
    read_run, verify_initial_weights, verify_openings,
)
from .notebook_protocol import NotebookProtocol
from .runtime import require_runtime_binding
from .store import non_serving_path, write_once


_PREREQUISITE = {"train": None, "validate": "train", "held-out": "validate"}
_HELD_OUT = ("held-out", FIXED_CHECKPOINTS)


def read_archived_json(path, member):
    """Read an exact JSON member without unpacking the archive."""
    with tarfile.open(path, "r:gz") as archive:
        entry = archive.getmember(member)
        if not entry.isfile():
            raise ValueError(f"{member} is not a regular file in {path}")
        with archive.extractfile(entry) as stream:
            return json.load(stream)


def _campaign_environment(repo):
    return dict(
        os.environ, PYTHONHASHSEED="0",
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
        PYTHONPATH=os.pathsep.join(str(repo / project / "src") for project in (
            "battle_agent_rl", "battle_hexes_core",
        )),
    )


def _campaign_runtime(repo):
    command = [
        sys.executable, "-c",
        "import json, sys; "
        "from battle_agent_rl.experiments.ppo.runtime import "
        "configure_cpu, runtime_record; "
        "configure_cpu(); print(json.dumps("
        "runtime_record(sys.argv, require_checkout=True)))",
    ]
    result = subprocess.run(
        command, cwd=repo, env=_campaign_environment(repo),
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"Cannot inspect campaign runtime: {result.stderr}")
    return json.loads(result.stdout)


def _invoke_campaign(repo, stage, config_path, directory, *, steps=(),
                     experiment_plan=None):
    command = [
        sys.executable, "-m", "battle_agent_rl.experiments.ppo.cli", stage,
        "--config", str(config_path), "--run-dir", str(directory),
    ]
    if stage in ("validate", "held-out"):
        command.append("--scripted-only")
    if stage == FIXED_CHECKPOINTS:
        for step in steps:
            command.extend(("--step", str(step)))
    if experiment_plan is not None:
        command.extend(("--experiment-plan", str(experiment_plan)))
    result = subprocess.run(
        command, cwd=repo, env=_campaign_environment(repo),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        check=False,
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

    def __init__(self, repo, output, configs=None, *, mode=None, design=None):
        active_mode = "pilot" if design is None else "run-or-load"
        default_mode = "pilot" if design is None else "load-only"
        self.mode = mode if mode is not None else os.environ.get(
            "BATTLE_HEXES_NOTEBOOK_MODE", default_mode,
        )
        if self.mode not in (active_mode, "load-only"):
            raise ValueError(
                f"BATTLE_HEXES_NOTEBOOK_MODE must be '{active_mode}' "
                "or 'load-only'"
            )
        self.repo = Path(repo).resolve()
        self.output = self._outside_checkout(Path(output).expanduser())
        self.protocol = None
        self.steps = ()
        if design is not None:
            configs = design.configs
            self.protocol = NotebookProtocol(self.output, design)
            self.steps = design.steps
        self.configs = {}
        for run_id, config in configs.items():
            if not valid_run_id(run_id):
                raise ValueError(f"Invalid campaign run ID: {run_id!r}")
            try:
                self.configs[run_id] = CampaignConfig.model_validate(config)
            except ValueError as error:
                raise ValueError(f"{run_id} configuration: {error}") from error
        self.run_dirs = {name: self.output / "runs" / name
                         for name in self.configs}

    def run_stage(self, stage):
        """Run or load one stage and return validated records by run ID."""
        prerequisite = ("validate" if stage == FIXED_CHECKPOINTS and self.steps
                        else _PREREQUISITE[stage])
        binding = self._read_binding()
        evidence = {name: self._read(name, binding) for name in self.configs}
        self._verify_matrix(evidence)
        pending = [
            name for name, stages in evidence.items()
            if stage not in stages
            and (prerequisite is None or prerequisite in stages)
        ]
        if self.mode != "load-only" and pending:
            if stage in _HELD_OUT and not _all_frozen(evidence):
                raise ValueError(
                    "Freeze all configured runs before held-out play"
                )
            binding = self._check_runtime(binding)
            for name in sorted(pending):
                evidence[name] = self._invoke(stage, name, binding)
                self._verify_matrix(evidence)
        return {name: stages[stage] for name, stages in evidence.items()
                if stage in stages}

    def _read_binding(self):
        if self.protocol is None:
            return None
        for name in self.configs:
            self._paths(name)
        return self.protocol.read(has_evidence=any(
            (self.output / part).exists() for part in ("configs", "runs")
        ))

    def _check_runtime(self, binding):
        if self.protocol is None:
            return None
        runtime = _campaign_runtime(self.repo)
        if binding is None:
            return self.protocol.bind(runtime)
        require_runtime_binding(runtime, binding)
        return binding

    def _verify_matrix(self, evidence):
        if self.protocol is not None:
            verify_initial_weights(evidence, self.configs)
            if not _all_frozen(evidence) and any(
                    stage in stages for stages in evidence.values()
                    for stage in _HELD_OUT):
                raise ValueError(
                    "Orphaned held-out evidence: not all runs are frozen"
                )
        verify_openings(evidence, self.configs)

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

    def _read(self, name, binding):
        return read_run(self.configs[name], *self._paths(name),
                        steps=self.steps, binding=binding)

    def _invoke(self, stage, name, binding):
        config_path, run_dir = self._paths(name)
        try:
            if stage == "train" and not config_path.exists():
                config_path.parent.mkdir(parents=True, exist_ok=True)
                write_once(config_path, self.configs[name].model_dump())
            print(f"{stage} {name}…", flush=True)
            options = {} if self.protocol is None else {
                "steps": self.steps, "experiment_plan": self.protocol.path,
            }
            _invoke_campaign(self.repo, stage, config_path, run_dir, **options)
        except OSError as error:
            raise RuntimeError(
                f"{name} {stage} ({run_dir}): {error}"
            ) from error
        result = self._read(name, binding)
        if stage not in result:
            raise ValueError(
                f"{name} {stage}: missing evidence after campaign at {run_dir}"
            )
        return result


def _all_frozen(evidence):
    return all("validate" in stages for stages in evidence.values())
