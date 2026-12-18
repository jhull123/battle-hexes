import { Hex } from './hex.js';
import { MovementAnimator } from '../animation/movement-animator.js';
import { eventBus } from '../event-bus.js';

export class Board {
  #hexMap;
  #selectedHex;
  #hoverHex;
  #units;
  #roads;
  #players;
  #animator;
  #rows;
  #columns;
  #stackingLimit = null;
  #movementHandler;
  #liveOrderHandler;
  #movementInProgress = false;
  #gameplayBlockedProvider = () => false;

  constructor(rows, columns) {
    this.#hexMap = new Map();
    this.#rows = rows;
    this.#columns = columns;
    this.#units = new Set();
    this.#roads = new Array();
    this.#animator = new MovementAnimator(this);

    for (let row = 0; row < rows; row++) {
      for (let column = 0; column < columns; column++) {
        this.#hexMap.set(`${row},${column}`, new Hex(row, column));
      }
    }
  }

  set players(players) {
    this.#players = players;
  }

  setPlayers(players) {
    this.players = players;
  }

  getPlayers() {
    return this.#players;
  }

  addUnit(unit, row, column) {
    this.#units.add(unit);
    if (row !== undefined && column !== undefined) {
      const targetHex = this.getHex(row, column);
      targetHex.addUnit(unit);
      unit.setContainingHex(targetHex);
    }
  }

  removeUnit(unit) {
    const hex = unit.getContainingHex();
    if (hex) {
      hex.removeUnit(unit);
    }
    this.#units.delete(unit);
    unit.setContainingHex(null);
  }

  get units() {
    return this.#units;
  }

  getUnits() {
    return this.units;
  }

  get animator() {
    return this.#animator;
  }

  getAnimator() {
    return this.animator;
  }

  get rows() {
    return this.#rows;
  }

  getRows() {
    return this.rows;
  }

  set movementHandler(handler) {
    this.#movementHandler = handler;
  }

  set liveOrderHandler(handler) {
    this.#liveOrderHandler = handler;
  }

  get movementInProgress() {
    return this.#movementInProgress;
  }

  setMovementHandler(handler) {
    this.movementHandler = handler;
  }

  setGameplayBlockedProvider(provider) {
    this.#gameplayBlockedProvider = provider;
  }

  get columns() {
    return this.#columns;
  }

  getColumns() {
    return this.columns;
  }

  get stackingLimit() {
    return this.#stackingLimit;
  }

  set stackingLimit(stackingLimit) {
    this.#stackingLimit = Number.isInteger(stackingLimit) && stackingLimit > 0
      ? stackingLimit
      : null;
  }

  getHex(row, column) {
    return this.#hexMap.get(`${row},${column}`);
  }

  getHexStrCoord(strCoord) {
    return this.#hexMap.get(strCoord);
  }

  getAllHexes() {
    return this.#hexMap.values();
  }

  selectHex(hexToSelect) {
    if (this.#movementInProgress || this.#gameplayBlockedProvider()) return;
    if (this.#liveOrderHandler && this.isOwnHexSelected() && hexToSelect
        && !this.isOppositionHex(hexToSelect)) {
      const unit = this.#selectedHex.getUnits().find((candidate) => candidate.isMovable());
      if (unit) {
        this.#submitLiveOrder(unit, hexToSelect);
        return this.#selectedHex;
      }
    }
    if (hexToSelect === this.#selectedHex) return;
    
    const oldSelection = this.#selectedHex;

    if (!oldSelection) {
      // nothing
    } else if (this.isOppositionHex(oldSelection)) {
      oldSelection.setSelected(false);
    } else if (!oldSelection.isEmpty() && oldSelection.isAdjacent(hexToSelect)
        && oldSelection.getUnits()[0].isMovable()
        && this.canUnitLegallyEnterHex(oldSelection.getUnits()[0], hexToSelect)) {
      const units = oldSelection.getUnits();
      console.log(`Moving unit ${units[0]}.`);
      const path = [oldSelection, hexToSelect];
      this.#resolveMovement(units[0], path);
      oldSelection.setSelected(false);
      hexToSelect.setSelected(true);
      this.updateHoverHex(undefined);
    } else {
      oldSelection.setSelected(false);
    }

    this.#selectedHex = hexToSelect;
    if (hexToSelect) this.#selectedHex.setSelected(true);
    
    return oldSelection;
  }

  async #submitLiveOrder(unit, destination) {
    this.#movementInProgress = true;
    eventBus.emit('menuUpdate');
    try {
      await this.#liveOrderHandler(unit, destination);
      this.#selectedHex.setSelected(false);
      this.#selectedHex = undefined;
      this.updateHoverHex(undefined);
    } catch (error) {
      console.error('Failed to resolve movement.', error);
    } finally {
      this.#movementInProgress = false;
      eventBus.emit('menuUpdate');
      eventBus.emit('redraw');
    }
  }

  async #resolveMovement(unit, path) {
    this.#movementInProgress = true;
    const movementSnapshot = unit.createMovementSnapshot();

    try {
      await this.#animator.animate(unit, path, true);
      if (this.#movementHandler) {
        await this.#movementHandler({ unit, path });
      }
    } catch (error) {
      this.#rollbackMovement(unit, path, movementSnapshot);
      console.error('Failed to resolve movement.', error);
    } finally {
      this.#movementInProgress = false;
      eventBus.emit('menuUpdate');
    }
  }

  #rollbackMovement(unit, path, movementSnapshot) {
    const startingHex = path[0];
    const endingHex = path[path.length - 1];
    const currentHex = unit.getContainingHex();

    this.updateUnitPosition(unit, currentHex, startingHex);
    unit.restoreMovementSnapshot(movementSnapshot);
    this.refreshCombat();

    if (this.#selectedHex === endingHex) {
      endingHex?.setSelected(false);
      this.#selectedHex = startingHex;
      startingHex?.setSelected(true);
    }

    this.updateHoverHex(undefined);
    eventBus.emit('redraw');
  }

  moveUnit(unit, oldHex, newHex) {
    if (!unit.canEnterHex(newHex)) {
      throw new Error('Unit does not have enough movement points to enter destination hex.');
    }

    unit.move(newHex, this.getAdjacentHexes(newHex));
    oldHex.removeUnit(unit);
    newHex.addUnit(unit);
  }

  updateUnitPosition(unit, oldHex, newHex) {
    if (oldHex === newHex) {
      return;
    }
    if (oldHex !== undefined && oldHex !== null) {
      oldHex.removeUnit(unit);
    }
    if (newHex !== undefined && newHex !== null) {
      newHex.addUnit(unit);
    }
    unit.setContainingHex(newHex);
  }

  hasSelection() {
    return this.#selectedHex !== undefined;
  }

  // A legal entry requires sufficient movement, no enemy occupants, and staying within the optional friendly stacking cap.
  canUnitLegallyEnterHex(unit, destinationHex) {
    if (!unit.canEnterHex(destinationHex)) {
      return false;
    }

    const destinationUnits = destinationHex.getUnits();
    if (destinationUnits.length > 0 && destinationUnits[0].getOwningPlayer() !== unit.getOwningPlayer()) {
      return false;
    }

    if (this.stackingLimit === null) {
      return true;
    }

    const friendlyUnitsInDestination = destinationUnits.filter(
      (destinationUnit) => destinationUnit.getOwningPlayer() === unit.getOwningPlayer(),
    ).length;

    return friendlyUnitsInDestination + 1 <= this.stackingLimit;
  }

  updateHoverHex(hoverHex) {
    const oldHover = this.#hoverHex;
    this.#hoverHex = hoverHex;

    if (oldHover === this.#hoverHex) {
      return oldHover;
    }

    if (!this.#gameplayBlockedProvider() && this.#hoverHex && this.hasSelection() && !this.#selectedHex.isEmpty()
        && !this.#selectedHex.hasUnitMoves() 
        && this.#hoverHex.isAdjacent(this.#selectedHex)
        && this.isOwnHexSelected()
        && this.canUnitLegallyEnterHex(this.#selectedHex.getUnits()[0], this.#hoverHex)) {
      console.log(`We have a move hover hex! ${this.#hoverHex}`);
      this.#hoverHex.setMoveHoverFromHex(this.selectedHex);
    }

    if (oldHover) {
      oldHover.setMoveHoverFromHex(undefined);
    }

    return oldHover;
  }

  setHoverHex(hoverHex) {
    return this.updateHoverHex(hoverHex);
  }

  getHexAndAdjacent(aHex) {
    if (aHex === undefined || aHex === null) {
      return new Set();
    }

    const hexSet = this.getAdjacentHexes(aHex);
    hexSet.add(aHex);
    return hexSet;
  }

  getAdjacentHexes(aHex) {
    const hexSet = new Set();

    for (let hexCoords of aHex.getAdjacentHexCoords()) {
      let aHex = this.getHexStrCoord(hexCoords);
      if (aHex) {
        hexSet.add(aHex);
      }
    }

    if (null in hexSet) {
      throw new Error(`Null in hexSet! ${hexSet}`);
    } else {
      // console.log('HexSet: ', hexSet);
    }

    return hexSet;
  }

  getHexNeighborhoods(someHexes) {
    let allTheHexes = new Set();
  
    for (let targetHex of someHexes) {
      this.getHexAndAdjacent(targetHex).forEach(neighborHex => allTheHexes.add(neighborHex));
    }

    if (null in allTheHexes) {
      throw new Error(`Null in allTheHexes! ${allTheHexes}`);
    }
    return allTheHexes;
  }

  get selectedHex() {
    return this.#selectedHex;
  }

  getSelectedHex() {
    return this.selectedHex;
  }

  resetMovesRemaining(player = null) {
    for (let unit of this.#units) {
      if (!player || unit.isOwnedBy(player)) {
        unit.resetMovesRemaining();
      }
    }
  }

  resetDefensiveFire(player = null) {
    console.log("Resetting defensive fire for " + player.getName());
    for (let unit of this.#units) {
      if (!player || unit.isOwnedBy(player)) {
        unit.resetDefensiveFire();
      }
    }
  }

  isOwnHexSelected() {
    if (!this.#selectedHex) {
      return false;
    }
    const selectedUnits = this.#selectedHex.getUnits();
    return selectedUnits && selectedUnits.length > 0 && selectedUnits[0].getOwningPlayer() === this.#players.getCurrentPlayer();
  }

  isOppositionHex(aHex) {
    if (aHex.getUnits().length == 0) {
      return false;
    }
    return aHex.getUnits()[0].getOwningPlayer() !== this.#players.getCurrentPlayer();
  }

  hasCombat() {
    for (let hex of this.getAllHexes()) {
      if (hex.hasCombat()) {
        return true;
      }
    }
    return false;
  }

  getOccupiedHexes() {
    const occupiedHexes = new Set();
    for (let unit of this.units) {
      occupiedHexes.add(unit.getContainingHex());
    }
    return occupiedHexes;
  }

  refreshCombat() {
    for (let unit of this.units) {
      unit.resetCombat();
    }

    for (let unit of this.units) {
      const hex = unit.getContainingHex();
      if (hex) {
        unit.updateCombatOpponents(this.getAdjacentHexes(hex));
      }
    }
  }

  addRoad(road) {
    this.#roads.push(road);
    console.log("There are " + this.#roads.length + " roads.");
  }

  get roads() {
    return [...this.#roads];
  }

  getRoads() {
    return this.roads;
  }

  sparseBoard() {
    const sparseUnits = [];
    for (let unit of this.units) {
      let unitHex = unit.getContainingHex();
      sparseUnits.push({
        id: unit.getId(),
        row: unitHex.getRow(),
        column: unitHex.getColumn(),
        defensiveFireAvailable: unit.hasDefensiveFire(),
      })
    }
    return {
      units: sparseUnits
    };
  }
}
