"""A shared post-optimization hook for masked PPO checkpoint writers."""

from sb3_contrib import MaskablePPO


class SnapshotPPO(MaskablePPO):
    snapshot_hook = None

    def train(self):
        super().train()
        if self.snapshot_hook is not None:
            self.snapshot_hook(self)

    def _excluded_save_params(self):
        return super()._excluded_save_params() + ["snapshot_hook"]
