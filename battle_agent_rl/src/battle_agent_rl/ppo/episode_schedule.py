"""Versioned training opponent schedules, independent of model RNG."""

from typing import Literal

from pydantic import (
    BaseModel, ConfigDict, Field, field_validator, model_validator,
)

from battle_agent_rl.scripted import ScriptedOpening

from .scenario_controllers import (
    CONTROLLER_IDS, DEFAULT_SCRIPTED_OPENING, SCRIPTED_LIVE, movement_seed,
)


DEFAULT_EPSILON_START = 0.0
DEFAULT_EPSILON_END = 0.0
DEFAULT_EPSILON_DECAY_STEPS = 1


class OpeningSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    mode: str
    balanced_probability: float

    def controller_settings(self):
        return ScriptedOpening(self.mode, self.balanced_probability)

    @field_validator("mode")
    @classmethod
    def known_mode(cls, value):
        if value not in ("deterministic", "randomized"):
            raise ValueError("Unknown scripted opening mode")
        return value

    @field_validator("balanced_probability")
    @classmethod
    def probability(cls, value):
        if not 0 <= value <= 1:
            raise ValueError("Opening probability must be between 0 and 1")
        return value


class OpponentSchedule(BaseModel):
    """Version 1 campaign schedule, retained to validate historical runs."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    version: int = Field(ge=1, le=1)
    cycle: list[str]
    scripted_opening: OpeningSettings

    @field_validator("cycle")
    @classmethod
    def known_policies(cls, value):
        if not value or any(policy not in CONTROLLER_IDS for policy in value):
            raise ValueError("An opponent cycle needs known live policies")
        return value

    def policy_at(self, ordinal):
        return self.cycle[ordinal % len(self.cycle)]


class CurriculumReset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seed: int
    opponent: Literal["scripted-live"]
    accepted_orders_at_reset: int = Field(ge=0)
    epsilon: float = Field(ge=0, le=1)
    movement_seed: str


class OpponentCurriculum(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    version: int = Field(default=2, ge=2, le=2)
    scripted_opening: OpeningSettings
    epsilon_start: float = Field(default=DEFAULT_EPSILON_START, ge=0, le=1)
    epsilon_end: float = Field(default=DEFAULT_EPSILON_END, ge=0, le=1)
    epsilon_decay_steps: int = Field(default=DEFAULT_EPSILON_DECAY_STEPS, gt=0)

    @model_validator(mode="after")
    def validate_endpoints(self):
        if self.epsilon_end > self.epsilon_start:
            raise ValueError("epsilon_end cannot exceed epsilon_start")
        return self

    def epsilon_at(self, progress):
        start, end = self.epsilon_start, self.epsilon_end
        if progress == 0 or start == end:
            return start
        if progress >= self.epsilon_decay_steps:
            return end
        return start + (end - start) * (progress / self.epsilon_decay_steps)

    def reset_record(self, seed, opponent_seat, progress):
        return CurriculumReset(
            seed=seed, opponent=SCRIPTED_LIVE,
            accepted_orders_at_reset=progress,
            epsilon=self.epsilon_at(progress),
            movement_seed=movement_seed(seed, opponent_seat),
        )


DEFAULT_CURRICULUM = OpponentCurriculum(
    scripted_opening=OpeningSettings.model_validate(
        DEFAULT_SCRIPTED_OPENING, from_attributes=True),
)
