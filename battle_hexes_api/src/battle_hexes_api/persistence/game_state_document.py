"""Validated persistence-document models for authoritative game state."""

from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, StrictInt,
    model_validator,
)

from battle_hexes_api.schemas.epsilon import Epsilon


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


RngWord = Annotated[int, Field(ge=0, le=0xFFFFFFFF)]
RngWords = Annotated[
    tuple[RngWord, ...], Field(strict=False, min_length=625, max_length=625)
]
MovementRngState = Annotated[
    tuple[Literal[3], RngWords, FiniteFloat | None], Field(strict=False)
]


class ScriptedMovement(Model):
    epsilon: Epsilon
    rng_state: MovementRngState | None

    @model_validator(mode="after")
    def _validate_rng_state(self):
        if self.epsilon > 0 and self.rng_state is None:
            raise ValueError("Stochastic movement requires an RNG state")
        if self.rng_state is not None and self.rng_state[1][-1] > 624:
            raise ValueError("Invalid movement RNG index")
        return self


class Player(Model):
    name: str
    type_id: Literal[
        "human", "random", "q-learning", "scripted", "ppo-crossroads-frozen",
    ]
    scripted_movement: ScriptedMovement | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def _validate_scripted_movement(self):
        if "scripted_movement" in self.model_fields_set and (
            self.type_id != "scripted" or self.scripted_movement is None
        ):
            raise ValueError("Movement settings require a scripted seat")
        return self


class PendingCombat(Model):
    attacker_unit_ids: list[str]
    defender_unit_ids: list[str]


class Status(Model):
    state: Literal["in_progress", "completed"]
    winner_player_name: str | None
    winner_faction_id: str | None
    reason: str | None
    message: str | None


class Score(Model):
    player_name: str
    points: StrictInt


class Unit(Model):
    unit_id: str
    disposition: Literal["active", "reinforcement", "eliminated"]
    row: StrictInt | None
    column: StrictInt | None
    movement_points_remaining: StrictInt
    ended_last_friendly_turn_with_defensive_fire_eligibility: StrictBool
    forced_to_retreat_since_last_friendly_turn: StrictBool
    defensive_fire_spent_this_off_turn: StrictBool
    defensive_fire_available: StrictBool
    defensive_fire_modifier: float


class Reinforcement(Model):
    group_id: str
    entered: StrictBool


class ScriptedObjectiveAssignment(Model):
    unit_id: str
    row: StrictInt
    column: StrictInt


class Document(Model):
    state_schema_version: StrictInt
    game_id: str
    scenario_id: str
    scenario_version: str
    players: list[Player]
    current_player_name: str | None
    turn_number: StrictInt
    current_phase: Literal["movement", "combat", "end_turn"] | None
    pending_combats: list[PendingCombat]
    terminal: StrictBool
    game_status: Status
    scores: list[Score]
    active_unit_ids: list[str]
    units: list[Unit]
    reinforcements: list[Reinforcement]
    reinforcement_history: list[dict[str, Any]]
    combat_history: list[dict[str, Any]]
    defensive_fire_history: list[dict[str, Any]]
    ppo_state: Any = None
    scripted_objective_assignments: list[
        ScriptedObjectiveAssignment
    ] | None = Field(default=None, exclude_if=lambda value: value is None)
    scripted_overflow_evaluated: StrictBool | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
