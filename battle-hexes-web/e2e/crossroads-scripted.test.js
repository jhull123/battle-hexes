import { test, expect } from '@playwright/test';

test.skip(!process.env.BATTLE_HEXES_E2E_LIVE_URL, 'Requires the backend-connected web build');

test('Scripted and PPO resume a committed turn and play to completion unattended', async ({ page, request }) => {
  test.setTimeout(150_000);
  const commands = [];
  const commandUrls = /\/games\/[^/]+\/(movement|combat|end-turn|ppo\/order)$/;
  let pauseAfterBatch;
  const committedBatch = new Promise((resolve) => { pauseAfterBatch = resolve; });

  async function recordCommand(route, pause = false) {
    if (route.request().method() !== 'POST') return route.continue();
    const response = await route.fetch();
    const command = new URL(route.request().url()).pathname.match(commandUrls)[1];
    const body = await response.json();
    const game = body.game ?? body;
    commands.push({ command, status: response.status(), version: body.gameVersion, game });
    if (pause && command === 'movement' && game.turnNumber === 2) {
      const gameUrl = route.request().url().replace(/\/movement$/, '');
      pauseAfterBatch({ gameUrl, game });
      // Reload after the server commits but before the page sees the reply.
      return;
    }
    await route.fulfill({ response });
  }

  await page.route(commandUrls, (route) => recordCommand(route, true));
  await page.goto('/');
  await page.locator('#scenario-select').selectOption('d_day_crossroads');
  await page.locator('#player1-type').selectOption('scripted');
  await page.locator('#player2-type').selectOption('ppo-crossroads-frozen');
  await expect(page.locator('#player1-type')).toHaveValue('scripted');
  await page.getByRole('button', { name: 'Enter Battle' }).click();
  await expect(page).toHaveURL(/battle\.html\?gameId=/, { timeout: 25_000 });

  const { gameUrl, game: beforeReload } = await committedBatch;
  expect(beforeReload.playerTypeIds).toEqual(['scripted', 'ppo-crossroads-frozen']);
  expect(beforeReload.currentPhase).not.toBe('movement');
  expect(commands.filter(({ command }) => command === 'ppo/order').length).toBeGreaterThan(0);

  const restore = page.waitForResponse((response) =>
    response.url() === gameUrl && response.request().method() === 'GET');
  await page.reload();
  expect(await (await restore).json()).toEqual(beforeReload);
  await expect(page.locator('#gameOverDialog')).toBeVisible({ timeout: 120_000 });

  const final = await (await request.get(gameUrl)).json();
  expect(final.gameStatus.state).toBe('completed');
  await expect(page.locator('#gameOverDialogMessage')).toContainText(final.gameStatus.message);
  expect(commands.every(({ status }) => status === 200)).toBe(true);
  expect(commands.map(({ version }) => version))
    .toEqual(Array.from({ length: final.gameVersion - 1 }, (_, index) => index + 2));
  expect(commands.filter(({ command }) => command === 'movement').map(({ game }) => game.turnNumber))
    .toEqual(Array.from({ length: final.turnNumber }, (_, index) => index + 1));
  for (const [index, { command, game }] of commands.entries()) {
    if (command === 'movement' && game.turnNumber > 1) {
      expect(commands[index - 1]).toMatchObject({
        command: 'ppo/order', game: { activePlayer: 'Player 1', turnNumber: game.turnNumber },
      });
    }
  }
  const lastCommand = commands.at(-1).command;
  const handoffCount = ['ppo/order', 'end-turn'].includes(lastCommand)
    ? final.turnNumber : final.turnNumber - 1;
  expect(commands.filter(({ command }) => command === 'end-turn').map(({ game }) => game.turnNumber))
    .toEqual(Array.from({ length: handoffCount }, (_, index) => index + 1));
  console.log(`Crossroads completed on turn ${final.turnNumber}: ${JSON.stringify(final.scores)}, ${final.gameStatus.reason}`);
});

test('Scripted Airborne continues after its movement command loses a version race', async ({ page }) => {
  let movementRequests = 0;
  await page.route(/\/games\/[^/]+\/movement$/, async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    movementRequests++;
    if (movementRequests !== 1) return route.continue();

    const committed = await route.fetch({
      headers: { ...route.request().headers(), 'idempotency-key': crypto.randomUUID() },
    });
    expect(committed.ok()).toBe(true);
    expect((await committed.json()).game.gameVersion).toBe(2);

    const stale = await route.fetch();
    expect(stale.status()).toBe(409);
    expect((await stale.json()).code).toBe('gameVersionConflict');
    await route.fulfill({ response: stale });
  });

  await page.goto('/');
  await page.locator('#scenario-select').selectOption('d_day_crossroads');
  await page.locator('#player1-type').selectOption('scripted');
  await page.locator('#player2-type').selectOption('ppo-crossroads-frozen');

  const handoff = page.waitForResponse((response) =>
    response.request().method() === 'POST' && response.url().endsWith('/end-turn'));
  await page.getByRole('button', { name: 'Enter Battle' }).click();
  const response = await handoff;
  expect(response.ok()).toBe(true);
  expect(await response.json()).toMatchObject({
    gameVersion: 3, activePlayer: 'Player 2',
  });
  expect(movementRequests).toBe(1);
});
