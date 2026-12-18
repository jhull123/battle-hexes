"""Versioned JSON training opponent schedule, independent of model RNG."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from battle_agent_rl.scripted import ScriptedOpening

from .scenario_controllers import CONTROLLER_IDS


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
