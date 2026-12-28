"""Utilities for loading scenario definitions from JSON files."""

# Grandfathered legacy module; split before removing this exception.
# pylint: disable=too-many-lines

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationError,
)

from .scenario import (
    Objective,
    DefensiveFireConfig,
    Scenario,
    ScenarioFaction,
    ScenarioHexData,
    ScenarioRoad,
    ScenarioRoadType,
    ScenarioEntryLocation,
    ScenarioReinforcement,
    ScenarioTerrainType,
    ScenarioUnit,
    ScenarioVictory,
)
from .scenario_validator import ScenarioValidator

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScenarioPaths:
    """Resolved filesystem locations for scenario resources."""

    directory: Path

    @classmethod
    def default(cls) -> "ScenarioPaths":
        base_dir = Path(__file__).resolve().parents[1]
        return cls(directory=base_dir / "scenarios")


class ScenarioFactionData(BaseModel):
    """Faction configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    color: str
    player: str
    sounds: dict[str, Any] = Field(default_factory=dict)


class ScenarioUnitData(BaseModel):
    """Unit configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    faction: str
    type: str
    echelon: str | None = None
    attack: int
    defense: int
    movement: int
    defensive_fire_modifier: float = 1.0


class DefensiveFireConfigData(BaseModel):
    """Defensive fire configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    base_probability: float
    minimum: float
    maximum: float


class ScenarioTerrainTypeData(BaseModel):
    """Terrain type configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    color: str
    move_cost: int = 1
    defensive_fire_modifier: float = 1.0
    combat_odds_shift: StrictInt = 0


class ScenarioHexDataEntry(BaseModel):
    """Hex configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    coords: tuple[int, int]
    terrain: str | None = None
    units: list[str] | None = None


class ScenarioObjectiveEntry(BaseModel):
    """Objective configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    coords: tuple[int, int]
    points: int
    type: str


class ScenarioRoadTypeData(BaseModel):
    """Road type configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    edge_move_cost: float


class ScenarioRoadEntry(BaseModel):
    """Road configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    type: str
    path: list[tuple[int, int]]


class ScenarioVictoryData(BaseModel):
    """Victory configuration as defined in a scenario file."""

    model_config = ConfigDict(frozen=True)

    method: str
    scoring_side: str
    description: str | None = None


class ScenarioEntryLocationData(BaseModel):
    """Fixed reinforcement entry location from a scenario file."""

    model_config = ConfigDict(frozen=True)

    mode: Literal["fixed"]
    coords: tuple[int, int]


class ScenarioReinforcementData(BaseModel):
    """Reinforcement group configuration from a scenario file."""

    model_config = ConfigDict(frozen=True)

    id: str
    units: list[str]
    arrival_turn: StrictInt = Field(ge=1)
    entry_location: ScenarioEntryLocationData


class ScenarioData(BaseModel):
    """Full scenario definition parsed from a JSON file."""

    model_config = ConfigDict(frozen=True)

    version: str
    id: str
    name: str
    description: str
    victory: ScenarioVictoryData | None = None
    defensive_fire: DefensiveFireConfigData | None = None
    turn_limit: int | None = None
    stacking_limit: StrictInt | None = Field(default=None, ge=1)
    board_size: tuple[int, int]
    factions: list[ScenarioFactionData]
    units: list[ScenarioUnitData]
    terrain_default: str | None = None
    terrain_types: dict[str, ScenarioTerrainTypeData] | None = None
    road_types: dict[str, ScenarioRoadTypeData] | None = None
    roads: list[ScenarioRoadEntry] | None = None
    hex_data: list[ScenarioHexDataEntry] | None = None
    objectives: list[ScenarioObjectiveEntry] | None = None
    reinforcements: list[ScenarioReinforcementData] | None = None

    def _build_objective_map(
        self,
    ) -> dict[tuple[int, int], list[Objective]]:
        """Build an index of objectives keyed by hex coordinates."""

        objective_map: dict[tuple[int, int], list[Objective]] = {}
        if not self.objectives:
            return objective_map

        for entry in self.objectives:
            objective_map.setdefault(entry.coords, []).append(
                Objective(
                    coords=entry.coords,
                    points=entry.points,
                    type=entry.type,
                )
            )

        return objective_map

    def _build_hex_entries(
        self,
        objective_map: dict[tuple[int, int], list[Objective]],
    ) -> list[ScenarioHexData]:
        """Build the hex data entries for a scenario."""

        hex_entries: list[ScenarioHexData] = []
        if self.hex_data:
            for entry in self.hex_data:
                hex_entries.append(
                    ScenarioHexData(
                        coords=entry.coords,
                        terrain=entry.terrain,
                        units=tuple(entry.units) if entry.units else None,
                        objectives=tuple(
                            objective_map.pop(entry.coords, [])
                        ),
                    )
                )

        if objective_map:
            for coords, objectives in sorted(objective_map.items()):
                hex_entries.append(
                    ScenarioHexData(
                        coords=coords,
                        objectives=tuple(objectives),
                    )
                )

        return hex_entries

    def _build_factions(self) -> tuple[ScenarioFaction, ...]:
        """Convert faction definitions into core data."""

        return tuple(
            ScenarioFaction(
                id=faction.id,
                name=faction.name,
                color=faction.color,
                player=faction.player,
                sounds=faction.sounds,
            )
            for faction in self.factions
        )

    def _build_units(self) -> tuple[ScenarioUnit, ...]:
        """Convert unit definitions into core data."""

        return tuple(
            ScenarioUnit(
                id=unit.id,
                name=unit.name,
                faction=unit.faction,
                type=unit.type,
                echelon=unit.echelon,
                attack=unit.attack,
                defense=unit.defense,
                movement=unit.movement,
                defensive_fire_modifier=unit.defensive_fire_modifier,
            )
            for unit in self.units
        )

    def _build_terrain_types(self) -> dict[str, ScenarioTerrainType]:
        """Convert terrain type definitions into core data."""

        return (
            {
                key: ScenarioTerrainType(
                    color=terrain_type.color,
                    move_cost=terrain_type.move_cost,
                    defensive_fire_modifier=(
                        terrain_type.defensive_fire_modifier
                    ),
                    combat_odds_shift=terrain_type.combat_odds_shift,
                )
                for key, terrain_type in self.terrain_types.items()
            }
            if self.terrain_types
            else {}
        )

    def _build_road_types(self) -> dict[str, ScenarioRoadType]:
        """Convert road type definitions into core data."""

        return (
            {
                key: ScenarioRoadType(
                    edge_move_cost=road_type.edge_move_cost
                )
                for key, road_type in self.road_types.items()
            }
            if self.road_types
            else {}
        )

    def _build_roads(self) -> tuple[ScenarioRoad, ...]:
        """Convert road definitions into core data."""

        return tuple(
            ScenarioRoad(type=road.type, path=tuple(road.path))
            for road in (self.roads or [])
        )

    def _build_reinforcements(self) -> tuple[ScenarioReinforcement, ...]:
        """Convert reinforcement definitions into core data."""
        return tuple(
            ScenarioReinforcement(
                id=group.id,
                units=tuple(group.units),
                arrival_turn=group.arrival_turn,
                entry_location=ScenarioEntryLocation(
                    mode=group.entry_location.mode,
                    coords=group.entry_location.coords,
                ),
            )
            for group in (self.reinforcements or [])
        )

    def to_core(self) -> Scenario:
        """Convert the validated payload into a core :class:`Scenario`."""

        objective_map = self._build_objective_map()
        hex_entries = self._build_hex_entries(objective_map)

        return Scenario(
            id=self.id,
            name=self.name,
            description=self.description,
            victory=(
                ScenarioVictory(
                    method=self.victory.method,
                    scoring_side=self.victory.scoring_side,
                    description=self.victory.description,
                )
                if self.victory
                else None
            ),
            turn_limit=self.turn_limit,
            stacking_limit=self.stacking_limit,
            board_size=self.board_size,
            factions=self._build_factions(),
            units=self._build_units(),
            terrain_default=self.terrain_default,
            terrain_types=self._build_terrain_types(),
            road_types=self._build_road_types(),
            roads=self._build_roads(),
            hex_data=tuple(hex_entries),
            objective_order=tuple(o.coords for o in self.objectives or ()),
            defensive_fire=(
                DefensiveFireConfig(
                    base_probability=self.defensive_fire.base_probability,
                    minimum=self.defensive_fire.minimum,
                    maximum=self.defensive_fire.maximum,
                )
                if self.defensive_fire
                else None
            ),
            reinforcements=self._build_reinforcements(),
        )


def _load_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:  # pragma: no cover - defensive
        raise FileNotFoundError(
            f"Scenario file '{path}' was not found"
        ) from exc
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive
        raise ValueError(
            f"Scenario file '{path}' contains invalid JSON"
        ) from exc


def load_scenario_data(
    scenario_id: str, *,
    scenario_dir: Path | None = None,
) -> ScenarioData:
    """Load the scenario definition for ``scenario_id``."""

    paths = (
        ScenarioPaths.default()
        if scenario_dir is None
        else ScenarioPaths(directory=Path(scenario_dir))
    )
    scenario_path = paths.directory / f"{scenario_id}.json"

    payload = _load_json(scenario_path)
    try:
        scenario = ScenarioData.model_validate(payload)
    except ValidationError as exc:  # pragma: no cover - defensive
        raise ValueError(
            "Scenario file "
            f"'{scenario_path}' is not a valid scenario definition"
        ) from exc

    if scenario.id != scenario_id:
        raise ValueError(
            f"Scenario '{scenario_id}' does not match file contents "
            f"(found id '{scenario.id}')"
        )

    LOGGER.info(
        "Loaded scenario id=%s name=%s stacking_limit=%s",
        scenario.id,
        scenario.name,
        scenario.stacking_limit,
    )

    return scenario


def load_scenario(
    scenario_id: str, *,
    scenario_dir: Path | None = None,
) -> Scenario:
    """Load ``scenario_id`` and return a core :class:`Scenario`."""

    scenario_data = load_scenario_data(
        scenario_id, scenario_dir=scenario_dir
    )
    scenario = scenario_data.to_core()
    ScenarioValidator().validate(scenario)
    return scenario


def iter_scenario_data(
    *, scenario_dir: Path | None = None
) -> Iterator[ScenarioData]:
    """Yield :class:`ScenarioData` objects for all scenario files."""

    paths = (
        ScenarioPaths.default()
        if scenario_dir is None
        else ScenarioPaths(directory=Path(scenario_dir))
    )
    if not paths.directory.exists():  # pragma: no cover - defensive
        return

    for path in sorted(paths.directory.glob("*.json")):
        payload = _load_json(path)
        try:
            scenario = ScenarioData.model_validate(payload)
        except ValidationError as exc:  # pragma: no cover - defensive
            raise ValueError(
                f"Scenario file '{path}' is not a valid scenario definition"
            ) from exc
        yield scenario


def iter_scenarios(
    *, scenario_dir: Path | None = None
) -> Iterator[Scenario]:
    """Yield core :class:`Scenario` instances for all scenario files."""

    for scenario_data in iter_scenario_data(scenario_dir=scenario_dir):
        yield scenario_data.to_core()
