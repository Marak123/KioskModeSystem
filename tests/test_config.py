"""Tests for ConfigLoader and ConfigValidator."""

from src.config.ConfigLoader import ConfigLoader
from src.config.ConfigValidator import ConfigValidator


# ---------------------------------------------------------------------------
# ConfigLoader
# ---------------------------------------------------------------------------

def test_loader_creates_and_loads_default(temp_config_dir, silent_logger):
    loader = ConfigLoader(config_dir=str(temp_config_dir), logger=silent_logger)
    monitors = loader.get_monitors_config()
    assert isinstance(monitors, list)
    assert len(monitors) >= 1
    # The default legacy config is converted to a Firefox monitor
    assert monitors[0]["app_type"] == "Firefox"


def test_loader_writes_default_config_file(temp_config_dir, silent_logger):
    ConfigLoader(config_dir=str(temp_config_dir), logger=silent_logger)
    assert (temp_config_dir / "default_config.json").exists()


def test_admin_password_set_and_verify(temp_config_dir, silent_logger):
    loader = ConfigLoader(config_dir=str(temp_config_dir), logger=silent_logger)
    loader.set_admin_password("my-strong-pass")
    assert loader.verify_admin_password("my-strong-pass") is True
    assert loader.verify_admin_password("wrong") is False


def test_default_password_used_when_hash_missing(temp_config_dir, silent_logger):
    loader = ConfigLoader(config_dir=str(temp_config_dir), logger=silent_logger)
    # No explicit hash configured -> the built-in default password verifies
    from src.config.software.security import SecuritySettings
    assert loader.verify_admin_password(SecuritySettings.PASSWORD) is True


# ---------------------------------------------------------------------------
# ConfigValidator
# ---------------------------------------------------------------------------

def test_validator_accepts_valid_monitors_config(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    config = {"monitors": [
        {"monitor_index": 0, "app_type": "Firefox",
         "report_name": "ExampleDashboard", "refresh_interval_minutes": 15},
    ]}
    is_valid, errors, warnings = validator.validate_config(config)
    assert is_valid is True
    assert errors == []


def test_validator_rejects_empty_monitors(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    is_valid, errors, warnings = validator.validate_config({"monitors": []})
    assert is_valid is False


def test_validator_rejects_unknown_app_type(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    config = {"monitors": [{"monitor_index": 0, "app_type": "Notepad"}]}
    is_valid, errors, warnings = validator.validate_config(config)
    assert is_valid is False


def test_validator_rejects_unknown_report(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    config = {"monitors": [
        {"monitor_index": 0, "app_type": "Firefox", "report_name": "DoesNotExist"},
    ]}
    is_valid, errors, warnings = validator.validate_config(config)
    assert is_valid is False


def test_validator_requires_report_or_url_for_browser(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    config = {"monitors": [{"monitor_index": 0, "app_type": "Firefox"}]}
    is_valid, errors, warnings = validator.validate_config(config)
    assert is_valid is False


def test_validator_accepts_report_url(silent_logger):
    validator = ConfigValidator(logger=silent_logger)
    config = {"monitors": [
        {"monitor_index": 0, "app_type": "Edge", "report_url": "https://example.com/dash"},
    ]}
    is_valid, errors, warnings = validator.validate_config(config)
    assert is_valid is True
