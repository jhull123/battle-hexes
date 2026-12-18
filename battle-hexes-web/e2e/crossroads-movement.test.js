import { test, expect } from '@playwright/test';

test.skip(!process.env.BATTLE_HEXES_E2E_LIVE_URL, 'Requires the backend-connected web build');
test.use({ viewport: { width: 1650, height: 1500 } });

async function clickHex(page, [row, column]) {
  const radius = 42;
  const height = Math.sqrt(3) * radius;
  await page.locator('canvas').click({
    position: {
      x: radius + column * radius * 1.5,
      y: (row + 0.5 + (column % 2) / 2) * height,
    },
  });
  await expect(page.locator('#selHexCoord')).toHaveText(`Coords: (${row}, ${column})`);
}

function isCommand(request, command) {
  return request.method() === 'POST' && new URL(request.url()).pathname.endsWith(`/${command}`);
}

async function moveOneHex(page, unitId, origin, destination) {
  const received = page.waitForResponse((response) => isCommand(response.request(), 'move'));
  await clickHex(page, destination);
  const response = await received;
  expect(response.ok()).toBe(true);
  const result = await response.json();
  expect(result.plans).toEqual([{
    unitId,
    path: [origin, destination].map(([row, column]) => ({ row, column })),
  }]);
  expect(result.game).not.toHaveProperty('humanPendingUnitIds');
  await expect(page.getByRole('button', { name: 'End Movement' })).toBeEnabled();
  return result;
}

test('Airborne steps resolve immediately and PPO gets one order per unit', async ({ page }) => {
  const moves = [];
  const ppoOrders = [];
  page.on('request', (request) => {
    if (isCommand(request, 'move')) moves.push(request);
  });
  page.on('response', (response) => {
    if (isCommand(response.request(), 'ppo/order')) ppoOrders.push(response);
  });

  await page.goto('/');
  await page.locator('#scenario-select').selectOption('d_day_crossroads');
  await page.locator('#player2-type').selectOption('ppo-crossroads-frozen');
  await page.getByRole('button', { name: 'Enter Battle' }).click();
  await expect(page).toHaveURL(/battle\.html\?gameId=/, { timeout: 25_000 });
  await expect(page.getByRole('button', { name: 'End Movement' })).toBeEnabled();

  const unitId = 'Airborne Inf. A';
  const route = [[12, 11], [11, 11], [11, 10], [10, 10], [9, 10], [8, 10]];
  await clickHex(page, route[0]);
  for (let index = 1; index < route.length; index++) {
    const result = await moveOneHex(page, unitId, route[index - 1], route[index]);
    const unit = result.game.board.units.find(({ id }) => id === unitId);
    expect(unit.movementPointsRemaining).toBe(5 - index);
    expect(moves).toHaveLength(index);
  }

  await page.getByRole('button', { name: 'End Movement' }).click();
  await page.getByRole('button', { name: 'End Turn', exact: true }).click();
  await expect(page.getByRole('button', { name: 'End Movement' })).toBeEnabled();
  expect(ppoOrders).toHaveLength(3);
  const orders = await Promise.all(ppoOrders.map((response) => response.json()));
  const orderedUnits = orders.map(({ plan }) => plan.unitId);
  expect(new Set(orderedUnits).size).toBe(orderedUnits.length);
  expect(orders.at(-1).ppoTurn.pendingUnitIds).toEqual([]);

  // First step of Airborne's next turn enters the Feldwache's defensive fire.
  await clickHex(page, route.at(-1));
  const stopped = await moveOneHex(page, unitId, route.at(-1), [7, 10]);
  expect(stopped.defensiveFireEvents).toEqual(expect.arrayContaining([
    expect.objectContaining({ targetUnitId: unitId }),
  ]));
  const survivor = stopped.game.board.units.find(({ id }) => id === unitId);
  if (survivor) {
    expect(survivor.movementPointsRemaining).toBe(0);
    await clickHex(page, [survivor.row, survivor.column]);
    await expect(page.locator('#selHexContents')).toContainText('(moves 0)');
    await clickHex(page, [survivor.row, survivor.column + 1]);
  }
  expect(moves).toHaveLength(route.length);
});

test('ordinary Crossroads still resolves a human move', async ({ page }) => {
  await page.goto('/');
  await page.locator('#scenario-select').selectOption('d_day_crossroads');
  await page.locator('#player2-type').selectOption('random');
  await page.getByRole('button', { name: 'Enter Battle' }).click();
  await expect(page.getByRole('button', { name: 'End Movement' })).toBeEnabled();

  const start = [12, 11];
  await clickHex(page, start);
  const result = await moveOneHex(page, 'Airborne Inf. A', start, [11, 11]);
  expect(result.game.playerTypeIds).toEqual(['human', 'random']);
  expect(result.game).not.toHaveProperty('ppoTurn');
});
