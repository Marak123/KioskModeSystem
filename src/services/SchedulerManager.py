"""
SchedulerManager - Scheduled system operations.

Handles:
    - Scheduled computer restart at a set time (default 02:00)
    - Detecting a pending Windows Update reboot
    - Checking the Edge / msedgedriver version match
    - A pre-restart callback (for cleanup)
"""

import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Callable, List

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "SchedulerManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class SchedulerManager:
    """
    Manages scheduled system operations.

    Features:
        - Automatic computer restart at a configurable time
        - Detecting a pending Windows Update reboot
        - Checking the Edge / msedgedriver version match
        - Pre-restart warnings with a configurable lead time
        - An on_before_restart callback for cleanup

    Usage:
        scheduler = SchedulerManager(
            config=schedule_config,
            on_before_restart=cleanup_callback,
            on_restart_warning=warning_callback
        )
        scheduler.start()
        ...
        scheduler.stop()
    """

    def __init__(self, config: Dict[str, Any] = None, logger=None,
                 on_before_restart: Optional[Callable] = None,
                 on_restart_warning: Optional[Callable[[int], None]] = None):
        """
        Args:
            config: Schedule configuration from ConfigLoader.
            on_before_restart: Callback invoked just before the restart (cleanup).
            on_restart_warning: Callback with the number of seconds until restart.
        """
        self.config = config or {}
        self.on_before_restart = on_before_restart
        self.on_restart_warning = on_restart_warning

        if logger is None:
            try:
                self.logger = Logger(module="SchedulerManager")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        # Restart configuration
        self._restart_enabled = self.config.get("restart_enabled", True)
        self._restart_hour = self.config.get("restart_hour", 2)
        self._restart_minute = self.config.get("restart_minute", 0)
        self._restart_days = self.config.get("restart_days", None)  # None = every day
        self._warning_seconds = self.config.get("restart_warning_seconds", 300)
        self._countdown_seconds = self.config.get("restart_countdown_seconds", 60)

        # State
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._restart_triggered_today = False
        self._last_check_date: Optional[str] = None

    def start(self):
        """Start the scheduler in a background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._thread.start()
        self._log("info", f"Scheduler started (restart at {self._restart_hour:02d}:{self._restart_minute:02d})")

    def stop(self):
        """Stop the scheduler."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        self._log("info", "Scheduler stopped")

    def check_windows_update_pending(self) -> bool:
        """
        Check whether Windows Update is waiting for a reboot.

        Checks the registry key:
            HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired

        Returns:
            True if a reboot is required by Windows Update.
        """
        try:
            result = subprocess.run(
                ["reg", "query",
                 r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"],
                capture_output=True, text=True, timeout=5
            )
            # The key exists = a reboot is required
            return result.returncode == 0
        except Exception as e:
            self._log("debug", f"Windows Update check error: {e}")
            return False

    def check_edge_driver_compatibility(self) -> Dict[str, Any]:
        """
        Check whether the Edge version matches the msedgedriver version.

        Returns:
            Dict with keys:
                - compatible: bool
                - edge_version: str or None
                - driver_version: str or None
                - message: str
        """
        import re

        result = {
            "compatible": True,
            "edge_version": None,
            "driver_version": None,
            "message": "OK"
        }

        try:
            # Edge version from the registry
            edge_result = subprocess.run(
                ["reg", "query",
                 r"HKLM\SOFTWARE\Microsoft\Edge\BLBeacon",
                 "/v", "version"],
                capture_output=True, text=True, timeout=5
            )
            edge_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", edge_result.stdout)
            if edge_match:
                result["edge_version"] = edge_match.group(1)

            # msedgedriver version
            try:
                from SoftwareConfiguration import GlobalSettings
                driver_path = str(GlobalSettings.EDGE_DRIVER)
            except ImportError:
                driver_path = "bin/msedgedriver.exe"

            if os.path.exists(driver_path):
                driver_result = subprocess.run(
                    [driver_path, "--version"],
                    capture_output=True, text=True, timeout=5
                )
                driver_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", driver_result.stdout)
                if driver_match:
                    result["driver_version"] = driver_match.group(1)
            else:
                result["message"] = f"Driver not found: {driver_path}"
                return result

            # Compare major versions
            if result["edge_version"] and result["driver_version"]:
                edge_major = result["edge_version"].split(".")[0]
                driver_major = result["driver_version"].split(".")[0]

                if edge_major != driver_major:
                    result["compatible"] = False
                    result["message"] = (
                        f"Version mismatch! Edge: {result['edge_version']} "
                        f"(major: {edge_major}), "
                        f"Driver: {result['driver_version']} "
                        f"(major: {driver_major})"
                    )
                    self._log("warning", result["message"])
                else:
                    result["message"] = "OK"

        except Exception as e:
            self._log("debug", f"Edge driver check error: {e}")
            result["message"] = f"Check failed: {e}"

        return result

    def trigger_restart(self, delay_seconds: int = 0, reason: str = "Scheduled restart"):
        """
        Initiate a computer restart.

        Args:
            delay_seconds: Delay in seconds (0 = immediate).
            reason: Restart reason (for logs).
        """
        self._log("info", f"Restart triggered: {reason} (delay: {delay_seconds}s)")

        # Cleanup callback
        if self.on_before_restart:
            try:
                self.on_before_restart()
            except Exception as e:
                self._log("error", f"Pre-restart callback error: {e}")

        try:
            # shutdown /r /t <seconds> /c "reason" /f
            cmd = ["shutdown", "/r", "/t", str(delay_seconds), "/f"]
            if reason:
                cmd.extend(["/c", reason])

            subprocess.run(cmd, capture_output=True, timeout=10)
            self._log("info", f"Restart command issued (delay: {delay_seconds}s)")

        except Exception as e:
            self._log("error", f"Restart command failed: {e}")

    def cancel_restart(self):
        """Cancel a scheduled restart (shutdown /a)."""
        try:
            subprocess.run(["shutdown", "/a"], capture_output=True, timeout=5)
            self._log("info", "Scheduled restart cancelled")
        except Exception as e:
            self._log("debug", f"Cancel restart error: {e}")

    def get_next_restart_time(self) -> Optional[datetime]:
        """
        Compute the time of the next scheduled restart.

        Returns:
            The next restart datetime, or None if disabled.
        """
        if not self._restart_enabled:
            return None

        now = datetime.now()
        target = now.replace(
            hour=self._restart_hour,
            minute=self._restart_minute,
            second=0,
            microsecond=0
        )

        # If the time has already passed today, schedule for tomorrow
        if target <= now:
            target += timedelta(days=1)

        # Check the days of week (if configured)
        if self._restart_days is not None:
            while target.weekday() not in self._restart_days:
                target += timedelta(days=1)

        return target

    def get_status(self) -> Dict[str, Any]:
        """Return the current scheduler status."""
        next_restart = self.get_next_restart_time()

        return {
            "running": self._running,
            "restart_enabled": self._restart_enabled,
            "restart_time": f"{self._restart_hour:02d}:{self._restart_minute:02d}",
            "next_restart": next_restart.isoformat() if next_restart else None,
            "restart_triggered_today": self._restart_triggered_today,
            "windows_update_pending": self.check_windows_update_pending()
        }

    # ========================================================================
    # Private methods
    # ========================================================================

    def _scheduler_loop(self):
        """Main scheduler loop - checks every 30 seconds."""
        while self._running:
            try:
                now = datetime.now()
                today_str = now.strftime("%Y-%m-%d")

                # Reset the flag on a new day
                if self._last_check_date != today_str:
                    self._restart_triggered_today = False
                    self._last_check_date = today_str

                if self._restart_enabled and not self._restart_triggered_today:
                    self._check_scheduled_restart(now)

            except Exception as e:
                self._log("error", f"Scheduler loop error: {e}")

            # Wait, but stay interruptible
            for _ in range(30):
                if not self._running:
                    return
                time.sleep(1)

    def _check_scheduled_restart(self, now: datetime):
        """Check whether it is time for the scheduled restart."""
        target_hour = self._restart_hour
        target_minute = self._restart_minute

        # Check the days of week
        if self._restart_days is not None:
            if now.weekday() not in self._restart_days:
                return

        # Seconds until the restart
        target_today = now.replace(
            hour=target_hour,
            minute=target_minute,
            second=0,
            microsecond=0
        )
        seconds_to_restart = (target_today - now).total_seconds()

        # Pre-restart warning
        if 0 < seconds_to_restart <= self._warning_seconds:
            if self.on_restart_warning:
                try:
                    self.on_restart_warning(int(seconds_to_restart))
                except Exception as e:
                    self._log("error", f"Restart warning callback error: {e}")

        # Time to restart (a 2-minute window so it is not missed)
        if -120 <= seconds_to_restart <= 0:
            self._restart_triggered_today = True
            self._log("info",
                       f"Scheduled restart time reached "
                       f"({target_hour:02d}:{target_minute:02d})")

            # Countdown
            if self._countdown_seconds > 0:
                self._log("info", f"Restart in {self._countdown_seconds} seconds...")
                if self.on_restart_warning:
                    try:
                        self.on_restart_warning(self._countdown_seconds)
                    except Exception:
                        pass

            self.trigger_restart(
                delay_seconds=self._countdown_seconds,
                reason=f"Scheduled daily restart at {target_hour:02d}:{target_minute:02d}"
            )

    def _log(self, level: str, msg: str):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
