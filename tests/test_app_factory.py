"""Tests for the application factory."""

import pytest

from src.core.AppFactory import AppFactory


def test_supported_types_include_browsers():
    types = AppFactory.get_supported_types()
    for expected in ("Firefox", "Chrome", "Edge"):
        assert expected in types


def test_is_supported():
    assert AppFactory.is_supported("Firefox") is True
    assert AppFactory.is_supported("HikViewer") is True
    assert AppFactory.is_supported("Nonexistent") is False


def test_create_requires_app_type():
    with pytest.raises(ValueError):
        AppFactory.create({})


def test_create_unknown_type_raises():
    with pytest.raises(ValueError):
        AppFactory.create({"app_type": "Notepad"})


def test_create_firefox_app(silent_logger):
    # Building the instance does not launch a browser.
    app = AppFactory.create(
        {"monitor_index": 0, "app_type": "Firefox", "report_name": "ExampleDashboard"},
        logger=silent_logger,
    )
    assert app.app_type == "Firefox"
    assert app.monitor_index == 0
