import p5 from 'p5';
import { eventBus } from './event-bus.js';
import { Game } from './model/game.js';
import { HexDrawer } from './drawer/hex-drawer.js';
import { UnitDrawer } from './drawer/unit-drawer.js';
import { SelectionDrawer } from './drawer/selection-drawer.js';
import { MoveSelectionDrawer } from './drawer/selection-drawer.js';
import { CombatSelectionDrawer } from './drawer/selection-drawer.js';
import { MoveArrowDrawer } from './drawer/move-arrow-drawer.js';
import { RoadDrawer } from './drawer/road-drawer.js';
import { TerrainOverlayDrawer } from './drawer/terrain-overlay-drawer.js';
import { Menu } from './menu.js';
import { GameOverDialog } from './gameoverdialog.js';
import { getCanvasDimensions } from './drawer/canvas-dimensions.js';
import './styles/menu.css';
import './styles/gameoverdialog.css';
import { GameCreator } from './model/game-creator.js';
import { battleHexesService } from './service/service-factory.js';
import { animateLiveOrder, applyMovementResponse } from './model/movement-response-handler.js';
import { showPpoCheckpointError } from './ppo-checkpoint-error.js';
import {
  getLastLoadedConfig,
  loadGameData,
  rememberLoadedGameData,
  updateUrlWithGameId,
} from './model/game-loader.js';

let gameData;
try {
  gameData = await loadGameData();
} catch (error) {
  if (!showPpoCheckpointError(error)) throw error;
  console.error('Saved PPO game cannot be loaded', error);
}

if (gameData) new p5((p) => {
  const hexRadius = 42;
  const hexHeight = Math.sqrt(3) * hexRadius;
  const hexDiameter = hexRadius * 2;
  const menuWidth = 300;
  const canvasMargin = 20;
  
  let game = new GameCreator().createGame(gameData);
  const logLoadedScenario = (gameDataPayload, gameInstance) => {
    const scenarioName = gameDataPayload.scenarioName;
    const scenarioId = gameDataPayload.scenarioId;
    console.log(
      `Scenario loaded: name=${scenarioName}, id=${scenarioId}, stackingLimit=${gameInstance.getBoard().stackingLimit}`,
    );
  };
  logLoadedScenario(gameData, game);
  let menu;

  const configureMovementHandling = () => {
    if (game.ppoTurn) {
      const board = game.getBoard();
      board.liveOrderHandler = async (unit, destination) => {
        const request = board.sparseBoard();
        const orderedUnit = request.units.find(({ id }) => id === unit.getId());
        orderedUnit.row = destination.getRow();
        orderedUnit.column = destination.getColumn();
        request.orderedUnitId = orderedUnit.id;
        try {
          const response = await battleHexesService.resolveHumanMove(game.getId(), request);
          await animateLiveOrder(board, unit, response.plans[0]);
          applyMovementResponse(board, response);
          game.applyApiState(response);
          battleHexesService.acknowledgeResponseApplication(game.getId());
        } catch (error) {
          showPpoCheckpointError(error);
          throw error;
        }
      };
      return;
    }
    game.getBoard().movementHandler = async () => {
      const movementResponse = await battleHexesService.resolveHumanMove(
        game.getId(),
        game.getBoard().sparseBoard(),
      );

      applyMovementResponse(game.getBoard(), movementResponse);
      game.applyApiState(movementResponse);
      battleHexesService.acknowledgeResponseApplication?.(game.getId());
    };
  };
  configureMovementHandling();

  const createNewGameAndLoad = async () => {
    const cachedConfig = getLastLoadedConfig();
    const scenarioId = game.getScenarioId() ?? cachedConfig.scenarioId;
    const playerTypes = game.getPlayerTypeIds() ?? cachedConfig.playerTypes;
    const newGameData = await Game.newGameFromServer({
      scenarioId,
      playerTypes,
    });
    updateUrlWithGameId(newGameData.id);
    rememberLoadedGameData(newGameData);
    game = new GameCreator().createGame(newGameData);
    logLoadedScenario(newGameData, game);
    configureMovementHandling();
    menu.setGame(game);
    p.resizeCanvas(getCanvasWidth(), getCanvasHeight());

    if (!game.isGameOver() && !game.getCurrentPlayer().isHuman()) {
      game.getCurrentPlayer().play(game);
    }

    hexDrawWithCoords.setShowHexCoords(menu.getShowHexCoordsPreference());
    eventBus.emit('menuUpdate');
    eventBus.emit('redraw');
  };

  new GameOverDialog({ onNewGameRequested: createNewGameAndLoad });
  menu = new Menu(game, { onNewGameRequested: createNewGameAndLoad, service: battleHexesService });
  battleHexesService.setReconciliationHandler?.(async (authoritativeGameData) => {
    if (authoritativeGameData.id !== game.getId()) return;
    updateUrlWithGameId(authoritativeGameData.id);
    rememberLoadedGameData(authoritativeGameData);
    game = new GameCreator().createGame(authoritativeGameData);
    configureMovementHandling();
    menu.setGame(game);
    eventBus.emit('menuUpdate');
    eventBus.emit('redraw');
  });

  if (!game.isGameOver() && !game.getCurrentPlayer().isHuman()) {
    game.getCurrentPlayer().play(game);
  }

  const hexDrawWithCoords = new HexDrawer(p, hexRadius);
  hexDrawWithCoords.setShowHexCoords(menu.getShowHexCoordsPreference());
  const hexDraw = new HexDrawer(p, hexRadius);
  const roadDraw = new RoadDrawer(p, hexDraw, () => game.getBoard().roads);
  const terrainOverlayDraw = new TerrainOverlayDrawer(p, hexDraw);
  
  const unitDraw = new UnitDrawer(p, hexDraw);
  const combatSelectionDraw = new CombatSelectionDrawer(new HexDrawer(p, hexRadius));
  const selectionDraw = new SelectionDrawer(hexDraw);
  const moveSelectionDraw = new MoveSelectionDrawer(hexDraw);
  const moveArrowDraw = new MoveArrowDrawer(p, hexDraw);
  const drawers = [
    hexDrawWithCoords,
    terrainOverlayDraw,
    roadDraw,
    combatSelectionDraw,
    selectionDraw,
    moveSelectionDraw,
    unitDraw,
    moveArrowDraw,
  ];

  eventBus.on('hexCoordsVisibilityChanged', (shouldShow) => {
    hexDrawWithCoords.setShowHexCoords(shouldShow);
    p.draw();
  });

  let canvas;

  p.setup = function() {
    console.log("Let's set it up!");
    document.getElementById('endPhaseBtn').addEventListener('click', menu.doEndPhase.bind(menu));
    canvas = p.createCanvas(getCanvasWidth(), getCanvasHeight());
    canvas.parent('canvas-container');
    p.noLoop();

    eventBus.on('redraw', () => {
      console.log('Redrawing board.');
      p.draw();
    });
    eventBus.on('menuUpdate', () => {
      menu.updateMenu();
    });
  };

  p.draw = function() {
    // console.log("I'm starting to draw!");
    p.background(90);
  
    for (let drawer of drawers) {
      if (typeof drawer.drawAll === 'function') {
        drawer.drawAll();
        continue;
      }

      for (let currentHex of game.getBoard().getAllHexes()) {
        drawer.draw(currentHex);
      }
    }  
  };

  p.windowResized = function() {
    p.resizeCanvas(getCanvasWidth(), getCanvasHeight());
  }

  p.mousePressed = function() {
    const canvasBounds = canvas.elt.getBoundingClientRect();
    if (p.mouseX > canvasBounds.right - 10) {
      // non-canvas click
      return;
    }

    let clickedHexPos = pixelToHex(p.mouseX, p.mouseY);
    console.log("Clicked on hex:", clickedHexPos.row, clickedHexPos.col);

    let clickedHex = game.getBoard().getHex(clickedHexPos.row, clickedHexPos.col);
    let prevSelectedHex = game.getBoard().selectHex(clickedHex);

    drawHexNeighborhood([prevSelectedHex, clickedHex]);

    menu.updateMenu();
  }

  p.mouseMoved = function() {
    let mouseHexPos = pixelToHex(p.mouseX, p.mouseY);
    let hoverHex = game.getBoard().getHex(mouseHexPos.row, mouseHexPos.col);
    let oldHover = game.getBoard().updateHoverHex(hoverHex);

    if (oldHover === hoverHex) {
      return;
    }

    drawHexNeighborhood([oldHover, hoverHex, game.getBoard().selectedHex]);
  }

  function getCanvasDimensionsForBoard() {
    return getCanvasDimensions({
      columns: game.getBoard().columns,
      rows: game.getBoard().rows,
      hexRadius,
      windowWidth: p.windowWidth,
      menuWidth,
      canvasMargin,
    });
  }

  function getCanvasWidth() {
    return getCanvasDimensionsForBoard().width;
  }

  function getCanvasHeight() {
    return getCanvasDimensionsForBoard().height;
  }

  function drawHexNeighborhood(someHexes) {
    someHexes;
    p.draw();
    /* keep for reference
    const hexesToDraw = game.getBoard().getHexNeighborhoods(someHexes);
    game.getBoard().getOccupiedHexes().forEach(hex => hexesToDraw.add(hex));

    for (let drawer of drawers) {
      for (let hexToDraw of hexesToDraw) {
        drawer.draw(hexToDraw);
      }
    }
    */
  }

  function pixelToHex(x, y) {
    let col = Math.floor(x / (hexDiameter - (hexRadius / 2)));
    let row;

    if (col % 2 === 0) {
      row = Math.floor(y / hexHeight)
    } else {
      row = Math.floor((y - hexHeight / 2) / hexHeight)
    }

    return { row: row, col: col }; 
  }
});
