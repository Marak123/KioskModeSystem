"""
KioskStartupManager - Startup manager for background kiosk-mode helper apps.
"""

import os
import time
import psutil
import logging
from pathlib import Path
from typing import Dict, Optional

from src.config.software.services import RequiredServices
from src.core.AppLauncher import AppLauncher

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "KioskStartupManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class KioskStartupManager:
    """Starts and monitors background helper applications for kiosk mode."""

    def __init__(self, logger: logging.Logger = None):
        self.logger = Logger(module="KioskStartupManager")
        self.launcher = AppLauncher(self.logger)

    def is_process_running(self, process_name: str) -> bool:
        """Return whether a process is running."""
        process_name = process_name.lower()

        try:
            for proc in psutil.process_iter(["name"]):
                if proc.info["name"]:
                    if process_name in proc.info["name"].lower():
                        return True

        except (
            psutil.NoSuchProcess,
            psutil.AccessDenied,
            psutil.ZombieProcess,
        ):
            pass

        return False

    def resolve_path(self, service: dict) -> Optional[str]:
        """
        Resolve an application's executable path.

        Priority:
            1. An explicit "path" in the service definition
            2. Well-known default install locations for the process
        """
        # If an explicit path is provided and exists
        if service.get("path") and os.path.exists(service["path"]):
            return service["path"]

        process = service.get("process", "")

        # Fall back to well-known default locations (e.g. OneDrive)
        possible_paths = self.launcher._default_locations(process)

        return self.launcher.find_executable(possible_paths)

    def start_required_services(self) -> Dict[str, bool]:
        """Start all required background applications."""
        results = {}

        self.logger.info("=== STARTING REQUIRED SERVICES ===")

        for service in RequiredServices.REQUIRED_PROCESSES:

            name = service["name"]
            process = service["process"]

            self.logger.info(f"Checking {name}...")

            # The process is already running
            if self.is_process_running(process):
                self.logger.info(f"{name}: already running")
                results[name] = True
                continue

            # Locate the executable
            path = self.resolve_path(service)

            if not path:
                self.logger.error(f"{name}: executable not found")
                results[name] = False
                continue

            # Application arguments
            args = []

            if process.lower() == "onedrive.exe":
                args = ["/background"]

            # Start the application
            success = self.launcher.launch_app(
                name=name,
                path=path,
                args=args,
                verify_timeout=30,
            )

            results[name] = success

        self.print_summary(results)

        return results

    def monitor_services(self, interval: int = 30):
        """
        Watchdog for the kiosk helper applications.

        If an application dies -> restart it.
        """
        self.logger.info("=== STARTING WATCHDOG ===")

        while True:

            for service in RequiredServices.REQUIRED_PROCESSES:

                name = service["name"]
                process = service["process"]

                if not self.is_process_running(process):

                    self.logger.warning(
                        f"{name}: process not running -> restarting"
                    )

                    path = self.resolve_path(service)

                    if not path:
                        self.logger.error(
                            f"{name}: executable not found"
                        )
                        continue

                    args = []

                    if process.lower() == "onedrive.exe":
                        args = ["/background"]

                    self.launcher.launch_app(
                        name=name,
                        path=path,
                        args=args,
                    )

            time.sleep(interval)

    def print_summary(self, results: Dict[str, bool]):
        """Print a startup summary."""
        self.logger.info("=== STARTUP SUMMARY ===")

        for app, success in results.items():

            status = "SUCCESS" if success else "FAILED"

            self.logger.info(f"{app}: {status}")

        successful = sum(results.values())
        total = len(results)

        self.logger.info(
            f"Started successfully: {successful}/{total}"
        )


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    manager = KioskStartupManager()

    # Start the kiosk helper applications
    manager.start_required_services()

    # Watchdog monitoring
    manager.monitor_services(interval=30)
