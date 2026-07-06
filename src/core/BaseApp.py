"""
BaseApp - Abstract base class for every managed application in KioskMode.

Defines the common interface for browsers (Firefox, Chrome, Edge) and native
applications (camera viewers). Every managed application implements these methods.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "BaseApp")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


@dataclass
class AppState:
    """
    State of a managed application.
    Tracks current status, window, monitor, and restart history.
    """
    is_running: bool = False
    hwnd: Optional[int] = None
    process_id: Optional[int] = None
    monitor_index: int = 0
    health_status: str = "unknown"  # "healthy", "unhealthy", "restarting", "stopped", "launching"
    restart_count: int = 0
    max_restart_attempts: int = 10
    last_launch_time: Optional[datetime] = None
    last_health_check: Optional[datetime] = None
    last_restart_time: Optional[datetime] = None
    error_message: Optional[str] = None
    consecutive_failures: int = 0

    def mark_launched(self):
        """Mark the application as launched."""
        self.is_running = True
        self.health_status = "healthy"
        self.last_launch_time = datetime.now()
        self.error_message = None
        self.consecutive_failures = 0

    def mark_stopped(self):
        """Mark the application as stopped."""
        self.is_running = False
        self.health_status = "stopped"
        self.hwnd = None
        self.process_id = None

    def mark_failed(self, error: str):
        """Mark the application as unhealthy."""
        self.health_status = "unhealthy"
        self.error_message = error
        self.consecutive_failures += 1

    def mark_restarting(self):
        """Mark the application as restarting."""
        self.health_status = "restarting"
        self.restart_count += 1
        self.last_restart_time = datetime.now()

    def can_restart(self) -> bool:
        """Return whether the application may still be restarted (attempt limit)."""
        return self.restart_count < self.max_restart_attempts

    def to_dict(self) -> Dict[str, Any]:
        """Convert the state to a dict (for logging/status)."""
        return {
            "is_running": self.is_running,
            "hwnd": self.hwnd,
            "process_id": self.process_id,
            "monitor_index": self.monitor_index,
            "health_status": self.health_status,
            "restart_count": self.restart_count,
            "last_launch_time": self.last_launch_time.isoformat() if self.last_launch_time else None,
            "last_health_check": self.last_health_check.isoformat() if self.last_health_check else None,
            "error_message": self.error_message,
            "consecutive_failures": self.consecutive_failures,
        }


class BaseApp(ABC):
    """
    Abstract base class for all managed applications.

    Every application (browser, camera viewer, ...) inherits from this class and
    implements the abstract methods, which lets KioskOrchestrator manage them all
    uniformly.

    Example of a new application:
        class MyCustomApp(BaseApp):
            @property
            def app_type(self) -> str:
                return "MyCustomApp"

            def launch(self) -> bool:
                # start the process
                return True

            def stop(self) -> bool:
                # stop the process
                return True

            def is_alive(self) -> bool:
                # check whether the process is alive
                return True

            def get_window_handle(self) -> Optional[int]:
                # return the window HWND
                return self.state.hwnd

            def health_check(self) -> bool:
                # check the health status
                return True
    """

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger: Optional[Logger] = None):
        """
        Initialize the base application.

        Args:
            config: Monitor/application configuration from the JSON file.
            monitor_index: Monitor index the application should be shown on.
            logger: Optional logger (a new one is created when None).
        """
        self.config = config
        self.monitor_index = monitor_index
        self.state = AppState(monitor_index=monitor_index)

        if logger is None:
            try:
                self.logger = Logger(module=self.app_type)
            except Exception:
                self.logger = Logger(module="BaseApp")
        else:
            self.logger = logger

    @property
    @abstractmethod
    def app_type(self) -> str:
        """
        Application type name (e.g. 'Firefox', 'HikViewer').
        Used for logging and identification.
        """
        pass

    @abstractmethod
    def launch(self) -> bool:
        """
        Launch the application.

        Returns:
            True if the application launched successfully.
        """
        pass

    @abstractmethod
    def stop(self) -> bool:
        """
        Stop the application (graceful shutdown).

        Returns:
            True if the application stopped successfully.
        """
        pass

    @abstractmethod
    def is_alive(self) -> bool:
        """
        Return whether the application process is running.

        Returns:
            True if the process is alive.
        """
        pass

    @abstractmethod
    def get_window_handle(self) -> Optional[int]:
        """
        Return the application window handle (HWND).

        Returns:
            The window HWND, or None if not found.
        """
        pass

    @abstractmethod
    def health_check(self) -> bool:
        """
        Check whether the application is healthy.
        Browsers: is the page loaded. Native apps: is the window visible.

        Returns:
            True if the application is healthy.
        """
        pass

    def restart(self) -> bool:
        """
        Restart the application (stop + launch).

        Returns:
            True if the restart succeeded.
        """
        if not self.state.can_restart():
            self.logger.error(
                f"[{self.app_type}] Max restart attempts ({self.state.max_restart_attempts}) reached"
            )
            return False

        self.logger.info(f"[{self.app_type}] Restarting (attempt {self.state.restart_count + 1})...")
        self.state.mark_restarting()

        try:
            self.stop()
        except Exception as e:
            self.logger.warning(f"[{self.app_type}] Error during stop: {e}")

        try:
            success = self.launch()
            if success:
                self.logger.info(f"[{self.app_type}] Restart successful")
            else:
                self.logger.error(f"[{self.app_type}] Restart failed")
            return success
        except Exception as e:
            self.logger.error(f"[{self.app_type}] Restart error: {e}")
            self.state.mark_failed(str(e))
            return False

    def get_status(self) -> Dict[str, Any]:
        """
        Return the full application status.

        Returns:
            A status dict.
        """
        return {
            "app_type": self.app_type,
            "config": self.config,
            "state": self.state.to_dict(),
        }

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} "
            f"type={self.app_type} "
            f"monitor={self.monitor_index} "
            f"status={self.state.health_status}>"
        )
