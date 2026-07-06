"""Tests for the CCTV camera identifier parsing/validation helpers."""

import pytest

from src.config.software.network import CCTVCameraSettings, NetworkSettings


def test_example_recorders_are_present():
    """The example recorder names used by the tests exist in the defaults."""
    names = NetworkSettings.get_all_recorder_names()
    assert "NVR1" in names
    assert "NVR2" in names


def test_parse_valid_camera_string():
    parsed = CCTVCameraSettings.parse_camera_string("NVR1:3")
    assert parsed is not None
    assert parsed["nvr"] == "NVR1"
    assert parsed["camera"] == 3


def test_parse_unknown_recorder_returns_none():
    assert CCTVCameraSettings.parse_camera_string("NVR99:3") is None


def test_parse_missing_colon_returns_none():
    assert CCTVCameraSettings.parse_camera_string("NVR1") is None


@pytest.mark.parametrize("value", ["NVR1:3", "NVR2:20"])
def test_validate_valid_strings(value):
    is_valid, error = CCTVCameraSettings.validate_camera_string(value)
    assert is_valid is True
    assert error == ""


@pytest.mark.parametrize("value", ["NVR99:3", "NVR1:abc", "NVR1", "NVR1:0", "NVR1:100", ""])
def test_validate_invalid_strings(value):
    is_valid, error = CCTVCameraSettings.validate_camera_string(value)
    assert is_valid is False
    assert error != ""


def test_format_camera_string():
    assert CCTVCameraSettings.format_camera_string("NVR1", 7) == "NVR1:7"


def test_parse_camera_list_skips_invalid():
    result = CCTVCameraSettings.parse_camera_list(["NVR1:3", "NVR99:1", "NVR2:5"])
    assert len(result) == 2
    assert {c["nvr"] for c in result} == {"NVR1", "NVR2"}
