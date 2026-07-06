"""
NativeApp - Intermediate abstract class for native (non-browser) applications.

Handles applications launched as OS processes (for example a camera viewer).
Processes are managed via subprocess.Popen and windows via the Win32 API.
"""

import os
import time
import subprocess
import psutil
from abc import abstractmethod
from datetime import datetime
from typing import Optional, Dict, Any, List
from pathlib import Path

from src.core.BaseApp import BaseApp

try:
    from src.utils.Logger import Logger
except ImportError:
    Logger = None


class NativeApp(BaseApp):
    """
    Intermediate class for native applications (OS processes).

    Launches applications via subprocess.Popen and manages their windows via the
    Win32 API. Application health is verified by:
    - whether the process is alive (PID present in the process list)
    - whether the window exists and is visible

    Subclasses must implement:
        - app_type (property)
        - _get_executable_path() -> str
        - _get_launch_args() -> List[str]
        - _get_window_title_pattern() -> str  (window title to search for)
    """

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        """
        Args:
            config: Monitor/application configuration.
            monitor_index: Monitor index.
            logger: Optional logger.
        """
        super().__init__(config, monitor_index, logger)

        # Application process
        self._process: Optional[subprocess.Popen] = None

        # Launch timeout (seconds)
        self._launch_timeout: int = config.get("launch_timeout", 30)

        # How long to wait for the window to appear (seconds)
        self._window_wait_timeout: int = config.get("window_wait_timeout", 15)

    @abstractmethod
    def _get_executable_path(self) -> str:
        """
        Return the path to the application executable.

        Returns:
            Path to the .exe.
        """
        pass

    @abstractmethod
    def _get_launch_args(self) -> List[str]:
        """
        Return the list of launch arguments.

        Returns:
            List of CLI arguments.
        """
        pass

    @abstractmethod
    def _get_window_title_pattern(self) -> str:
        """
        Return the window title pattern to search for (partial match).

        Returns:
            Window title pattern.
        """
        pass

    def _get_window_class_name(self) -> Optional[str]:
        """
        Return the window class name to search for (optional).
        Override in a subclass if you know the exact window class.

        Returns:
            Window class name, or None (search by title).
        """
        return None

    def _get_process_name(self) -> str:
        """
        Return the process name to monitor.

        Returns:
            Process name (e.g. 'HikvisionViewer.exe').
        """
        return Path(self._get_executable_path()).name

    def launch(self) -> bool:
        """
        Launch the native application as a subprocess.

        Returns:
            True if the application started and its window was found.
        """
        exe_path = self._get_executable_path()
        self.logger.info(f"[{self.app_type}] Launching: {exe_path}")
        self.state.health_status = "launching"

        # Verify the file exists
        if not Path(exe_path).exists():
            error_msg = f"Executable not found: {exe_path}"
            self.logger.error(f"[{self.app_type}] {error_msg}")
            self.state.mark_failed(error_msg)
            return False

        try:
            # Build the command
            cmd = [exe_path] + self._get_launch_args()
            self.logger.info(f"[{self.app_type}] Command: {' '.join(cmd)}")

            # Launch in a new process group (CREATE_NEW_PROCESS_GROUP) so the whole
            # tree can be killed via psutil children(recursive=True). DETACHED_PROCESS
            # keeps the parent console free.
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            )

            self.state.process_id = self._process.pid
            self.logger.info(f"[{self.app_type}] Process started (PID: {self._process.pid})")

            # Wait for the process to appear
            if not self._wait_for_process():
                self.state.mark_failed("Process did not start")
                return False

            # Wait for the window to appear
            hwnd = self._wait_for_window()
            if hwnd:
                self.state.hwnd = hwnd
                self.state.mark_launched()
                self.logger.info(
                    f"[{self.app_type}] Launch complete (PID: {self.state.process_id}, HWND: {hwnd})"
                )
                return True
            else:
                self.logger.warning(
                    f"[{self.app_type}] Window not found, but process is running"
                )
                self.state.mark_launched()
                return True

        except Exception as e:
            error_msg = f"Launch failed: {e}"
            self.logger.error(f"[{self.app_type}] {error_msg}")
            self.state.mark_failed(error_msg)
            return False

    def stop(self) -> bool:
        """
        Stop the native application.
        Kills the entire process tree (main process + all children). This is
        important for viewers that spawn child processes (e.g. a config window
        plus a camera window).

        Returns:
            True if the application was stopped.
        """
        self.logger.info(f"[{self.app_type}] Stopping...")

        # 1. Kill the whole process tree by PID (parent + children)
        if self.state.process_id:
            try:
                parent = psutil.Process(self.state.process_id)
                children = parent.children(recursive=True)

                # Terminate children first, then the parent
                for child in children:
                    try:
                        self.logger.debug(f"[{self.app_type}] Terminating child PID {child.pid} ({child.name()})")
                        child.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

                try:
                    parent.terminate()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

                # Wait for graceful termination
                gone, alive = psutil.wait_procs([parent] + children, timeout=5)

                # Force-kill any survivors
                for p in alive:
                    try:
                        self.logger.debug(f"[{self.app_type}] Force killing PID {p.pid}")
                        p.kill()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            except Exception as e:
                self.logger.debug(f"[{self.app_type}] PID tree kill error: {e}")

        # 2. Clean up the subprocess handle
        if self._process:
            try:
                self._process.kill()
            except Exception:
                pass

        # 3. Fallback: taskkill by process name (catches orphaned processes)
        self._kill_by_process_name()

        self._process = None
        self.state.mark_stopped()
        self.logger.info(f"[{self.app_type}] Stopped")
        return True

    def is_alive(self) -> bool:
        """
        Return whether the application process is alive.

        Returns:
            True if the process exists in the system.
        """
        # Check by PID
        if self.state.process_id:
            try:
                proc = psutil.Process(self.state.process_id)
                return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        # Fallback - check by process name
        return self._is_process_running_by_name()

    def get_window_handle(self) -> Optional[int]:
        """
        Return the application window HWND.
        Tries to find the window by title or class.

        Returns:
            The HWND or None.
        """
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32

            title_pattern = self._get_window_title_pattern().lower()
            class_name = self._get_window_class_name()
            found_hwnd = None

            @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
            def enum_callback(hwnd, lparam):
                nonlocal found_hwnd
                if not user32.IsWindowVisible(hwnd):
                    return True

                # Check the window title
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    window_title = buffer.value.lower()

                    if title_pattern in window_title:
                        found_hwnd = hwnd
                        return False

                # Check the window class (if provided)
                if class_name:
                    class_buffer = ctypes.create_unicode_buffer(256)
                    user32.GetClassNameW(hwnd, class_buffer, 256)
                    if class_buffer.value == class_name:
                        found_hwnd = hwnd
                        return False

                return True

            user32.EnumWindows(enum_callback, 0)

            if found_hwnd:
                self.state.hwnd = found_hwnd
            return found_hwnd

        except Exception as e:
            self.logger.debug(f"[{self.app_type}] HWND search failed: {e}")
            return None

    def health_check(self) -> bool:
        """
        Check the native application's health.
        Verifies: the process is alive and the window exists.

        Returns:
            True if the application is healthy.
        """
        self.state.last_health_check = datetime.now()

        # Check the process
        if not self.is_alive():
            self.state.mark_failed("Process not alive")
            return False

        # Check the window
        hwnd = self.get_window_handle()
        if hwnd:
            self.state.health_status = "healthy"
            self.state.error_message = None
            self.state.consecutive_failures = 0
            return True
        else:
            self.state.mark_failed("Window not found")
            return False

    # ========================================================================
    # Private methods
    # ========================================================================

    def _wait_for_process(self) -> bool:
        """Wait until the process appears in the system."""
        process_name = self._get_process_name().lower()
        start_time = time.time()

        while time.time() - start_time < self._launch_timeout:
            try:
                for proc in psutil.process_iter(["name"]):
                    if proc.info["name"] and process_name in proc.info["name"].lower():
                        self.state.process_id = proc.pid
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            time.sleep(0.5)

        return False

    def _wait_for_window(self) -> Optional[int]:
        """Wait until the application window appears."""
        start_time = time.time()

        while time.time() - start_time < self._window_wait_timeout:
            hwnd = self.get_window_handle()
            if hwnd:
                return hwnd
            time.sleep(0.5)

        return None

    def _is_process_running_by_name(self) -> bool:
        """Return whether a process with the given name is running."""
        process_name = self._get_process_name().lower()
        try:
            for proc in psutil.process_iter(["name"]):
                if proc.info["name"] and process_name in proc.info["name"].lower():
                    return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return False

    def _kill_by_process_name(self) -> bool:
        """Force-kill every process matching this application's executable name."""
        process_name = self._get_process_name()
        if not process_name.lower().endswith(".exe"):
            process_name += ".exe"

        os.system(f"taskkill /F /T /IM {process_name}")
        return True
