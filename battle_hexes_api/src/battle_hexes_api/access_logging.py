"""Configurable Uvicorn access-log filtering."""

import logging
import os


class AccessLogFilter(logging.Filter):
    """Keep errors by default and suppress local model-discovery probes."""

    IGNORED_PATHS = {"/v1/models"}

    def __init__(self, mode="errors"):
        super().__init__()
        if mode not in {"errors", "all"}:
            raise ValueError(
                "BATTLE_HEXES_ACCESS_LOG must be 'errors' or 'all'"
            )
        self.mode = mode

    def filter(self, record):
        if record.name != "uvicorn.access" or len(record.args) != 5:
            return True

        _client, _method, path, _http_version, status = record.args
        if path in self.IGNORED_PATHS:
            return False

        if self.mode == "all":
            return True

        try:
            status_code = int(status)
        except (TypeError, ValueError):
            return False
        return status_code >= 400


def configure_access_log_filter(mode=None):
    """Install the configured access-log filter once."""
    selected_mode = mode or os.environ.get("BATTLE_HEXES_ACCESS_LOG", "errors")
    access_logger = logging.getLogger("uvicorn.access")
    if not any(
        isinstance(log_filter, AccessLogFilter)
        for log_filter in access_logger.filters
    ):
        access_logger.addFilter(AccessLogFilter(selected_mode))
