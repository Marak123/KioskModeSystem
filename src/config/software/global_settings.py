"""
GlobalSettings - Global application settings (paths, directories, runtime detection).

This module also implements "portable-or-system" detection for the Python
interpreter and the Chrome browser. If a portable copy is bundled inside the
project folder it is used automatically; otherwise the system-installed version
is located. This keeps the project fully portable (USB stick / cloud sync) while
still working on a machine that only has a normal system-wide install.
"""

import os
import shutil
from pathlib import Path
from typing import Optional


class GlobalSettings:
    """Global application settings and path resolution."""

    # Basic application information
    APP_NAME = "KioskMode System"
    APP_VERSION = "1.0.0"
    APP_AUTHOR = "Marak123"

    # Directory layout
    BASE_DIR = Path(__file__).parent.parent.parent.parent  # Project root
    DATA_DIR = BASE_DIR / "data"
    CONFIG_DIR = DATA_DIR / "config"
    LOGS_DIR = DATA_DIR / "logs"
    MONITORING_DIR = DATA_DIR / "monitoring"
    BIN_DIR = BASE_DIR / "bin"
    TEMP_DIR = DATA_DIR / "temp"

    # Optional bundled portable runtimes (not shipped in the repository)
    PORTABLE_PYTHON_DIR = BASE_DIR / "python"
    PORTABLE_CHROME_DIR = BIN_DIR / "chrome-win"

    # Browser WebDriver binaries (auto-downloaded into bin/ at runtime)
    CHROME_DRIVER = BIN_DIR / "chromedriver.exe"
    EDGE_DRIVER = BIN_DIR / "msedgedriver.exe"
    FIREFOX_DRIVER = BIN_DIR / "geckodriver.exe"

    # Optional external native viewer application.
    # The viewer itself is NOT bundled here; see the companion project:
    #   https://github.com/Marak123/HikVision-KioskMode-Viewer
    HIKVISION_VIEWER_PATH = BIN_DIR / "HikvisionViewer.exe"

    # Directory with the HTML dashboard/report pages
    REPORTS_HTML_DIR = BASE_DIR / "reports"

    # ------------------------------------------------------------------
    # Portable / system runtime detection
    # ------------------------------------------------------------------

    @classmethod
    def has_portable_python(cls) -> bool:
        """Return True if a portable Python interpreter is bundled in ./python."""
        return (cls.PORTABLE_PYTHON_DIR / "python.exe").exists()

    @classmethod
    def get_python_executable(cls) -> str:
        """
        Resolve the Python interpreter to use.

        Prefers the portable interpreter in ./python, otherwise falls back to
        the interpreter that is currently running / available on PATH.
        """
        portable = cls.PORTABLE_PYTHON_DIR / "python.exe"
        if portable.exists():
            return str(portable)

        # Fall back to a system interpreter
        import sys

        if sys.executable:
            return sys.executable

        found = shutil.which("python") or shutil.which("python3")
        return found or "python"

    @classmethod
    def has_portable_chrome(cls) -> bool:
        """Return True if a portable Chrome build is bundled in ./bin/chrome-win."""
        return (cls.PORTABLE_CHROME_DIR / "chrome.exe").exists()

    @classmethod
    def find_system_chrome(cls) -> Optional[Path]:
        """
        Try to locate a system-installed Chrome executable.

        Returns the path to chrome.exe or None if Chrome cannot be found.
        """
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
            / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
            / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", ""))
            / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]
        for candidate in candidates:
            if candidate and candidate.exists():
                return candidate

        on_path = shutil.which("chrome")
        return Path(on_path) if on_path else None

    @classmethod
    def get_chrome_binary(cls) -> Optional[Path]:
        """
        Resolve the Chrome binary to use.

        Prefers the portable build in ./bin/chrome-win, otherwise falls back to a
        system-installed Chrome. Returns None if no Chrome can be located, in
        which case Selenium is allowed to use its own default resolution.
        """
        portable = cls.PORTABLE_CHROME_DIR / "chrome.exe"
        if portable.exists():
            return portable
        return cls.find_system_chrome()

    @classmethod
    def ensure_directories(cls):
        """Create all required runtime directories."""
        directories = [
            cls.DATA_DIR,
            cls.CONFIG_DIR,
            cls.LOGS_DIR,
            cls.MONITORING_DIR,
            cls.BIN_DIR,
            cls.REPORTS_HTML_DIR,
            # TEMP_DIR is created on demand
        ]

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)


# Create the runtime directories on import
try:
    GlobalSettings.ensure_directories()
except Exception:
    pass  # Ignore errors during import
