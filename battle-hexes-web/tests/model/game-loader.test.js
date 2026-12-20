/** @jest-environment jsdom */

jest.mock('../../src/model/game.js', () => ({
  Game: {
    fetchGameFromServer: jest.fn(),
    newGameFromServer: jest.fn(),
  },
}));

import { Game } from '../../src/model/game.js';
import {
  extractGameIdFromLocation,
  getLastLoadedConfig,
  loadGameData,
  rememberLoadedGameData,
  startNewGameWithLoadedConfig,
  updateUrlWithGameId,
} from '../../src/model/game-loader.js';

const flushPromises = () => new Promise((resolve) => process.nextTick(resolve));

describe('game loader helpers', () => {
  beforeEach(() => {
    Game.fetchGameFromServer.mockReset();
    Game.newGameFromServer.mockReset();
    history.replaceState(null, '', '/battle.html');
    rememberLoadedGameData({
      scenarioId: 'elim_1',
      playerTypeIds: ['human', 'random'],
    });
  });

  test('extracts game id from query string', () => {
    history.replaceState(null, '', '/battle.html?gameId=query-game');
    expect(extractGameIdFromLocation()).toBe('query-game');
  });

  test('returns null when no gameId query parameter is present', () => {
    history.replaceState(null, '', '/battle.html');
    expect(extractGameIdFromLocation()).toBeNull();
  });

  test('updateUrlWithGameId replaces path segment and query string', () => {
    history.replaceState(null, '', '/battle.html/old-game?foo=bar');
    const replaceSpy = jest.spyOn(history, 'replaceState').mockImplementation(() => {});

    updateUrlWithGameId('new-game');

    expect(replaceSpy).toHaveBeenCalled();
    const urlArg = replaceSpy.mock.calls[0][2];
    const updatedUrl = new URL(`http://localhost${urlArg}`);
    expect(updatedUrl.pathname).toBe('/battle.html/new-game');
    expect(updatedUrl.searchParams.get('foo')).toBe('bar');
    expect(updatedUrl.searchParams.get('gameId')).toBe('new-game');

    replaceSpy.mockRestore();
  });

  test('loadGameData fetches existing game and updates url', async () => {
    history.replaceState(null, '', '/battle.html?gameId=existing-game');
    Game.fetchGameFromServer.mockResolvedValue({
      id: 'fetched-game',
      playerTypeIds: ['human', 'q-learning'],
    });
    const replaceSpy = jest.spyOn(history, 'replaceState').mockImplementation(() => {});

    const gameData = await loadGameData();
    await flushPromises();

    expect(Game.fetchGameFromServer).toHaveBeenCalledWith('existing-game');
    expect(Game.newGameFromServer).not.toHaveBeenCalled();
    expect(gameData).toEqual({
      id: 'fetched-game',
      playerTypeIds: ['human', 'q-learning'],
    });

    const urlArg = replaceSpy.mock.calls[0][2];
    const updatedUrl = new URL(`http://localhost${urlArg}`);
    expect(updatedUrl.pathname).toBe('/battle.html');
    expect(updatedUrl.searchParams.get('gameId')).toBe('fetched-game');
    expect(getLastLoadedConfig()).toEqual({
      scenarioId: 'elim_1',
      playerTypes: ['human', 'q-learning'],
    });

    replaceSpy.mockRestore();
  });

  test('loadGameData creates new game when none provided', async () => {
    history.replaceState(null, '', '/battle.html');
    Game.newGameFromServer.mockResolvedValue({
      id: 'new-game',
      playerTypeIds: ['random', 'q-learning'],
    });
    const replaceSpy = jest.spyOn(history, 'replaceState').mockImplementation(() => {});

    const gameData = await loadGameData();
    await flushPromises();

    expect(Game.fetchGameFromServer).not.toHaveBeenCalled();
    expect(Game.newGameFromServer).toHaveBeenCalledTimes(1);
    expect(gameData).toEqual({
      id: 'new-game',
      playerTypeIds: ['random', 'q-learning'],
    });

    const urlArg = replaceSpy.mock.calls[0][2];
    const updatedUrl = new URL(`http://localhost${urlArg}`);
    expect(updatedUrl.pathname).toBe('/battle.html');
    expect(updatedUrl.searchParams.get('gameId')).toBe('new-game');
    expect(getLastLoadedConfig()).toEqual({
      scenarioId: 'elim_1',
      playerTypes: ['random', 'q-learning'],
    });

    replaceSpy.mockRestore();
  });

  test('successive new games keep both Scripted seat settings from the loaded game', async () => {
    history.replaceState(null, '', '/battle.html?gameId=finished&autoNewGame=1');
    const gameConfig = {
      scenarioId: 'elim_2',
      playerTypeIds: ['scripted', 'scripted'],
      scriptedEpsilons: { 0: 0.37, 1: 0.82 },
    };
    Game.fetchGameFromServer.mockResolvedValue({ ...gameConfig, id: 'finished' });
    Game.newGameFromServer
      .mockResolvedValueOnce({ ...gameConfig, id: 'rematch' })
      .mockResolvedValueOnce({ ...gameConfig, id: 'next-rematch' });

    await loadGameData();
    expect((await startNewGameWithLoadedConfig()).id).toBe('rematch');
    expect((await startNewGameWithLoadedConfig()).id).toBe('next-rematch');

    expect(Game.newGameFromServer.mock.calls).toEqual([
      [{ scenarioId: 'elim_2', playerTypes: ['scripted', 'scripted'],
        scriptedEpsilons: { 0: 0.37, 1: 0.82 } }],
      [{ scenarioId: 'elim_2', playerTypes: ['scripted', 'scripted'],
        scriptedEpsilons: { 0: 0.37, 1: 0.82 } }],
    ]);
    expect(window.location.search).toBe('?gameId=next-rematch&autoNewGame=1');
  });

  test('rememberLoadedGameData prefers explicit playerTypeIds arrays', () => {
    rememberLoadedGameData({
      scenarioId: 'elim_2',
      playerTypeIds: ['human', 'q-learning'],
    });

    expect(getLastLoadedConfig()).toEqual({
      scenarioId: 'elim_2',
      playerTypes: ['human', 'q-learning'],
    });
  });

  test('rememberLoadedGameData derives type ids from players when available', () => {
    rememberLoadedGameData({
      scenarioId: 'elim_3',
      players: [
        { typeId: 'human' },
        { metadata: { typeId: 'random' } },
      ],
    });

    expect(getLastLoadedConfig()).toEqual({
      scenarioId: 'elim_3',
      playerTypes: ['human', 'random'],
    });
  });

  test('getLastLoadedConfig returns a clone to avoid accidental mutation', () => {
    const config = getLastLoadedConfig();
    config.playerTypes.push('extra');

    expect(getLastLoadedConfig()).toEqual({
      scenarioId: 'elim_1',
      playerTypes: ['human', 'random'],
    });
  });
});
