"""Predeclared increment 15 protocol and its six campaign plans."""

from dataclasses import dataclass
from pathlib import Path

from battle_agent_rl.ppo.artifacts import digest, write_json
from battle_agent_rl.ppo.crossroads_artifact import CAMPAIGN_DIR
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from .config import (
    AUDIT_SEED_COUNT, BOOTSTRAP_INTERVAL_INDICES, BOOTSTRAP_SAMPLES,
    BOOTSTRAP_SEED,
)
from .store import CampaignRun, non_serving_path, read_json


ARMS = {"decay": (1.0, 0.0), "fixed": (0.25, 0.25)}
TRAINING_SEEDS = {9009: 210000, 9010: 220000, 9011: 230000}
VALIDATION_SEEDS = "240000:240024"
HELD_OUT_SEEDS = "250000:250064"
OPENING = {"mode": "randomized", "balanced_probability": 0.5}
SERVING = "09c-ppo"
TACTICAL = "scripted-wehrmacht"
REFERENCE = {
    "freeze_sha256":
        "373e5fba0af98fbcd9543989580d9aef305510a239f07faffa008c8466c5e947",
    "manifest_sha256":
        "0f2e26682bf1884df42629316ed398b0536e513254b5d3bddd790af99ed46b2c",
    "checkpoint_sha256":
        "fa482b0596643f139e11d8c9e34d8b6fb6c1b1cbed649b6158359a1788ef4159",
    "policy_sha256":
        "3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f",
}
INTERVAL_INDICES = BOOTSTRAP_INTERVAL_INDICES
EPSILON_BUCKETS = (0, 0.25, 0.5, 0.75, 1)
PROTOCOL = {
    "version": 1,
    "evaluation_opponent": SCRIPTED_LIVE,
    "evaluation_epsilon": 0.0,
    "ranking": ["scripted match points descending",
                "scripted objective margin descending",
                "earliest steps", "candidate path"],
    "primary": "decay minus fixed, held-out match points",
    "other_contrasts": ["decay minus fixed objective margin",
                        "each arm minus each baseline, both metrics"],
    "bootstrap": {"seed": BOOTSTRAP_SEED, "samples": BOOTSTRAP_SAMPLES,
                  "interval_indices": list(INTERVAL_INDICES),
                  "unit": "evaluation seed block",
                  "match_point_units_per_point": 2,
                  "model_pairs": "equal weight within each block"},
    "audit_seed_count": AUDIT_SEED_COUNT,
    "epsilon_bucket_upper_bounds": list(EPSILON_BUCKETS),
    "objective_control_boundaries": ["cycle_start", "terminal"],
    "baselines": [SERVING, TACTICAL],
    "09c_reference": REFERENCE,
}


def comparison_root(path):
    root = non_serving_path(path)
    if root.is_relative_to(CAMPAIGN_DIR.resolve()):
        raise ValueError("Experiment outputs cannot use the serving bundle")
    return root


def run_id(arm, model_seed):
    return f"{arm}-{model_seed}"


def declared_configs():
    configs = {}
    for arm, (start, end) in ARMS.items():
        for seed, first_game in TRAINING_SEEDS.items():
            configs[run_id(arm, seed)] = crossroads_config(
                seed, first_game, VALIDATION_SEEDS, HELD_OUT_SEEDS, start, end,
            )
    return configs


def crossroads_config(seed, first_game, validation, held_out, start, end):
    return {
        "scenario_id": "d_day_crossroads",
        "scenario_revision": "ff04321c81956ad420ca158f17748fbe400ab399",
        "scenario_sha256": (
            "325d4c799884b1b15251b2ea167a32868"
            "e82d5d2627dd7d08fb5793b0b5bfe68"
        ),
        "learner_seat": 1, "model_seed": seed, "total_timesteps": 8192,
        "n_steps": 128, "batch_size": 64, "checkpoint_interval": 16,
        "training_seeds": f"{first_game}:{first_game + 8193}",
        "validation_seeds": validation,
        "held_out_seeds": held_out,
        "opponent_schedule": {
            "version": 2, "scripted_opening": OPENING,
            "epsilon_start": start, "epsilon_end": end,
            "epsilon_decay_steps": 4096,
        },
    }


def verify_serving_files():
    freeze_path = CAMPAIGN_DIR / "freeze.json"
    selected = CAMPAIGN_DIR / "selected"
    freeze = read_json(freeze_path)
    actual = {
        "freeze_sha256": digest(freeze_path),
        "manifest_sha256": digest(selected / "manifest.json"),
        "checkpoint_sha256": digest(selected / "checkpoint.zip"),
        "policy_sha256": freeze["checkpoint"]["policy_sha256"],
    }
    if actual != REFERENCE:
        raise ValueError("Serving bundle differs from published 09c identity")


@dataclass(frozen=True)
class ComparisonPlan:
    root: Path
    runs: dict
    sha256: str

    protocol = PROTOCOL

    @staticmethod
    def configs():
        return declared_configs()

    @staticmethod
    def runtime_binding(runtime):
        # Increment 15 records provenance without requiring a pinned checkout.
        return None

    @property
    def model_seeds(self):
        return tuple(sorted({run.config.model_seed
                             for run in self.runs.values()}))

    @property
    def reference_run(self):
        return next(iter(self.runs.values()))

    @classmethod
    def start(cls, root, runtime):
        cls.runtime_binding(runtime)
        verify_serving_files()
        root.mkdir(parents=True)
        (root / "configs").mkdir()
        runs = {}
        for name, config in cls.configs().items():
            path = root / "configs" / f"{name}.json"
            write_json(path, config)
            runs[name] = CampaignRun.start(root / "runs" / name, path, runtime)
        path = root / "plan.json"
        write_json(path, _plan_record(cls.protocol, runs, runtime))
        return cls(root, runs, digest(path))

    @classmethod
    def open(cls, root, *, runtime=None):
        path = root / "plan.json"
        record = read_json(path)
        expected_binding = cls.runtime_binding(record["runtime"])
        if (runtime is not None
                and cls.runtime_binding(runtime) != expected_binding):
            raise ValueError("Source commit or runtime differs from the plan")
        runs = {}
        for name, config in cls.configs().items():
            config_path = root / "configs" / f"{name}.json"
            if read_json(config_path) != config:
                raise ValueError(f"{name}: config differs from protocol")
            run = CampaignRun.open(root / "runs" / name, config_path)
            if expected_binding is not None:
                run_plan = read_json(run.root / "plan.json")
                binding = cls.runtime_binding(run_plan["runtime"])
                if binding != expected_binding:
                    raise ValueError(f"{name}: runtime differs from the plan")
            runs[name] = run
        if record != _plan_record(cls.protocol, runs, record["runtime"]):
            raise ValueError("Saved experiment plan differs from its inputs")
        return cls(root, runs, digest(path))


def _plan_record(protocol, runs, runtime):
    return {
        "protocol": protocol, "runtime": runtime,
        "runs": {
            name: {"config": run.plan_config(),
                   "plan_sha256": run.plan_sha256,
                   "arm": name.rsplit("-", 1)[0],
                   "model_seed": run.config.model_seed}
            for name, run in runs.items()
        },
    }
