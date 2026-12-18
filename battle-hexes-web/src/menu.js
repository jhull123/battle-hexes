import { battleHexesService } from './service/service-factory.js';
import { eventBus } from './event-bus.js';
import { BoardUpdater } from './model/board-updater.js';
import { SoundPlayer } from './sound-player.js';
import { ReinforcementsMenu } from './reinforcements-menu.js';
import { GameLogMenu } from './game-log/game-log-menu.js';
import { CombatResultsTableMenu } from './combat-results-table-menu.js';
import { createPlayerSwatch, getPlayerSwatchColor } from './faction-swatch.js';
import { showPpoCheckpointError } from './ppo-checkpoint-error.js';

export class Menu {
  #game;
  #selHexContentsDiv;
  #selHexCoordDiv;
  #selHexTerrainDiv;
  #selHexUnitsHeading;
  #selHexTerrainHeading;
  #selHexObjectivesDiv;
  #newGameBtn;
  #gameOverLabel;
  #autoNewGameChk;
  #showHexCoordsChk;
  #victoryPointsList;
  #scenarioOverviewHeading;
  #scenarioOverviewDescription;
  #scenarioVictoryHeading;
  #scenarioVictoryDescription;
  #activeScenarioId;
  #scenario = null;
  #scenarioDetailsRequestId = 0;
  #autoReloadScheduled = false;
  #onNewGameRequested;
  #reinforcementsMenu;
  #gameLogMenu;
  #service;
  #soundPlayer;
  #combatResultsTableMenu;
  #commandInFlight = false;
  static #SHOW_HEX_COORDS_STORAGE_KEY = 'battleHexes.showHexCoords';

  constructor(game, {
    onNewGameRequested,
    service = battleHexesService,
    soundPlayer = null,
  } = {}) {
    this.#game = game;
    this.#selHexContentsDiv = document.getElementById('selHexContents');
    this.#selHexCoordDiv = document.getElementById('selHexCoord');
    this.#selHexTerrainDiv = document.getElementById('selHexTerrain');
    this.#selHexUnitsHeading = document.getElementById('selHexUnitsHeading');
    this.#selHexTerrainHeading = document.getElementById('selHexTerrainHeading');
    this.#selHexObjectivesDiv = document.getElementById('selHexObjectives');
    this.#newGameBtn = document.getElementById('newGameBtn');
    this.#gameOverLabel = document.getElementById('gameOverLabel');
    this.#autoNewGameChk = document.getElementById('autoNewGame');
    this.#showHexCoordsChk = document.getElementById('showHexCoords');
    this.#victoryPointsList = document.getElementById('victoryPointsList');
    this.#scenarioOverviewHeading = document.getElementById('scenarioOverviewHeading');
    this.#scenarioOverviewDescription = document.getElementById('scenarioOverviewDescription');
    this.#scenarioVictoryHeading = document.getElementById('scenarioVictoryHeading');
    this.#scenarioVictoryDescription = document.getElementById('scenarioVictoryDescription');
    this.#reinforcementsMenu = new ReinforcementsMenu(this.#game);
    this.#gameLogMenu = new GameLogMenu(this.#game);
    this.#combatResultsTableMenu = new CombatResultsTableMenu(this.#game);
    this.#activeScenarioId = this.#game.getScenarioId?.() ?? null;
    this.#onNewGameRequested = onNewGameRequested;
    this.#service = service
      ?? battleHexesService
      ?? {
        listScenarios: async () => [],
        endMovement: async () => ({}),
        endTurn: async () => ({}),
      };
    this.#soundPlayer = soundPlayer ?? new SoundPlayer(this.#game);

    // Initialize checkbox state from URL param
    const params = new URLSearchParams(window.location.search);
    this.#autoNewGameChk.checked = params.get('autoNewGame') === '1';

    this.#newGameBtn.addEventListener('click', () => this.#handleNewGameRequest());
    this.#autoNewGameChk.addEventListener('change', () => {
      const params = new URLSearchParams(window.location.search);
      if (this.#autoNewGameChk.checked) {
        params.set('autoNewGame', '1');
      } else {
        params.delete('autoNewGame');
      }
      const qs = params.toString();
      const canReplace =
          window.location.protocol === 'http:' || window.location.protocol === 'https:';

      if (canReplace) {
        history.replaceState(null, '', qs ? `${location.pathname}?${qs}` : location.pathname);
      }
      
      if (this.#game.isGameOver()) {
        this.#showGameOver();
      }
    });

    const storedShowCoords = this.#getStoredShowHexCoords();
    this.#showHexCoordsChk.checked = storedShowCoords ?? true;
    this.#showHexCoordsChk.addEventListener('change', () => {
      const shouldShowCoords = this.#showHexCoordsChk.checked;
      this.#storeShowHexCoords(shouldShowCoords);
      eventBus.emit('hexCoordsVisibilityChanged', shouldShowCoords);
    });
    this.#storeShowHexCoords(this.#showHexCoordsChk.checked);
    eventBus.emit('hexCoordsVisibilityChanged', this.#showHexCoordsChk.checked);
    eventBus.on('defensiveFireResolved', (events) => {
      this.#soundPlayer.playDefensiveFireEvents(events);
    });

    this.#initPhasesInMenu();
    this.#initPhaseEndButton();
    this.#renderScenarioOverview();
    this.#loadScenarioDetails(this.#activeScenarioId);
    this.#setCurrentTurn();
    this.#updateCombatIndicator();
    this.updateMenu();
  }

  #renderScenarioOverview(scenario = null) {
    this.#scenario = scenario ?? null;
    if (!this.#scenarioOverviewHeading || !this.#scenarioVictoryHeading) {
      return;
    }

    const fallbackScenarioId = this.#activeScenarioId ?? this.#game.getScenarioId?.() ?? '';
    const scenarioHeading = scenario?.name || scenario?.id || fallbackScenarioId;
    this.#scenarioOverviewHeading.textContent = scenarioHeading || 'Scenario';

    if (this.#scenarioOverviewDescription) {
      this.#scenarioOverviewDescription.textContent = scenario?.description || '';
      this.#scenarioOverviewDescription.style.display = this.#scenarioOverviewDescription.textContent ? '' : 'none';
    }

    if (this.#scenarioVictoryDescription) {
      const victoryDescription = scenario?.victory?.description || '';
      this.#scenarioVictoryDescription.textContent = victoryDescription;
      this.#scenarioVictoryHeading.style.display = victoryDescription ? '' : 'none';
      this.#scenarioVictoryDescription.style.display = victoryDescription ? '' : 'none';
    }
  }

  #loadScenarioDetails(scenarioId) {
    const requestId = ++this.#scenarioDetailsRequestId;
    if (!scenarioId) {
      this.#renderScenarioOverview();
      return;
    }

    this.#service.listScenarios()
      .then((scenarios) => {
        if (requestId !== this.#scenarioDetailsRequestId) {
          return;
        }
        scenarios = Array.isArray(scenarios) ? scenarios : [];
        const scenario = scenarios.find((value) => value?.id === scenarioId);
        this.#renderScenarioOverview(scenario);
        const selectedHex = this.#game.getBoard().getSelectedHex();
        this.#selHexObjectivesDiv.innerHTML = this.#formatObjectives(selectedHex);
      })
      .catch((error) => {
        if (requestId !== this.#scenarioDetailsRequestId) {
          return;
        }
        console.warn('Failed to load scenario details for menu', error);
        this.#renderScenarioOverview();
      });
  }

  getShowHexCoordsPreference() {
    return this.#showHexCoordsChk.checked;
  }

  #initPhasesInMenu() {
    const phasesElem = document.getElementById('phasesList');

    for (let i = 0; i < this.#game.getPhases().length; i++) {
      const phaseElem = document.createElement('span');
      phaseElem.id = 'phasesList' + this.#game.getPhases()[i];
      
      if (this.#game.getPhases()[i] === this.#game.getCurrentPhase()) {
        phaseElem.classList.add('current-phase');
      }

      phaseElem.textContent = this.#game.getPhases()[i];

      phasesElem.appendChild(phaseElem);

      if (i < this.#game.getPhases().length - 1) {
        const arrow = document.createTextNode(' → ');
        phasesElem.appendChild(arrow);
      }
    }
  }

  #initPhaseEndButton() {
    const phase = this.#game.getCurrentPhase();
    document.getElementById('endPhaseBtn').textContent = phase ? `End ${phase}` : 'Game Complete';
  }

  updateMenu() {
    const selectedHex = this.#game.getBoard().getSelectedHex();

    if (!selectedHex) {
      this.#selHexContentsDiv.innerHTML = '';
      this.#selHexCoordDiv.innerHTML = '<em>No selection</em>';
      this.#selHexTerrainDiv.innerHTML = '';
      this.#selHexObjectivesDiv.innerHTML = '';
      this.#toggleSelectedHexHeadings(false);
    } else {
      this.#selHexCoordDiv.innerHTML = `Coords: (${selectedHex.row}, ${selectedHex.column})`;
      this.#selHexContentsDiv.innerHTML = this.#formatSelectedHexUnits(selectedHex);
      this.#toggleSelectedHexHeadings(true);
    }

    if (selectedHex) {
      const terrain = selectedHex.getTerrain();
      this.#selHexTerrainDiv.innerHTML = this.#formatSelectedHexTerrain(terrain);
      this.#selHexObjectivesDiv.innerHTML = this.#formatObjectives(selectedHex);
    }

    this.#updateCombatIndicator();
    this.#setCurrentTurn();
    this.#processGameStatus();
    this.#updateVictoryPoints();
    this.#updatePhasesStyling();
    this.#reinforcementsMenu.updateReinforcements();
    this.#gameLogMenu.update();
    this.#disableOrEnableActionButton();
  }

  #toggleSelectedHexHeadings(isVisible) {
    const displayValue = isVisible ? '' : 'none';
    if (this.#selHexUnitsHeading) {
      this.#selHexUnitsHeading.style.display = displayValue;
    }
    if (this.#selHexTerrainHeading) {
      this.#selHexTerrainHeading.style.display = displayValue;
    }
  }

  #formatSelectedHexUnits(selectedHex) {
    const units = selectedHex?.getUnits?.() ?? [];
    if (units.length === 0) {
      return '<em>None</em>';
    }

    return units
      .map((unit) => {
        const echelon = unit.getEchelon?.();
        const unitStrength = `${unit.getAttack()}-${unit.getDefense()}-${unit.getMovement()}`;
        const movesRemaining = unit.getMovesRemaining?.();
        const movesDisplay = Number.isFinite(movesRemaining) ? movesRemaining : 0;
        const color = getPlayerSwatchColor(unit.getOwningPlayer?.());
        const tooltipText = echelon
          ? `${echelon}, ${unitStrength}`
          : unitStrength;
        return `<div class="selected-unit-row"><span class="victory-swatch selected-unit-swatch" style="background-color: ${color};"></span><span class="selected-unit-label" title="${tooltipText}">${unit.getName()} <span class="selected-unit-moves">(moves ${movesDisplay})</span></span></div>`;
      })
      .join('');
  }

  #formatSelectedHexTerrain(terrain) {
    if (!terrain) {
      return '';
    }

    const moveCost = Number.isFinite(terrain.moveCost) && terrain.moveCost > 0
      ? terrain.moveCost
      : 1;
    const terrainName = terrain.name
      ? `${terrain.name.charAt(0).toUpperCase()}${terrain.name.slice(1)}`
      : 'Unknown';
    const combatOddsShift = Number.isFinite(terrain.combatOddsShift) ? terrain.combatOddsShift : 0;
    if (combatOddsShift === 0) {
      return `${terrainName} (move=${moveCost})`;
    }
    return `${terrainName} (move=${moveCost}, CRT=${combatOddsShift})`;
  }

  #formatObjectives(selectedHex) {
    if (!selectedHex?.hasObjectives?.() || selectedHex.getObjectives().length === 0) {
      return '';
    }

    return selectedHex.getObjectives()
      .map((objective) => {
        const label = `🚩 ${objective.displayName}`;
        if (this.#scenario?.victory?.method === 'objective_control') {
          return `${label} (1 VP at game end)`;
        }
        if (this.#scenario && objective.type === 'hold') {
          return `${label} (${objective.points} VP when held)`;
        }
        return label;
      })
      .join('<br/>');
  }

  #updateVictoryPoints() {
    const turnLabel = document.getElementById('victoryTurnLabel');
    if (turnLabel) {
      const turnNumber = this.#game.getTurnNumber?.() ?? 1;
      const turnLimit = this.#game.getTurnLimit?.();
      const limitedTurnNumber = Number.isInteger(turnLimit) && turnLimit > 0
        ? Math.min(turnNumber, turnLimit)
        : turnNumber;
      const turnLimitDisplay = Number.isInteger(turnLimit) && turnLimit > 0 ? turnLimit : '∞';
      turnLabel.textContent = `Turn ${limitedTurnNumber} / ${turnLimitDisplay}`;
    }

    if (!this.#victoryPointsList) {
      return;
    }

    this.#victoryPointsList.innerHTML = '';
    const players = this.#game.getPlayers()?.getAllPlayers?.() ?? [];
    const scores = this.#game.getScores?.() ?? {};
    const currentPlayerName = this.#game.getCurrentPlayer?.()?.getName?.();

    for (const player of players) {
      const row = document.createElement('div');
      row.classList.add('victory-row');

      const swatch = createPlayerSwatch(player);

      const name = document.createElement('span');
      const playerName = player.getName?.() ?? 'Unknown';
      name.classList.add('victory-name');
      name.textContent = playerName;

      const isCurrentPlayer = typeof currentPlayerName === 'string'
        && currentPlayerName === playerName;
      if (isCurrentPlayer) {
        row.classList.add('victory-row-current');
      }

      const turnBadge = isCurrentPlayer
        ? document.createElement('span')
        : null;
      if (turnBadge) {
        turnBadge.classList.add('victory-turn-badge');
        turnBadge.textContent = 'Turn';
      }

      const leader = document.createElement('span');
      leader.classList.add('victory-leader');

      const score = document.createElement('span');
      score.classList.add('victory-score');
      const value = scores[playerName];
      score.textContent = Number.isFinite(value) ? value : 0;

      row.append(swatch, name, ...(turnBadge ? [turnBadge] : []), leader, score);
      this.#victoryPointsList.appendChild(row);
    }
  }

  #updateCombatIndicator() {
    const combatElem = document.getElementById("phasesListCombat");

    const isCombatPhase = this.#game.getCurrentPhase()?.toLowerCase() === 'combat';
    const hasPendingCombat = this.#game.hasPendingCombat?.() ?? false;
    const hasEngagedUnits = this.#game.getBoard().hasCombat();
    if (isCombatPhase || hasPendingCombat || hasEngagedUnits) {
      combatElem.classList.remove("disabled-phase");
    } else {
      combatElem.classList.add("disabled-phase");
    }
  }

  async doEndPhase() {
    if (this.#game.isGameOver() || this.#commandInFlight
        || this.#game.getBoard().movementInProgress) {
      return;
    }
    this.#commandInFlight = true;
    this.#disableOrEnableActionButton();
    try {
      if (this.#isCombatPhase()) await this.#handleCombatPhase();
      else await this.#finishPhase();
    } catch (error) {
      if (!showPpoCheckpointError(error)) throw error;
    } finally {
      this.#commandInFlight = false;
      this.#disableOrEnableActionButton();
    }
  }

  #isCombatPhase() {
    return this.#game.getCurrentPhase().toLowerCase() === 'combat';
  }

  async #handleCombatPhase() {
    console.log('Resolving combat.');
    await this.#game.resolveCombat(this.#postCombat);
    this.updateMenu();
    eventBus.emit('redraw');
  }

  async #finishPhase() {
    console.log('Ending phase ' + this.#game.getCurrentPhase() + '.');

    const endTurnPayload = this.#game.getCurrentPhase().toLowerCase() === 'end turn'
      ? this.#game.getBoard().sparseBoard()
      : null;

    if (this.#game.getCurrentPhase().toLowerCase() === 'movement') {
      try {
        const responseData = await this.#service.endMovement(
          this.#game.getId(),
          this.#game.getBoard().sparseBoard(),
        );
        this.#applyGameStateResponse(responseData);
        this.updateMenu();
        eventBus.emit('redraw');
        this.#service.acknowledgeResponseApplication?.(this.#game.getId());
      } catch (err) {
        if (!showPpoCheckpointError(err)) console.error('Failed to update movement state', err);
      }
      return;
    }
    if (this.#game.getCurrentPhase().toLowerCase() === 'end turn') {
      eventBus.emit('redraw');
      try {
        const responseData = await this.#service.endTurn(
        this.#game.getId(),
        endTurnPayload,
        );
        this.#applyGameStateResponse(responseData);
        if (this.#game.getCurrentPhase() === 'End Turn') this.#game.endPhase();
        this.updateMenu();
        eventBus.emit('redraw');
        this.#service.acknowledgeResponseApplication?.(this.#game.getId());
        if (!this.#game.isGameOver()) this.#game.getCurrentPlayer().play(this.#game);
      } catch (err) {
        if (!showPpoCheckpointError(err)) console.error('Failed to update game state', err);
      }
    }
  }

  #disableOrEnableActionButton() {
    const endPhaseBtn = document.getElementById('endPhaseBtn');
    endPhaseBtn.disabled = this.#commandInFlight || this.#game.isGameOver()
      || this.#game.getBoard().movementInProgress
      || !this.#game.getCurrentPlayer().isHuman();
  }

  #getStoredShowHexCoords() {
    try {
      const storedValue = window.localStorage?.getItem(Menu.#SHOW_HEX_COORDS_STORAGE_KEY);
      if (storedValue === null || storedValue === undefined) {
        return null;
      }
      return storedValue === 'true';
    } catch (err) {
      console.warn('Failed to read showHexCoords preference from localStorage', err);
      return null;
    }
  }

  #storeShowHexCoords(shouldShow) {
    try {
      window.localStorage?.setItem(Menu.#SHOW_HEX_COORDS_STORAGE_KEY, shouldShow ? 'true' : 'false');
    } catch (err) {
      console.warn('Failed to persist showHexCoords preference to localStorage', err);
    }
  }

  #postCombat() {
    console.log('Combat phase is over.')
    // TODO: update the menu area of the UI to show the results of the combat
  }

  #applyGameStateResponse(responseData) {
    const safeUnits = responseData?.sparseBoard?.units
      ?? responseData?.game?.board?.units
      ?? responseData?.board?.units
      ?? responseData?.units
      ?? [];
    new BoardUpdater().updateBoard(this.#game.getBoard(), safeUnits, {
      defensiveFireEvents: responseData?.defensiveFireEvents ?? [],
    });

    this.#game.applyApiState(responseData);
  }

  #processGameStatus() {
    if (this.#game.isGameOver()) {
      this.#showGameOver();
    } else {
      this.#hideGameOver();
    }
  }

  #setCurrentTurn() {
    const player = this.#game.getCurrentPlayer();
    const phase = this.#game.getCurrentPhase();
    document.getElementById('currentTurnLabel').textContent = player?.getName() ?? '';
    document.getElementById('endPhaseBtn').textContent = phase
      ? `${phase.startsWith('End ') ? '' : 'End '}${phase}`
      : 'Game Complete';
  }

  #updatePhasesStyling() {
    for (let phase of this.#game.getPhases()) {
      const phaseElem = document.getElementById('phasesList' + phase);
      if (phase === this.#game.getCurrentPhase()) {
        phaseElem.classList.add('current-phase');
      } else {
        phaseElem.classList.remove('current-phase');
      }
    }
  }

  #showGameOver() {
    this.#gameOverLabel.style.display = 'block';
    if (this.#autoNewGameChk.checked) {
      this.#newGameBtn.style.display = 'none';
      this.#scheduleAutoNewGame();
    } else {
      eventBus.emit('gameOver', {
        gameId: this.#game.getId(),
        gameStatus: this.#game.getGameStatus?.() ?? null,
      });
      this.#newGameBtn.style.display = 'block';
    }
  }

  #hideGameOver() {
    this.#gameOverLabel.style.display = 'none';
    this.#newGameBtn.style.display = 'none';
  }

  setGame(game) {
    this.#game = game;
    this.#reinforcementsMenu.setGame(game);
    this.#gameLogMenu.setGame(game);
    this.#combatResultsTableMenu.setGame(game);
    this.#soundPlayer.setGame(this.#game);
    const scenarioId = this.#game.getScenarioId?.() ?? null;
    if (scenarioId !== this.#activeScenarioId) {
      this.#activeScenarioId = scenarioId;
      this.#renderScenarioOverview();
      this.#loadScenarioDetails(this.#activeScenarioId);
    }
    this.#autoReloadScheduled = false;
    this.#hideGameOver();
    this.updateMenu();
  }

  #handleNewGameRequest() {
    if (!this.#onNewGameRequested) {
      return;
    }

    this.#autoReloadScheduled = false;
    this.#newGameBtn.disabled = true;

    Promise.resolve(this.#onNewGameRequested())
      .catch((err) => {
        console.error('Failed to start new game', err);
        if (this.#autoNewGameChk.checked) {
          this.#scheduleAutoNewGame();
        }
      })
      .finally(() => {
        this.#newGameBtn.disabled = false;
      });
  }

  #scheduleAutoNewGame() {
    if (this.#autoReloadScheduled) {
      return;
    }

    this.#autoReloadScheduled = true;
    setTimeout(() => {
      this.#autoReloadScheduled = false;
      this.#handleNewGameRequest();
    }, 2000);
  }
}
