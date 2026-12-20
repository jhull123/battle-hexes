/**
 * @jest-environment jsdom
 */

import { jest } from '@jest/globals';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

jest.mock('p5', () => jest.fn());

const mockService = {
  listScenarios: jest.fn(),
  listPlayerTypes: jest.fn(),
  createGame: jest.fn(),
};

jest.mock('../../src/service/service-factory.js', () => ({
  battleHexesService: mockService,
}));

const flushPromises = () => new Promise((resolve) => setTimeout(resolve, 0));
const originalLocation = window.location;
const indexHtml = readFileSync(resolve(__dirname, '../../src/index.html'), 'utf8');

describe('title screen interactions', () => {
  beforeEach(() => {
    document.body.innerHTML = new DOMParser()
      .parseFromString(indexHtml, 'text/html').body.innerHTML;

    mockService.listScenarios.mockResolvedValue([{ id: 'elim_1', name: 'Scenario 1' }]);
    mockService.listPlayerTypes.mockResolvedValue([
      { id: 'human', name: 'Human' },
      { id: 'random', name: 'Random Player' },
      { id: 'q-learning', name: 'Q-Learning Player' },
      { id: 'scripted', name: 'Scripted Player' },
    ]);
  });

  afterEach(() => {
    jest.resetModules();
    jest.clearAllMocks();
    delete window.location;
    window.location = originalLocation;
  });

  test('sets independent Scripted epsilon values and sends them on creation', async () => {
    mockService.createGame.mockResolvedValue({ id: 'game-123' });
    delete window.location;
    window.location = {
      assign: jest.fn(),
      pathname: '/',
      search: '',
    };

    await import('../../src/title-screen.js');
    await flushPromises();

    document.getElementById('scenario-select').value = 'elim_1';
    const first = document.getElementById('player1-type');
    const second = document.getElementById('player2-type');
    expect([first.value, second.value]).toEqual(['human', 'q-learning']);
    const firstSlider = document.getElementById('player1-epsilon');
    const secondSlider = document.getElementById('player2-epsilon');
    const selectType = (select, type) => {
      select.value = type;
      select.dispatchEvent(new Event('change'));
    };
    const setSlider = (slider, value) => {
      slider.value = value;
      slider.dispatchEvent(new Event('input'));
    };

    expect(firstSlider.parentElement.hidden).toBe(true);
    expect(secondSlider.parentElement.hidden).toBe(true);
    selectType(first, 'scripted');
    expect(firstSlider.parentElement.hidden).toBe(false);
    expect(secondSlider.parentElement.hidden).toBe(true);
    selectType(second, 'scripted');
    expect(secondSlider.parentElement.hidden).toBe(false);
    for (const slider of [firstSlider, secondSlider]) {
      expect(slider.labels[0].textContent).toBe('ε (random move probability)');
      expect([slider.min, slider.max, slider.step, slider.value])
        .toEqual(['0', '1', '0.01', '0']);
      expect(slider.nextElementSibling.value).toBe('0');
    }
    setSlider(firstSlider, '0.37');
    expect(firstSlider.nextElementSibling.value).toBe('0.37');
    expect(secondSlider.nextElementSibling.value).toBe('0');
    setSlider(secondSlider, '0.82');
    expect(secondSlider.nextElementSibling.value).toBe('0.82');

    document.getElementById('enter-battle-button').click();
    await flushPromises();

    expect(mockService.createGame).toHaveBeenCalledWith({
      scenarioId: 'elim_1',
      playerTypes: ['scripted', 'scripted'],
      scriptedEpsilons: { 0: 0.37, 1: 0.82 },
    });
    expect(window.location.assign).toHaveBeenCalledWith('battle.html?gameId=game-123');
  });

  test('omits a seat’s epsilon when it switches away from Scripted', async () => {
    mockService.createGame.mockResolvedValue({ id: 'game-123' });
    delete window.location;
    window.location = { assign: jest.fn() };
    await import('../../src/title-screen.js');
    await flushPromises();

    const second = document.getElementById('player2-type');
    second.value = 'scripted';
    second.dispatchEvent(new Event('change'));
    const slider = document.getElementById('player2-epsilon');
    slider.value = '0.5';
    slider.dispatchEvent(new Event('input'));
    second.value = 'random';
    second.dispatchEvent(new Event('change'));
    expect(slider.parentElement.hidden).toBe(true);
    document.getElementById('player1-type').value = 'scripted';

    document.getElementById('enter-battle-button').click();
    await flushPromises();

    expect(mockService.createGame).toHaveBeenCalledWith({
      scenarioId: 'elim_1',
      playerTypes: ['scripted', 'random'],
      scriptedEpsilons: { 0: 0 },
    });
  });

  test('shows error message when game creation fails', async () => {
    mockService.createGame.mockRejectedValue(new Error('failed'));
    delete window.location;
    window.location = {
      assign: jest.fn(),
      pathname: '/',
      search: '',
    };

    await import('../../src/title-screen.js');
    await flushPromises();

    document.getElementById('scenario-select').value = 'elim_1';
    document.getElementById('player1-type').value = 'human';
    document.getElementById('player2-type').value = 'random';

    const button = document.getElementById('enter-battle-button');
    button.click();
    await flushPromises();

    expect(button.disabled).toBe(false);
    expect(button.textContent).toBe('Enter Battle');
    expect(mockService.createGame).toHaveBeenCalledWith({
      scenarioId: 'elim_1',
      playerTypes: ['human', 'random'],
    });
    expect(document.getElementById('player-type-status').textContent)
      .toBe('Failed to start game. Please try again.');
  });

  test('offers PPO only as Crossroads Player 2 against any ordinary player', async () => {
    mockService.listScenarios.mockResolvedValue([
      { id: 'elim_1', name: 'Scenario 1' },
      { id: 'elim_2', name: 'Scenario 2' },
      { id: 'd_day_crossroads', name: 'Crossroads on D-Day' },
    ]);
    mockService.listPlayerTypes.mockResolvedValue([
      { id: 'human', name: 'Human' },
      { id: 'random', name: 'Random Player' },
      { id: 'q-learning', name: 'Q-Learning Player' },
      { id: 'scripted', name: 'Scripted Player' },
      { id: 'ppo-crossroads-frozen', name: 'Trained Crossroads PPO' },
    ]);
    await import('../../src/title-screen.js');
    await flushPromises();
    const scenario = document.getElementById('scenario-select');
    const first = document.getElementById('player1-type');
    const second = document.getElementById('player2-type');
    const ordinaryTypes = ['human', 'random', 'q-learning', 'scripted'];
    const selectScenario = (id) => {
      scenario.value = id;
      scenario.dispatchEvent(new Event('change'));
    };

    first.value = 'scripted';
    second.value = 'scripted';
    selectScenario('elim_2');
    expect([first.value, second.value]).toEqual(['scripted', 'scripted']);
    selectScenario('d_day_crossroads');
    expect([...first.options].map((option) => option.value)).toEqual(ordinaryTypes);
    expect([...second.options].map((option) => option.value))
      .toEqual([...ordinaryTypes, 'ppo-crossroads-frozen']);
    expect([first.value, second.value]).toEqual(['scripted', 'scripted']);
    second.value = 'ppo-crossroads-frozen';
    second.dispatchEvent(new Event('change'));
    expect([...first.options].map((option) => option.value)).toEqual(ordinaryTypes);
    expect([first.value, second.value]).toEqual(['scripted', 'ppo-crossroads-frozen']);
    selectScenario('elim_1');
    expect([...first.options].map((option) => option.value)).toEqual(ordinaryTypes);
    expect([...second.options].map((option) => option.value)).toEqual(ordinaryTypes);
  });
});
