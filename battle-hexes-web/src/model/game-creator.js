import { Board } from "./board";
import { Faction } from "./faction";
import { Game } from "./game";
import { Players } from "../player/player";
import { PlayerFactory } from "../player/player-factory";
import { Unit } from "./unit";
import { Terrain } from "./terrain";
import { Objective } from "./objective";
import { Road, RoadType } from './road';

export class GameCreator {
  createGame(gameData) {
    if (!Number.isInteger(gameData.gameVersion) || gameData.gameVersion < 1) {
      throw new TypeError('gameVersion must be a positive integer');
    }
    const board = new Board(gameData.board.rows, gameData.board.columns);
    board.stackingLimit = this.#extractStackingLimit(gameData);
    const scenarioId = this.#extractScenarioId(gameData);
    const playerTypeIds = this.#extractPlayerTypeIds(gameData);
    const turnLimit = this.#extractTurnLimit(gameData);
    const turnNumber = this.#extractTurnNumber(gameData);
    const players = this.#getPlayers(gameData, playerTypeIds);

    const game = new Game(
      gameData.id,
      ['Movement', 'Combat', 'End Turn'],
      players,
      board,
      {
        scenarioId,
        playerTypeIds,
        scores: this.#getScores(gameData),
        turnLimit,
        turnNumber,
        gameStatus: gameData?.gameStatus ?? null,
        currentPhase: gameData?.currentPhase,
        pendingCombats: gameData?.pendingCombats ?? [],
        reinforcements: gameData?.reinforcements,
        gameLog: gameData?.gameLog ?? [],
        combatResultsTable: gameData.combatResultsTable,
        gameVersion: gameData.gameVersion,
        ppoTurn: gameData.ppoTurn ?? null,
      },
    );
    this.#addTerrain(board, gameData.board);
    this.#addUnits(board, game.getPlayers(), gameData.board);
    board.refreshCombat();
    this.#addRoads(board, gameData);
    this.#addObjectives(board, gameData);
    return game;
  }

  #extractScenarioId(gameData) {
    const candidates = [
      gameData?.scenarioId,
    ];

    return candidates.find((value) => typeof value === 'string' && value.trim().length > 0) ?? null;
  }

  #extractTurnLimit(gameData) {
    const candidates = [
      gameData?.turnLimit,
    ];

    for (const candidate of candidates) {
      if (Number.isInteger(candidate) && candidate > 0) {
        return candidate;
      }
    }

    return null;
  }

  #extractTurnNumber(gameData) {
    const candidates = [
      gameData?.turnNumber,
    ];

    for (const candidate of candidates) {
      if (Number.isInteger(candidate) && candidate > 0) {
        return candidate;
      }
    }

    return 1;
  }

  #extractStackingLimit(gameData) {
    const stackingLimit = gameData?.stackingLimit;
    return Number.isInteger(stackingLimit) && stackingLimit > 0
      ? stackingLimit
      : null;
  }

  #extractPlayerTypeIds(gameData) {

    const candidates = [
      gameData?.playerTypeIds,
      gameData?.playerTypes,
    ];

    for (const candidate of candidates) {
      if (Array.isArray(candidate) && candidate.every((value) => typeof value === 'string' && value.trim().length > 0)) {
        return [...candidate];
      }
    }

    return null;
  }

  #getPlayers(gameData, playerTypeIds) {
    const playerFactory = new PlayerFactory();
    const players = gameData.players.map((player, seat) => playerFactory.createPlayer(
      player.name,
      playerTypeIds?.[seat] === 'ppo-crossroads-frozen' ? 'PPO' : player.type,
      this.#getFactions(player),
    ));
    return new Players(players, gameData.activePlayer);
  }

  #getFactions(playerData) {
    const factions = new Array();
    for (let faction of playerData.factions) {
      factions.push(new Faction(faction.id, faction.name, faction.color, faction.sounds));
    }
    return factions;
  }

  #addUnits(board, players, boardData) {
    const factionMap = this.#getFactionMap(players);
    for (let unitData of boardData.units) {
      const faction = factionMap.get(unitData.factionId);
      const unit = new Unit(
        unitData.id,
        unitData.name,
        faction,
        unitData.type,
        unitData.attack,
        unitData.defense,
        unitData.move,
        unitData.echelon,
        unitData.defensiveFireAvailable ?? true,
      );
      if (Object.hasOwn(unitData, 'movementPointsRemaining')) {
        unit.movesRemaining = unitData.movementPointsRemaining;
      }
      board.addUnit(unit, unitData.row, unitData.column);
    }
  }

  #addTerrain(board, boardData) {
    const terrainData = boardData?.terrain;
    const terrainTypes = new Map();

    if (terrainData?.types) {
      for (const [key, value] of Object.entries(terrainData.types)) {
        const name = value?.name ?? key;
        const color = value?.color ?? '#F0F0F0';
        const moveCost = Number.isFinite(value?.moveCost) && value.moveCost > 0
          ? value.moveCost
          : 1;
        const combatOddsShift = Number.isFinite(value?.combatOddsShift)
          ? value.combatOddsShift
          : 0;
        terrainTypes.set(key, new Terrain(name, color, moveCost, combatOddsShift));
      }
    }

    const defaultTerrainId = typeof terrainData?.default === 'string' ? terrainData.default : null;
    const defaultTerrain =
      (defaultTerrainId ? terrainTypes.get(defaultTerrainId) : null)
      ?? (defaultTerrainId ? new Terrain(defaultTerrainId, '#F0F0F0', 1) : new Terrain('default', '#F0F0F0', 1));

    for (const hex of board.getAllHexes()) {
      hex.setTerrain(defaultTerrain);
    }

    if (!Array.isArray(terrainData?.hexes)) {
      return;
    }

    for (const hexData of terrainData.hexes) {
      const targetHex = board.getHex(hexData.row, hexData.column);
      if (!targetHex) {
        continue;
      }
      const terrainId = typeof hexData.terrain === 'string' ? hexData.terrain : null;
      const terrain = terrainId ? terrainTypes.get(terrainId) ?? defaultTerrain : defaultTerrain;
      targetHex.setTerrain(terrain);
    }
  }

  #getFactionMap(players) {
    const factionMap = new Map();
    for (let player of players.getAllPlayers()) {
      for (let faction of player.getFactions()) {
        factionMap.set(faction.getId(), faction);
      }
    }
    return factionMap;
  }

  #addObjectives(board, gameData) {
    const objectivesData = gameData?.objectives;
    if (!Array.isArray(objectivesData)) {
      return;
    }

    for (const objectiveData of objectivesData) {
      const targetHex = board.getHex(objectiveData.row, objectiveData.column);
      if (!targetHex) {
        continue;
      }
      const type = typeof objectiveData.type === 'string' ? objectiveData.type : '';
      const points = Number.isFinite(objectiveData.points) ? objectiveData.points : 0;
      targetHex.addObjective(new Objective(type, points));
    }
  }

  #addRoads(board, gameData) {
    if (!gameData || typeof gameData !== 'object') {
      return;
    }

    const boardRoadData = gameData?.board && typeof gameData.board === 'object' ? gameData.board : null;
    const roadData = Array.isArray(boardRoadData?.roadPaths)
      ? boardRoadData
      : gameData;

    if (!Array.isArray(roadData.roadPaths)) {
      return;
    }

    const roadTypeMap = this.#createRoadTypes(roadData.roadTypes);

    for (const roadPathData of roadData.roadPaths) {
      const road = this.#createRoad(roadPathData, roadTypeMap);
      if (road) {
        board.addRoad(road);
      }
    }
  }

  #createRoadTypes(roadTypesData) {
    const roadTypeMap = new Map();

    if (!roadTypesData || typeof roadTypesData !== 'object') {
      return roadTypeMap;
    }

    for (const [name, movementCost] of Object.entries(roadTypesData)) {
      if (typeof name === 'string' && Number.isFinite(movementCost)) {
        roadTypeMap.set(name, new RoadType(name, movementCost));
      }
    }

    return roadTypeMap;
  }

  #createRoad(roadPathData, roadTypeMap) {
    const roadType = roadTypeMap.get(roadPathData?.type);
    if (!roadType || !Array.isArray(roadPathData?.path)) {
      return null;
    }

    const path = roadPathData.path
      .filter((hexCoord) => Number.isInteger(hexCoord?.row) && Number.isInteger(hexCoord?.column))
      .map((hexCoord) => [hexCoord.row, hexCoord.column]);

    if (path.length === 0) {
      return null;
    }

    return new Road(roadType, path);
  }

  #getScores(gameData) {
    const scores = gameData?.scores;
    if (!scores || typeof scores !== 'object') {
      return {};
    }

    const entries = Object.entries(scores).map(([playerName, value]) => {
      const safeValue = Number.isFinite(value) ? value : 0;
      return [playerName, safeValue];
    });

    return Object.fromEntries(entries);
  }
}
