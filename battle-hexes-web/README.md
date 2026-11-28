# Battle Hexes Web

**The battlefield you see and play.** This is the p5.js browser client for
[Battle Hexes](../README.md). Pick a scenario and who commands each side, issue
orders on the hex map, and follow the battle through animations, scores, and
the game log.

[Play the hosted dev build](https://dev.battlehexes.com/index.html) ·
[Read the game rules](../HOW_TO_PLAY.md)

## Run it locally

Use **Node.js 26** (pinned in [`.nvmrc`](../.nvmrc)). The local static server
and Playwright also need Python 3. From the repository root:

```sh
cd battle-hexes-web
npm ci
```

### Preview the UI without a backend

```sh
npm run build:mock
npm run serve
```

Open <http://localhost:4173> and click **Enter Battle**. The mock service
uses bundled fixtures instead of calling the API. Use it for UI work,
screenshots, and browser smoke tests; it is not an offline game engine.

`npm run serve` serves the built `dist/` directory and calls `python`.
If your system only has `python3`, run
`python3 -m http.server 4173 --directory dist` instead. Rebuild to see source
changes; the static server does not watch or compile files.

### Play a full game against the local API

Start the [FastAPI backend](../battle_hexes_api/README.md#run-locally) in a
separate terminal and leave it running at <http://localhost:8000>. Then, from
`battle-hexes-web/`, run:

```sh
npm run build
npm run serve
```

Open <http://localhost:4173> to play the real scenarios. If the static server
is already running, just rebuild and refresh the page.

## How the pieces fit

The browser handles input, rendering, animation, and the board state shown on
screen. In HTTP mode it sends commands to the [API](../battle_hexes_api/README.md)
and applies the returned state. The API stores games;
[core](../battle_hexes_core/README.md) decides legality, combat, scoring, and
victory. Computer opponents make their decisions on the server, not in the
browser. For training and evaluation, see the [agent project](../battle_agent_rl/README.md).

| Start here | Responsibility |
| --- | --- |
| [`src/title-screen.js`](src/title-screen.js) | Loads the scenario and player picks, creates the game, and opens `battle.html?gameId=…`. |
| [`src/battle-draw.js`](src/battle-draw.js), [`src/menu.js`](src/menu.js) | Load or resume the match, render the p5.js board, and handle player input and phase controls. |
| [`src/model/`](src/model/), [`src/player/`](src/player/) | Keep the browser's view of the game up to date and coordinate human and computer turns. |
| [`src/service/`](src/service/) | Choose HTTP or mock mode. The HTTP service queues commands per game, tracks game versions, and reloads server state on a version conflict. |
| [`src/drawer/`](src/drawer/), [`src/animation/`](src/animation/), [`src/game-log/`](src/game-log/) | Draw map layers and unit counters, animate movement, and show combat, defensive fire, and reinforcement events. |

## Build targets and debugging

All three builds write static pages, bundles, and sounds to `dist/`. The API
target and service mode are set at build time by
[`webpack.config.js`](webpack.config.js).

| Command | What the browser connects to |
| --- | --- |
| `npm run build` | Local API at `http://localhost:8000`. |
| `npm run build:mock` | No API; uses the local fixture service. |
| `npm run build:dev` | Hosted development API at `https://api-dev.battlehexes.com`. Builds the files but does not deploy them. |

For a different API URL, use `npx webpack --env API_URL=http://localhost:9000`.
To log successful HTTP responses in the browser console, build with
`npm run build -- --env LOG_SERVER_RESPONSES=true`.

## Checks and browser tests

| Command | What it runs |
| --- | --- |
| `npm run lint` | ESLint on `src/`. |
| `npm test` | Jest tests in [`tests/`](tests/). |
| `npm run test-and-build` | Lint, unit tests, and the standard Webpack build. No running backend needed. |
| `npm run test:e2e` | Playwright smoke test for creating a mock game from the title screen and opening the battle view. |

For Playwright, install Chromium once, then run the suite:

```sh
npx playwright install chromium
npm run test:e2e
```

[`playwright.config.js`](playwright.config.js) builds in mock mode and starts
a static server at `http://127.0.0.1:4173`. Stop any manual preview on that port
first: Playwright can reuse a running server locally instead of rebuilding.
The test server needs Python 3 available as `python`. If Chromium reports
missing system libraries on Linux, run `npx playwright install-deps chromium`.
These tests do not verify the real API or game rules.

## Deployment

The manually triggered [Deploy Web Project workflow](../.github/workflows/web-deploy.yml)
builds against the hosted dev API, provisions the static site with
[`cloudformation-template.yml`](cloudformation-template.yml), uploads `dist/`
to S3, and invalidates the two HTML entry points in CloudFront. The template
also configures the `dev.battlehexes.com` DNS alias in Route 53. The web
deployment does not deploy the API.
