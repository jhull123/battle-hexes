import logging

import pytest

from battle_hexes_api.access_logging import AccessLogFilter


def access_record(path, status):
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "server.py",
        1,
        '%s - "%s %s HTTP/%s" %s',
        ("127.0.0.1", "GET", path, "1.1", status),
        None,
    )


@pytest.mark.parametrize("status", [200, 301, 399])
def test_errors_mode_filters_successful_requests(status):
    assert not AccessLogFilter().filter(access_record("/games", status))


@pytest.mark.parametrize("status", [400, 404, 500])
def test_errors_mode_keeps_error_responses(status):
    assert AccessLogFilter().filter(access_record("/games", status))


@pytest.mark.parametrize("status", [200, 404])
def test_model_discovery_probe_is_always_filtered(status):
    assert not AccessLogFilter("all").filter(
        access_record("/v1/models", status)
    )


def test_all_mode_keeps_successful_requests():
    assert AccessLogFilter("all").filter(access_record("/games", 200))


def test_invalid_mode_is_rejected():
    with pytest.raises(ValueError, match="BATTLE_HEXES_ACCESS_LOG"):
        AccessLogFilter("none")
