"""Validated scenario-independent inputs and versioned campaign protocols."""

from itertools import combinations

from pydantic import (
    BaseModel, ConfigDict, Field, ValidationInfo, field_validator,
    model_validator,
)

from battle_agent_rl.ppo.episode_schedule import (
    OpponentCurriculum, OpponentSchedule,
)
from battle_agent_rl.ppo.reward_shaping import (
    DEFAULT_GAMMA, TrainingReward, unit_interval,
)
from battle_agent_rl.ppo.scenario_controllers import (
    CONTROLLER_IDS, MOVEMENT_SEED_FORMAT, SCRIPTED_LIVE,
)
from battle_agent_rl.ppo.scenario_manifest import POLICY_KWARGS


PPO = "ppo"
VALIDATION_OPPONENTS = (SCRIPTED_LIVE, "random")
HELD_OUT_OPPONENTS = CONTROLLER_IDS
HELD_OUT_POLICIES = (PPO, *CONTROLLER_IDS)
RANDOM_SEED_DOMAIN = "battle-hexes:ppo-campaign:v1:evaluated-random"
BOOTSTRAP_SEED = 0
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_INTERVAL_INDICES = (249, 9749)
AUDIT_SEED_COUNT = 3
ALGORITHM = {
    "learning_rate": 0.0003, "gamma": DEFAULT_GAMMA, "gae_lambda": 0.95,
    "n_epochs": 10, "clip_range": 0.2, "ent_coef": 0.0, "vf_coef": 0.5,
    "max_grad_norm": 0.5, "normalize_advantage": True, "target_kl": None,
}
PROTOCOL = {
    "version": 1,
    "algorithm": ALGORITHM,
    "policy": {"name": "MultiInputPolicy", "kwargs": POLICY_KWARGS},
    "validation_opponents": list(VALIDATION_OPPONENTS),
    "held_out_opponents": list(HELD_OUT_OPPONENTS),
    "held_out_policies": list(HELD_OUT_POLICIES),
    "selection": ["scripted match points", "scripted objective margin",
                  "random match points", "earliest steps", "candidate path"],
    "primary": {"opponent": SCRIPTED_LIVE, "baseline": SCRIPTED_LIVE,
                "metric": "match_points"},
    "rng": {
        "game": "random.Random(game_seed) for core and random opponent",
        "scripted_opening": "ScriptedGameOpening(game_seed), per core seat",
        "random_evaluated_seat": f"SHA-256 {RANDOM_SEED_DOMAIN}:<seed>:<seat>",
    },
    "bootstrap": {"seed": BOOTSTRAP_SEED, "samples": BOOTSTRAP_SAMPLES,
                  "interval_indices": list(BOOTSTRAP_INTERVAL_INDICES)},
    "audit_seed_count": AUDIT_SEED_COUNT,
}
CURRICULUM_PROTOCOL = {
    **PROTOCOL,
    "version": 2,
    "training_opponent": {
        "controller": SCRIPTED_LIVE,
        "schedule": "linear epsilon decay by accepted orders at reset",
        "evaluation_epsilon": 0.0,
    },
    "rng": {
        **PROTOCOL["rng"],
        "scripted_movement": (
            f"random.Random({MOVEMENT_SEED_FORMAT}) for positive epsilon"
        ),
    },
}


class CampaignConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    scenario_id: str = Field(pattern=r"^[\w-]+$")
    scenario_dir: str | None = None
    scenario_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    scenario_revision: str | None = None
    learner_seat: int = Field(ge=0, le=1)
    model_seed: int = Field(ge=0, lt=2**32)
    total_timesteps: int = Field(ge=2)
    n_steps: int = Field(ge=2)
    batch_size: int = Field(ge=2)
    checkpoint_interval: int = Field(ge=1)
    training_seeds: list[int]
    validation_seeds: list[int]
    held_out_seeds: list[int]
    opponent_schedule: OpponentCurriculum | OpponentSchedule
    objective_control_weight: float = 0.0
    objective_security_weight: float = 0.0

    @field_validator("objective_control_weight", "objective_security_weight",
                     mode="before")
    @classmethod
    def validate_weight(cls, value, info: ValidationInfo):
        return unit_interval(value, info.field_name)

    @field_validator("opponent_schedule", mode="before")
    @classmethod
    def require_schedule_version(cls, value):
        if isinstance(value, dict) and "version" not in value:
            raise ValueError("An opponent schedule needs a version")
        return value

    @field_validator("training_seeds", "validation_seeds", "held_out_seeds",
                     mode="before")
    @classmethod
    def parse_seeds(cls, value):
        if isinstance(value, str):
            try:
                start, stop = map(int, value.split(":"))
            except ValueError as error:
                raise ValueError("Expected a start:stop seed range") from error
            return list(range(start, stop))
        return value

    @model_validator(mode="after")
    def validate_protocol(self):
        splits = (self.training_seeds, self.validation_seeds,
                  self.held_out_seeds)
        if any(not seeds or len(seeds) != len(set(seeds)) for seeds in splits):
            raise ValueError("Each split needs distinct integer seeds")
        if any(set(a).intersection(b) for a, b in combinations(splits, 2)):
            raise ValueError("Campaign seed splits overlap")
        if len(self.training_seeds) < self.total_timesteps + 1:
            raise ValueError("Reserve a training seed for each possible reset")
        if (self.total_timesteps % self.n_steps
                or self.n_steps % self.batch_size):
            raise ValueError("Budget and batches must fit whole rollouts")
        return self

    @property
    def protocol(self):
        return PROTOCOL if self.opponent_schedule.version == 1 \
            else CURRICULUM_PROTOCOL

    @property
    def training_reward(self):
        return TrainingReward(
            self.objective_control_weight, ALGORITHM["gamma"],
            objective_security_weight=self.objective_security_weight,
        )

    def require_curriculum(self):
        if not isinstance(self.opponent_schedule, OpponentCurriculum):
            raise ValueError(
                "New training requires opponent_schedule version 2; "
                "use the recorded revision for historical training"
            )
        return self.opponent_schedule

    def training_seed_at(self, ordinal):
        if ordinal >= len(self.training_seeds):
            raise RuntimeError("Campaign exhausted its training seed schedule")
        return self.training_seeds[ordinal]

    def checkpoints(self):
        interval = self.n_steps * self.checkpoint_interval
        return [*range(interval, self.total_timesteps, interval),
                self.total_timesteps]
