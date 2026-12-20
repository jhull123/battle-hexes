import p5 from 'p5';
import { ScrollingHexLandscape, DEFAULT_SCROLL_SPEED } from './animation/scrolling-hex-landscape.js';
import { initializePlayerTypePicker, populatePlayerTypeOptions } from './title-screen-player-types.js';
import { initializeScenarioPicker } from './title-screen-scenarios.js';
import { battleHexesService } from './service/service-factory.js';

const bindEpsilonControl = (select) => {
  const control = select.nextElementSibling;
  const slider = control.querySelector('input');
  const valueDisplay = control.querySelector('output');
  const sync = () => { control.hidden = select.value !== 'scripted'; };
  select.addEventListener('change', sync);
  slider.addEventListener('input', () => { valueDisplay.value = slider.value; });
  return { slider, sync };
};

export const initializeTitleScreen = ({
  documentRef = document,
  service = battleHexesService,
  locationRef = window.location,
} = {}) => {
  const scenarioPicker = initializeScenarioPicker({
    documentRef,
    service,
  });
  const playerPicker = initializePlayerTypePicker({
    documentRef,
    service,
  });
  const selectElements = playerPicker?.selectElements ?? [];
  const epsilonControls = selectElements.map(bindEpsilonControl);
  playerPicker?.ready.then(() => epsilonControls.forEach(({ sync }) => sync()));

  if (scenarioPicker && playerPicker) {
    playerPicker.ready.then((types) => {
      if (types.length === 0) return;
      const [first, second] = playerPicker.selectElements;
      const ppoId = 'ppo-crossroads-frozen';
      const ordinary = types.filter(({ id }) => id !== ppoId);
      populatePlayerTypeOptions(first, ordinary, first.value);
      epsilonControls[0].sync();
      const selectForScenario = () => {
        const crossroads = scenarioPicker.selectElement.value === 'd_day_crossroads';
        populatePlayerTypeOptions(second, crossroads ? types : ordinary, second.value);
        epsilonControls[1].sync();
      };
      scenarioPicker.selectElement.addEventListener('change', selectForScenario);
      selectForScenario();
      scenarioPicker.ready.then(selectForScenario);
    });
  }

  const enterBattleButton = documentRef?.getElementById?.('enter-battle-button');
  const playerTypeStatus = documentRef?.getElementById?.('player-type-status');

  if (enterBattleButton) {
    const defaultLabel = enterBattleButton.textContent;

    enterBattleButton.addEventListener('click', async (event) => {
      event.preventDefault();

      const scenarioId = scenarioPicker?.selectElement?.value;
      const playerTypes = selectElements.map((select) => select.value).filter(Boolean);

      if (!scenarioId || playerTypes.length !== selectElements.length) {
        return;
      }

      enterBattleButton.disabled = true;
      enterBattleButton.textContent = 'Preparing battle…';

      const scriptedEpsilons = {};
      playerTypes.forEach((type, seat) => {
        if (type === 'scripted') {
          scriptedEpsilons[seat] = epsilonControls[seat].slider.valueAsNumber;
        }
      });
      try {
        const game = await service.createGame({
          scenarioId,
          playerTypes,
          ...(Object.keys(scriptedEpsilons).length ? { scriptedEpsilons } : {}),
        });
        locationRef.assign(`battle.html?gameId=${encodeURIComponent(game.id)}`);
      } catch (error) {
        console.error('Failed to create game', error);
        enterBattleButton.disabled = false;
        enterBattleButton.textContent = defaultLabel;
        if (playerTypeStatus) {
          playerTypeStatus.textContent = error.code === 'ppoArtifactUnavailable'
            ? 'The trained PPO checkpoint is unavailable on this server.'
            : 'Failed to start game. Please try again.';
        }
      }
    });
  }

  return { scenarioPicker, playerPicker };
};

const backgroundElement = document.getElementById('title-background');

if (backgroundElement) {
  new p5((p) => {
    let landscape;

    p.setup = () => {
      const canvas = p.createCanvas(window.innerWidth, window.innerHeight);
      canvas.parent(backgroundElement);
      canvas.elt.classList.add('title-screen__canvas');
      canvas.elt.style.pointerEvents = 'none';
      canvas.elt.style.position = 'absolute';
      canvas.elt.style.top = '0';
      canvas.elt.style.left = '0';
      canvas.elt.style.width = '100%';
      canvas.elt.style.height = '100%';
      p.pixelDensity(Math.min(window.devicePixelRatio || 1, 2));

      landscape = new ScrollingHexLandscape(p, { hexRadius: 58, scrollSpeed: DEFAULT_SCROLL_SPEED });
      landscape.resize(p.width, p.height);
      p.frameRate(60);
    };

    p.draw = () => {
      if (!landscape) {
        return;
      }

      p.clear(0, 0, 0, 0);
      landscape.draw(p.deltaTime);
    };

    p.windowResized = () => {
      p.resizeCanvas(window.innerWidth, window.innerHeight);
      landscape.resize(p.width, p.height);
    };
  }, backgroundElement);
}

initializeTitleScreen();
