"""
BrowserApp - Intermediate abstract class for all browsers (Firefox, Chrome, Edge).

Composes a BrowserController to drive a Selenium WebDriver. Adds report refresh
logic, data-loaded checks, and browser lifecycle management.
"""

import time
import psutil
from abc import abstractmethod
from datetime import datetime
from typing import Optional, Dict, Any, List
from pathlib import Path

from src.core.BaseApp import BaseApp, AppState

try:
    from src.controllers.BrowserController import BrowserController
except ImportError:
    BrowserController = None

try:
    from SoftwareConfiguration import SupportedReports, GlobalSettings
except ImportError:
    SupportedReports = None
    GlobalSettings = None

try:
    from src.services.ReportValidator import ReportValidator
except ImportError:
    ReportValidator = None


class BrowserApp(BaseApp):
    """
    Intermediate class for all Selenium-controlled browsers.

    Composes a BrowserController, created on launch, which can be restarted
    without destroying the BrowserApp object.

    Subclasses must implement:
        - app_type (property)
        - _get_browser_type() -> str  ('firefox', 'chrome', 'edge')
        - _get_extra_options() -> Dict  (optional extra settings)
    """

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        """
        Args:
            config: Monitor/application configuration containing:
                - report_name: report name (e.g. "ExampleDashboard")
                - report_url: direct URL (overrides report_name)
                - refresh_interval_minutes: refresh interval in minutes
                - use_selenium: whether to use Selenium (True/False)
                - private_mode: private/incognito mode (default True)
                - headless: headless mode (default False)
                - report_validation: report validation config (optional)
            monitor_index: monitor index.
            logger: optional logger.
        """
        super().__init__(config, monitor_index, logger)

        # BrowserController instance (created in launch())
        self._browser_controller: Optional[BrowserController] = None

        # Report URL (resolved during launch())
        self._report_url: Optional[str] = None

        # Refresh configuration
        self._refresh_interval_minutes: int = config.get("refresh_interval_minutes", 15)
        self._last_refresh_time: Optional[datetime] = None

        # Flags
        self._use_selenium: bool = config.get("use_selenium", True)
        self._private_mode: bool = config.get("private_mode", True)
        self._headless: bool = config.get("headless", False)

        # Path to browser binaries/drivers
        self._bin_path: str = str(GlobalSettings.BIN_DIR) if GlobalSettings else "bin"

        # NotFound flag (set in _fallback_to_not_found)
        self._is_not_found_page: bool = False

        # Report validator - configuration comes from SupportedReports (per-report),
        # and may be overridden per-host via "report_validation_override".
        self._report_validator = None
        report_name = config.get("report_name", "")
        validation_config = {}
        if SupportedReports and report_name:
            validation_config = SupportedReports.get_report_validation(report_name)
        # Fallback: legacy per-monitor format (backward compatibility)
        if not validation_config:
            validation_config = config.get("report_validation", {})
        # A host config may override selected fields
        host_override = config.get("report_validation_override", {})
        if host_override:
            validation_config.update(host_override)
        if ReportValidator and validation_config.get("enabled", False):
            self._report_validator = ReportValidator(
                validation_config, browser_app=self, logger=self.logger
            )

    @abstractmethod
    def _get_browser_type(self) -> str:
        """
        Return the browser type for BrowserController.

        Returns:
            'chrome', 'edge', or 'firefox'.
        """
        pass

    def _get_extra_options(self) -> Dict[str, Any]:
        """
        Return extra browser-specific options.
        Override in a subclass when you need additional settings.

        Returns:
            A dict of extra options.
        """
        return {}

    def _resolve_report_url(self) -> Optional[str]:
        """
        Resolve the report URL from configuration.
        Priority: report_url > report_name (looked up in SupportedReports).
        Fallback: if report_name is unknown -> open the NotFound page.

        Returns:
            The report URL or None.
        """
        # Direct URL (e.g. a Power BI dashboard shown in Edge)
        direct_url = self.config.get("report_url")
        if direct_url:
            self.logger.info(f"[{self.app_type}] Using direct URL: {direct_url}")
            return direct_url

        # Look up by report name
        report_name = self.config.get("report_name")
        if report_name and SupportedReports:
            url = SupportedReports.get_report_url(report_name)
            if url:
                self.logger.info(f"[{self.app_type}] Resolved report '{report_name}' to URL: {url}")
                # Mark the NotFound page - content validation does not apply to it
                if report_name == "NotFound":
                    self._is_not_found_page = True
                return url
            else:
                self.logger.error(
                    f"[{self.app_type}] Report '{report_name}' not found in SupportedReports"
                )
                # Fallback: show the NotFound page instead of a blank screen
                return self._fallback_to_not_found(report_name)

        self.logger.error(f"[{self.app_type}] No report_url or report_name configured")
        # Fallback: show the NotFound page
        return self._fallback_to_not_found("(no configuration)")

    def _fallback_to_not_found(self, original_name: str = "") -> Optional[str]:
        """
        Fallback - open the NotFound page when a report is missing.

        Args:
            original_name: The originally requested report name (for logging).

        Returns:
            The NotFound page URL or None.
        """
        if SupportedReports:
            not_found_url = SupportedReports.get_report_url("NotFound")
            if not_found_url:
                self.logger.warning(
                    f"[{self.app_type}] Falling back to NotFound page "
                    f"(requested: '{original_name}')"
                )
                # Mark as NotFound -> skip content validation / health checks
                self._is_not_found_page = True
                return not_found_url

        self.logger.error(f"[{self.app_type}] NotFound page also not available!")
        return None

    def launch(self) -> bool:
        """
        Launch the browser via Selenium and open the report.

        Returns:
            True if the browser started and the report loaded.
        """
        self.logger.info(f"[{self.app_type}] Launching browser...")
        self.state.health_status = "launching"

        # Resolve the URL
        self._report_url = self._resolve_report_url()
        if not self._report_url:
            self.state.mark_failed("No report URL resolved")
            return False

        try:
            # Create the BrowserController
            self._browser_controller = BrowserController(
                browser_type=self._get_browser_type(),
                bin_path=self._bin_path,
                headless=self._headless,
                kiosk_mode=True,
                private_mode=self._private_mode,
                logger=self.logger,
            )

            # Start the browser
            self._browser_controller.start()
            self.logger.info(f"[{self.app_type}] Browser started, navigating to report...")

            # Open the URL
            self._browser_controller.open_url(self._report_url)

            # Check whether the page loaded
            if self._browser_controller.is_page_loaded(timeout=30):
                self.logger.info(f"[{self.app_type}] Report page loaded successfully")
            else:
                self.logger.warning(f"[{self.app_type}] Page load timeout, continuing anyway")

            # Store the browser process PID
            self.state.process_id = self._get_browser_pid()

            # Store the HWND
            self.state.hwnd = self.get_window_handle()

            # Mark as launched
            self._last_refresh_time = datetime.now()
            self.state.mark_launched()

            self.logger.info(
                f"[{self.app_type}] Launch complete "
                f"(PID: {self.state.process_id}, HWND: {self.state.hwnd})"
            )
            return True

        except Exception as e:
            error_msg = f"Launch failed: {e}"
            self.logger.error(f"[{self.app_type}] {error_msg}")
            self.state.mark_failed(error_msg)
            self._cleanup_browser()
            return False

    def stop(self) -> bool:
        """
        Stop the browser.

        Returns:
            True if the browser stopped successfully.
        """
        self.logger.info(f"[{self.app_type}] Stopping browser...")

        try:
            self._cleanup_browser()
            self.state.mark_stopped()
            self.logger.info(f"[{self.app_type}] Browser stopped")
            return True
        except Exception as e:
            self.logger.error(f"[{self.app_type}] Error stopping browser: {e}")
            # Try to force-kill the process
            self._force_kill_process()
            self.state.mark_stopped()
            return True

    def is_alive(self) -> bool:
        """
        Return whether the browser is running.

        Returns:
            True if the browser process is alive and the driver responds.
        """
        if not self._browser_controller or not self._browser_controller.driver:
            return False

        # Check whether the Selenium driver responds
        try:
            _ = self._browser_controller.driver.title
            return True
        except Exception:
            return False

    def get_window_handle(self) -> Optional[int]:
        """
        Return the browser window HWND.

        Returns:
            The HWND or None.
        """
        if not self._browser_controller or not self._browser_controller.driver:
            return None

        try:
            # Selenium does not expose the HWND directly; find it via the PID
            pid = self._get_browser_pid()
            if pid:
                return self._find_hwnd_by_pid(pid)
        except Exception as e:
            self.logger.debug(f"[{self.app_type}] Could not get window handle: {e}")

        return None

    def health_check(self) -> bool:
        """
        Check the browser's health.
        Verifies: the driver responds and the page is loaded.

        Returns:
            True if the browser is healthy.
        """
        self.state.last_health_check = datetime.now()

        if not self.is_alive():
            self.state.mark_failed("Browser not alive")
            return False

        try:
            # Is the page loaded?
            is_loaded = self._browser_controller.is_page_loaded(timeout=5)
            if is_loaded:
                self.state.health_status = "healthy"
                self.state.error_message = None
                self.state.consecutive_failures = 0
                return True
            else:
                self.state.mark_failed("Page not loaded")
                return False
        except Exception as e:
            self.state.mark_failed(str(e))
            return False

    def refresh_if_due(self) -> bool:
        """
        Refresh the page if the refresh interval has elapsed.

        Returns:
            True if the page was refreshed.
        """
        if not self._last_refresh_time:
            return False

        elapsed_minutes = (datetime.now() - self._last_refresh_time).total_seconds() / 60

        if elapsed_minutes >= self._refresh_interval_minutes:
            return self.refresh_page()

        return False

    def refresh_page(self) -> bool:
        """
        Force a page refresh.

        Returns:
            True if the refresh succeeded.
        """
        if not self._browser_controller or not self._browser_controller.driver:
            self.logger.warning(f"[{self.app_type}] Cannot refresh - browser not running")
            return False

        try:
            self.logger.info(f"[{self.app_type}] Refreshing page...")
            self._browser_controller.refresh()
            self._last_refresh_time = datetime.now()

            # Wait for the reload
            if self._browser_controller.is_page_loaded(timeout=15):
                self.logger.info(f"[{self.app_type}] Page refreshed successfully")
                return True
            else:
                self.logger.warning(f"[{self.app_type}] Page refresh - load timeout")
                return True  # Refresh sent, but the page did not load in time

        except Exception as e:
            self.logger.error(f"[{self.app_type}] Refresh failed: {e}")
            return False

    def navigate_to_url(self, url: str) -> bool:
        """
        Navigate to a new URL.

        Args:
            url: URL to open.

        Returns:
            True if navigation succeeded.
        """
        if not self._browser_controller:
            return False

        try:
            self._browser_controller.open_url(url)
            self._report_url = url
            self._last_refresh_time = datetime.now()
            return True
        except Exception as e:
            self.logger.error(f"[{self.app_type}] Navigation failed: {e}")
            return False

    def check_data_loaded(self, css_selector: str, timeout: int = 10) -> bool:
        """
        Check whether report data has loaded (by looking for an element).

        Args:
            css_selector: CSS selector of the element to check.
            timeout: Timeout in seconds.

        Returns:
            True if the element was found.
        """
        if not self._browser_controller:
            return False

        element = self._browser_controller.wait_for_element(css_selector, timeout=timeout)
        return element is not None

    def get_page_element_text(self, css_selector: str) -> Optional[str]:
        """
        Return the text of a page element.

        Args:
            css_selector: CSS selector of the element.

        Returns:
            The element text or None.
        """
        if not self._browser_controller:
            return None
        return self._browser_controller.get_text(css_selector)

    def execute_js(self, script: str) -> Any:
        """
        Execute JavaScript on the page.

        Args:
            script: JavaScript code.

        Returns:
            The script result.
        """
        if not self._browser_controller:
            return None
        return self._browser_controller.execute_script(script)

    def take_screenshot(self, filepath: str) -> bool:
        """
        Capture a browser screenshot.

        Args:
            filepath: Destination file path.

        Returns:
            True if the screenshot was saved.
        """
        if not self._browser_controller:
            return False
        return self._browser_controller.take_screenshot(filepath)

    # ========================================================================
    # Private methods
    # ========================================================================

    def _get_browser_pid(self) -> Optional[int]:
        """Return the browser process PID from the Selenium driver."""
        try:
            if self._browser_controller and self._browser_controller.driver:
                service = self._browser_controller.driver.service
                if hasattr(service, 'process') and service.process:
                    return service.process.pid
        except Exception:
            pass
        return None

    def _find_hwnd_by_pid(self, pid: int) -> Optional[int]:
        """
        Find a window HWND by process PID.
        Also searches child processes (a browser spawns many processes).

        Args:
            pid: Process PID.

        Returns:
            The HWND or None.
        """
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32

            # Collect PIDs - main + children
            target_pids = {pid}
            try:
                parent = psutil.Process(pid)
                for child in parent.children(recursive=True):
                    target_pids.add(child.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

            # Window enumeration callback
            found_hwnd = None

            @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
            def enum_callback(hwnd, lparam):
                nonlocal found_hwnd
                if user32.IsWindowVisible(hwnd):
                    window_pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
                    if window_pid.value in target_pids:
                        # Is this a main window (has a title)?
                        length = user32.GetWindowTextLengthW(hwnd)
                        if length > 0:
                            found_hwnd = hwnd
                            return False  # Stop searching
                return True

            user32.EnumWindows(enum_callback, 0)
            return found_hwnd

        except Exception as e:
            self.logger.debug(f"[{self.app_type}] HWND search failed: {e}")
            return None

    def _cleanup_browser(self):
        """Close the browser and release resources."""
        if self._browser_controller:
            try:
                self._browser_controller.quit()
            except Exception:
                pass
            self._browser_controller = None

    def _force_kill_process(self):
        """Force-kill the browser process."""
        pid = self.state.process_id
        if pid:
            try:
                process = psutil.Process(pid)
                for child in process.children(recursive=True):
                    try:
                        child.kill()
                    except psutil.NoSuchProcess:
                        pass
                process.kill()
                self.logger.info(f"[{self.app_type}] Force killed PID {pid}")
            except psutil.NoSuchProcess:
                pass
            except Exception as e:
                self.logger.error(f"[{self.app_type}] Force kill failed: {e}")

    def validate_report(self) -> Optional[Dict[str, Any]]:
        """
        Run report validation (if configured).

        Returns:
            A dict describing the action to take, or None if OK/disabled.
            Possible actions: "refresh_page", "restart_browser".
        """
        if not self._report_validator or not self._report_validator.is_enabled():
            return None

        if not self._report_validator.is_check_due():
            return None

        return self._report_validator.validate()

    @property
    def report_url(self) -> Optional[str]:
        """The current report URL."""
        return self._report_url

    @property
    def refresh_interval(self) -> int:
        """The refresh interval in minutes."""
        return self._refresh_interval_minutes

    @property
    def browser_controller(self) -> Optional[BrowserController]:
        """Access to the internal BrowserController (for advanced operations)."""
        return self._browser_controller

    @property
    def report_validator(self):
        """Access to the report validator."""
        return self._report_validator
