"""
Shared pytest configuration and fixtures.

Ensures the project root is importable so tests can use
`from src...` and `from SoftwareConfiguration import ...`.
"""

import sys
from pathlib import Path

import pytest

# Make the project root importable
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class SilentLogger:
    """A no-op logger so tests do not write to the SQLite log database."""

    def info(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def debug(self, *args, **kwargs):
        pass


@pytest.fixture
def silent_logger():
    """A logger that discards all output."""
    return SilentLogger()


@pytest.fixture
def temp_config_dir(tmp_path):
    """A temporary configuration directory for ConfigLoader tests."""
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir
