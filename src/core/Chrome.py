"""
ChromeApp - Chrome browser implementation for the KioskMode system.

Uses a portable Chrome build from bin/chrome-win/chrome.exe when present, and
otherwise falls back to a system-installed Chrome. Runs in incognito by default.
"""

from typing import Dict, Any

from src.core.BrowserApp import BrowserApp


class ChromeApp(BrowserApp):
    """
    Chrome browser used to display dashboards in kiosk mode.

    Notable behaviour:
        - Prefers a portable Chrome build (bin/chrome-win/chrome.exe), otherwise
          uses the system install.
        - Incognito mode is enabled by default.
        - Verifies that the chromedriver version matches Chrome.
    """

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        config.setdefault("private_mode", True)
        super().__init__(config, monitor_index, logger)

    @property
    def app_type(self) -> str:
        return "Chrome"

    def _get_browser_type(self) -> str:
        return "chrome"

    @staticmethod
    def check_driver_version_match() -> dict:
        """
        Check whether the chromedriver version matches the Chrome version.

        Returns:
            Dict with keys: match (bool), browser_version, driver_version, message.
        """
        import subprocess
        import re

        result = {"match": True, "browser_version": "?", "driver_version": "?", "message": ""}

        try:
            # Chrome version (portable build or system install)
            try:
                from SoftwareConfiguration import GlobalSettings
                chrome_binary = GlobalSettings.get_chrome_binary()
                chrome_path = str(chrome_binary) if chrome_binary else "chrome.exe"
            except ImportError:
                chrome_path = "chrome.exe"

            chrome_result = subprocess.run(
                [chrome_path, "--version"],
                capture_output=True, text=True, timeout=5
            )
            chrome_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", chrome_result.stdout)
            if chrome_match:
                result["browser_version"] = chrome_match.group(1)

            # chromedriver version
            try:
                from SoftwareConfiguration import GlobalSettings
                driver_path = str(GlobalSettings.CHROME_DRIVER)
            except ImportError:
                driver_path = "bin/chromedriver.exe"

            driver_result = subprocess.run(
                [driver_path, "--version"],
                capture_output=True, text=True, timeout=5
            )
            driver_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", driver_result.stdout)
            if driver_match:
                result["driver_version"] = driver_match.group(1)

            # Compare major versions
            if result["browser_version"] != "?" and result["driver_version"] != "?":
                browser_major = result["browser_version"].split(".")[0]
                driver_major = result["driver_version"].split(".")[0]
                result["match"] = browser_major == driver_major
                if not result["match"]:
                    result["message"] = (
                        f"Chrome v{result['browser_version']} requires chromedriver v{browser_major}.x "
                        f"(current: v{result['driver_version']})"
                    )

        except Exception:
            pass

        return result
