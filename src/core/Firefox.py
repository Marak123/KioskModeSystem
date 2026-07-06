"""
FirefoxApp - Firefox browser implementation for the KioskMode system.

The default browser for displaying local HTML dashboards. It can verify that a
dashboard's data has loaded, check data freshness, and refresh automatically.

The selectors below match the conventions used by the bundled example pages
(a `.report-content` container, an optional `.no-data` marker, and an optional
`[data-last-update]` element holding an ISO timestamp). Adjust them to match
whatever markup your own dashboards render.
"""

from datetime import datetime
from typing import Optional, Dict, Any

from src.core.BrowserApp import BrowserApp


class FirefoxApp(BrowserApp):
    """
    Firefox browser used to display local HTML dashboards.

    Notable behaviour:
        - Private mode enabled by default (clean cache on every start).
        - Checks that dashboard content loaded via CSS selectors.
        - Optional data-freshness check via a [data-last-update] element.
        - Automatic refresh when data is stale (> MAX_DATA_AGE_MINUTES).
    """

    # CSS selectors used to check that dashboard content has loaded
    DATA_LOADED_SELECTOR = ".report-content"
    NOTHING_TO_DISPLAY_SELECTOR = ".no-data:not(.hidden)"
    LAST_UPDATE_SELECTOR = "[data-last-update]"

    # Maximum data age in minutes (older than this triggers a refresh)
    MAX_DATA_AGE_MINUTES = 6

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        # Firefox runs in private mode by default
        config.setdefault("private_mode", True)
        super().__init__(config, monitor_index, logger)

    @property
    def app_type(self) -> str:
        return "Firefox"

    def _get_browser_type(self) -> str:
        return "firefox"

    def health_check(self) -> bool:
        """
        Extended health check for Firefox:
        - Verifies the driver responds.
        - Verifies dashboard content loaded (for content-bearing reports).
        - Checks data freshness when a [data-last-update] element is present.
        - For NotFound / content-less pages: only the basic page check runs.
        """
        self.state.last_health_check = datetime.now()

        if not self.is_alive():
            self.state.mark_failed("Browser not alive")
            return False

        try:
            # Basic check - is the page loaded?
            if not self._browser_controller.is_page_loaded(timeout=5):
                self.state.mark_failed("Page not loaded")
                return False

            # Skip content checks for the NotFound / content-less pages
            report_name = self.config.get("report_name", "")
            is_not_found = (
                getattr(self, '_is_not_found_page', False)
                or report_name == "NotFound"
            )
            if is_not_found:
                self.state.health_status = "healthy"
                self.state.error_message = None
                self.state.consecutive_failures = 0
                return True

            # Check whether the dashboard data loaded
            data_status = self.check_report_data_loaded()
            if data_status == "no_data":
                self.logger.warning(f"[{self.app_type}] Report shows 'nothing to display'")
                # Not marked unhealthy - the dashboard may simply have no data right now

            # Check data freshness
            if not self._check_data_freshness():
                self.logger.info(f"[{self.app_type}] Data stale, triggering refresh")
                self.refresh_page()

            self.state.health_status = "healthy"
            self.state.error_message = None
            self.state.consecutive_failures = 0
            return True

        except Exception as e:
            self.state.mark_failed(str(e))
            return False

    def check_report_data_loaded(self) -> str:
        """
        Check whether the dashboard content has loaded correctly.

        Returns:
            "loaded"  - content present
            "no_data" - a "nothing to display" marker is shown
            "loading" - the page is still loading
            "error"   - the check failed
        """
        if not self._browser_controller:
            return "error"

        try:
            # Is a "no data" marker shown?
            nothing_elem = self._browser_controller.find_element(self.NOTHING_TO_DISPLAY_SELECTOR)
            if nothing_elem:
                return "no_data"

            # Is the content container present?
            data_elem = self._browser_controller.find_element(self.DATA_LOADED_SELECTOR)
            if data_elem:
                return "loaded"

            return "loading"

        except Exception as e:
            self.logger.debug(f"[{self.app_type}] Data check error: {e}")
            return "error"

    def get_last_update_timestamp(self) -> Optional[datetime]:
        """
        Read the "last updated" timestamp from an HTML element.

        Returns:
            A datetime, or None if not found/parseable.
        """
        if not self._browser_controller:
            return None

        try:
            text = self._browser_controller.get_text(self.LAST_UPDATE_SELECTOR)
            if text:
                # Parse an ISO timestamp
                return datetime.fromisoformat(text.strip())
        except Exception as e:
            self.logger.debug(f"[{self.app_type}] Could not parse last update: {e}")

        return None

    def _check_data_freshness(self) -> bool:
        """
        Check whether the dashboard data is fresh (< MAX_DATA_AGE_MINUTES).

        Returns:
            True if the data is fresh or freshness cannot be determined.
        """
        try:
            last_update = self.get_last_update_timestamp()
            if last_update is None:
                return True  # Cannot determine - assume OK

            age_minutes = (datetime.now() - last_update).total_seconds() / 60

            if age_minutes > self.MAX_DATA_AGE_MINUTES:
                self.logger.warning(
                    f"[{self.app_type}] Data is {age_minutes:.1f} min old "
                    f"(max: {self.MAX_DATA_AGE_MINUTES} min)"
                )
                return False

            self.logger.debug(f"[{self.app_type}] Data age: {age_minutes:.1f} min - OK")
            return True

        except Exception:
            return True  # On error - do not block

    @staticmethod
    def check_driver_version_match() -> dict:
        """
        Check whether the geckodriver version matches the Firefox version.

        Returns:
            Dict with keys: match (bool), browser_version, driver_version, message.
        """
        import subprocess
        import re

        result = {"match": True, "browser_version": "?", "driver_version": "?", "message": ""}

        try:
            # Firefox version
            ff_result = subprocess.run(
                ["firefox.exe", "--version"],
                capture_output=True, text=True, timeout=5
            )
            ff_match = re.search(r"(\d+\.\d+[\.\d]*)", ff_result.stdout)
            if ff_match:
                result["browser_version"] = ff_match.group(1)

            # geckodriver version
            try:
                from SoftwareConfiguration import GlobalSettings
                driver_path = str(GlobalSettings.FIREFOX_DRIVER)
            except ImportError:
                driver_path = "bin/geckodriver.exe"

            driver_result = subprocess.run(
                [driver_path, "--version"],
                capture_output=True, text=True, timeout=5
            )
            driver_match = re.search(r"geckodriver\s+(\d+\.\d+[\.\d]*)", driver_result.stdout)
            if driver_match:
                result["driver_version"] = driver_match.group(1)

            # Firefox / geckodriver compatibility:
            # geckodriver 0.33+ requires Firefox 115+
            # geckodriver 0.32  requires Firefox 102+
            if result["browser_version"] != "?" and result["driver_version"] != "?":
                try:
                    ff_major = int(result["browser_version"].split(".")[0])
                    gd_parts = result["driver_version"].split(".")
                    gd_minor = int(gd_parts[1]) if len(gd_parts) > 1 else 0

                    if gd_minor >= 33 and ff_major < 115:
                        result["match"] = False
                        result["message"] = (
                            f"geckodriver v{result['driver_version']} requires Firefox 115+ "
                            f"(current: Firefox {result['browser_version']})"
                        )
                    elif gd_minor >= 32 and ff_major < 102:
                        result["match"] = False
                        result["message"] = (
                            f"geckodriver v{result['driver_version']} requires Firefox 102+ "
                            f"(current: Firefox {result['browser_version']})"
                        )
                except (ValueError, IndexError):
                    pass

        except Exception:
            pass

        return result
