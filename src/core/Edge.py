"""
EdgeApp - Microsoft Edge browser implementation for the KioskMode system.

Useful for dashboards that require a persistent signed-in session (single
sign-on), for example Power BI. Because SSO relies on session cookies, private
mode is DISABLED by default for Edge.
"""

from datetime import datetime
from typing import Dict, Any

from src.core.BrowserApp import BrowserApp


class EdgeApp(BrowserApp):
    """
    Edge browser used to display SSO-protected dashboards in kiosk mode.

    Notable behaviour:
        - Private mode DISABLED by default (SSO needs cookies).
        - Works with Windows-integrated single sign-on.
        - Optionally checks that a Power BI dashboard finished loading.
        - Detects driver/browser version mismatches after an Edge update.
    """

    # Power BI selectors (used only when displaying a Power BI report URL)
    POWERBI_REPORT_SELECTOR = "div.report-canvas"
    POWERBI_ERROR_SELECTOR = "div.pbi-error-body"
    POWERBI_LOADING_SELECTOR = "div.displayAreaViewport"

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        # Edge does NOT use private mode - SSO needs cookies
        config.setdefault("private_mode", False)
        super().__init__(config, monitor_index, logger)

    @property
    def app_type(self) -> str:
        return "Edge"

    def _get_browser_type(self) -> str:
        return "edge"

    def health_check(self) -> bool:
        """
        Extended health check for Edge:
        - Verifies the driver responds.
        - Optionally verifies a Power BI dashboard loaded.
        - Detects Power BI error pages.
        """
        self.state.last_health_check = datetime.now()

        if not self.is_alive():
            self.state.mark_failed("Browser not alive")
            return False

        try:
            if not self._browser_controller.is_page_loaded(timeout=10):
                self.state.mark_failed("Page not loaded")
                return False

            # Check whether a Power BI dashboard loaded
            dashboard_status = self.check_powerbi_loaded()
            if dashboard_status == "error":
                self.logger.warning(f"[{self.app_type}] Dashboard shows error, attempting refresh")
                self.refresh_page()

            self.state.health_status = "healthy"
            self.state.error_message = None
            self.state.consecutive_failures = 0
            return True

        except Exception as e:
            self.state.mark_failed(str(e))
            return False

    def check_powerbi_loaded(self) -> str:
        """
        Check whether a Power BI dashboard loaded correctly.

        Returns:
            "loaded"  - dashboard loaded
            "loading" - still loading
            "error"   - the dashboard reported an error
            "unknown" - state could not be determined
        """
        if not self._browser_controller:
            return "unknown"

        try:
            # Is there a Power BI error?
            error_elem = self._browser_controller.find_element(self.POWERBI_ERROR_SELECTOR)
            if error_elem:
                return "error"

            # Is the report canvas present?
            canvas = self._browser_controller.find_element(self.POWERBI_REPORT_SELECTOR)
            if canvas:
                return "loaded"

            # Is the loading viewport present?
            loading = self._browser_controller.find_element(self.POWERBI_LOADING_SELECTOR)
            if loading:
                return "loading"

            return "unknown"

        except Exception as e:
            self.logger.debug(f"[{self.app_type}] Dashboard check error: {e}")
            return "unknown"

    @staticmethod
    def check_driver_version_match() -> dict:
        """
        Check whether msedgedriver.exe matches the installed Edge version.
        Edge auto-updates, so the driver can silently fall out of date.

        Returns:
            Dict with keys: match (bool), browser_version, driver_version, message.
        """
        import subprocess
        import re

        result = {"match": True, "browser_version": "?", "driver_version": "?", "message": ""}

        try:
            # Read the Edge version from the registry
            edge_result = subprocess.run(
                ["reg", "query",
                 r"HKLM\SOFTWARE\Microsoft\Edge\BLBeacon",
                 "/v", "version"],
                capture_output=True, text=True, timeout=5
            )
            edge_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", edge_result.stdout)
            if edge_match:
                result["browser_version"] = edge_match.group(1)

            # Read the driver version
            try:
                from SoftwareConfiguration import GlobalSettings
                driver_path = str(GlobalSettings.EDGE_DRIVER)
            except ImportError:
                driver_path = "bin/msedgedriver.exe"

            driver_result = subprocess.run(
                [driver_path, "--version"],
                capture_output=True, text=True, timeout=5
            )
            driver_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", driver_result.stdout)
            if driver_match:
                result["driver_version"] = driver_match.group(1)

            # Compare major versions
            if result["browser_version"] != "?" and result["driver_version"] != "?":
                edge_major = result["browser_version"].split(".")[0]
                driver_major = result["driver_version"].split(".")[0]
                result["match"] = edge_major == driver_major
                if not result["match"]:
                    result["message"] = (
                        f"Edge v{result['browser_version']} requires msedgedriver v{edge_major}.x "
                        f"(current: v{result['driver_version']})"
                    )

        except Exception:
            pass

        return result
