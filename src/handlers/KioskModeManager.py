"""
KioskModeManager - Manages kiosk mode (kill/restore explorer.exe).

Responsibilities:
    - Kill explorer.exe when entering kiosk mode
    - Restore explorer.exe when exiting kiosk mode
    - Report the current kiosk-mode state
"""

import subprocess
import psutil
from typing import Optional

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "KioskModeManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class KioskModeManager:
    """
    Manages kiosk mode:
        - Enter: kills explorer.exe (removes the taskbar, Start menu, desktop)
        - Exit: starts explorer.exe (restores the normal environment)

    NOTE: Killing explorer.exe hides the taskbar and desktop, but background
    processes keep running.
    """

    def __init__(self, logger=None):
        if logger is None:
            try:
                self.logger = Logger(module="KioskModeManager")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        self._explorer_was_running: bool = False
        self._is_in_kiosk_mode: bool = False

    def enter_kiosk_mode(self) -> bool:
        """
        Enter kiosk mode - kill explorer.exe.

        Returns:
            True if kiosk mode was enabled successfully.
        """
        self._log("info", "Entering kiosk mode...")

        try:
            self._explorer_was_running = self._is_explorer_running()

            if self._explorer_was_running:
                self._kill_explorer()
                self._is_in_kiosk_mode = True
                self._log("info", "Kiosk mode entered - explorer.exe killed")
            else:
                self._is_in_kiosk_mode = True
                self._log("info", "Kiosk mode entered - explorer.exe was not running")

            return True

        except Exception as e:
            self._log("error", f"Failed to enter kiosk mode: {e}")
            return False

    def exit_kiosk_mode(self) -> bool:
        """
        Exit kiosk mode - restore explorer.exe.

        Returns:
            True if kiosk mode was disabled successfully.
        """
        self._log("info", "Exiting kiosk mode...")

        try:
            if self._explorer_was_running or not self._is_explorer_running():
                self._start_explorer()
                self._log("info", "Kiosk mode exited - explorer.exe restored")

            self._is_in_kiosk_mode = False
            return True

        except Exception as e:
            self._log("error", f"Failed to exit kiosk mode: {e}")
            # Emergency attempt to start explorer.exe
            try:
                self._start_explorer()
            except Exception:
                pass
            return False

    @property
    def is_kiosk_mode(self) -> bool:
        """Whether the system is in kiosk mode."""
        return self._is_in_kiosk_mode

    def _is_explorer_running(self) -> bool:
        """Return whether explorer.exe is running."""
        try:
            for proc in psutil.process_iter(["name"]):
                if proc.info["name"] and proc.info["name"].lower() == "explorer.exe":
                    return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return False

    def _kill_explorer(self):
        """Kill explorer.exe."""
        try:
            result = subprocess.run(
                ["taskkill", "/F", "/IM", "explorer.exe"],
                capture_output=True, text=True, timeout=10
            )
            self._log("debug", f"taskkill result: {result.stdout.strip()}")
        except subprocess.TimeoutExpired:
            self._log("warning", "taskkill timeout")
        except Exception as e:
            self._log("error", f"Error killing explorer: {e}")

    def _start_explorer(self):
        """Start explorer.exe."""
        try:
            subprocess.Popen(
                ["explorer.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._log("debug", "explorer.exe started")
        except Exception as e:
            self._log("error", f"Error starting explorer: {e}")

    def _log(self, level: str, msg: str):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
