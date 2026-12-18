"""Core player used when an external driver submits individual orders."""

from battle_hexes_core.game.player import Player


class LocalPlayer(Player):
    def combat_results(self, combat_results):
        pass
