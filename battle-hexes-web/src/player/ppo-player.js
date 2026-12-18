import { CpuPlayer } from './cpu-player.js';
import { animateLiveOrder, applyMovementResponse } from '../model/movement-response-handler.js';
import { eventBus } from '../event-bus.js';
import { showPpoCheckpointError } from '../ppo-checkpoint-error.js';

/** A single server-side prediction and its fire must finish before the next. */
export class PpoPlayer extends CpuPlayer {
  async play(game) {
    if (game.getCurrentPlayer() !== this) return;
    while (!game.isGameOver() && game.getCurrentPlayer() === this
           && game.getCurrentPhase() === 'Movement') {
      try {
        const response = await this.service.orderPpo(game.getId());
        if (response.plan !== null) {
          const unit = game.getUnitById(response.plan.unitId);
          await animateLiveOrder(game.getBoard(), unit, response.plan);
        }
        applyMovementResponse(game.getBoard(), response);
        game.applyApiState(response);
        this.service.acknowledgeResponseApplication(game.getId());
        eventBus.emit('menuUpdate');
        eventBus.emit('redraw');
      } catch (error) {
        console.error('Crossroads PPO order failed', error);
        showPpoCheckpointError(error);
        return;
      }
    }
    if (!game.isGameOver()) {
      const active = game.getCurrentPlayer();
      if (active !== this && !active.isHuman()) active.play(game);
    }
  }
}
