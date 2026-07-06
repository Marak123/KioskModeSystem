"""
AppLauncher - Simple, functional helper for starting background applications.

Used to launch the optional background helper processes defined in
RequiredServices (for example a cloud-sync client), with basic verification that
each process actually started.
"""

import subprocess
import os
import time
import psutil
import logging
from typing import List, Optional
from pathlib import Path

from src.utils.Logger import Logger
from src.config.software.services import RequiredServices


class AppLauncher:
    """Launches and verifies background helper applications."""

    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = Logger(module="AppLauncher")

    def launch_app(
        self,
        name: str,
        path: str,
        args: Optional[List[str]] = None,
        verify_timeout: int = 30,
    ) -> bool:
        """
        Launch an application and verify that it started.

        Args:
            name: Application name (for logging).
            path: Path to the executable.
            args: Optional argument list.
            verify_timeout: Timeout in seconds for start verification.

        Returns:
            True if the application launched and was verified.
        """
        self.logger.info(f"Launching {name}...")

        # Verify the file exists
        if not os.path.exists(path):
            self.logger.error(f"{name}: File not found at {path}")
            return False

        try:
            # Launch the application
            cmd = [path]
            if args:
                cmd.extend(args)
                self.logger.debug(f"{name}: Starting with args: {' '.join(args)}")

            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.logger.info(f"{name}: Process started")

            # Verify the process started
            if self._verify_process_running(name, path, verify_timeout):
                self.logger.info(f"{name}: Successfully launched and verified")
                return True
            else:
                self.logger.warning(f"{name}: Started but verification failed")
                return False

        except Exception as e:
            self.logger.error(f"{name}: Failed to start - {str(e)}")
            return False

    def _verify_process_running(
        self, app_name: str, app_path: str, timeout: int
    ) -> bool:
        """Return whether the application process is running."""
        process_name = Path(app_path).stem.lower()
        self.logger.debug(
            f"{app_name}: Waiting for process '{process_name}' (timeout: {timeout}s)"
        )

        start_time = time.time()
        last_log_time = 0

        while time.time() - start_time < timeout:
            try:
                # Scan running processes
                for proc in psutil.process_iter(["name"]):
                    if proc.info["name"] and process_name in proc.info["name"].lower():
                        elapsed = time.time() - start_time
                        self.logger.debug(
                            f"{app_name}: Process found after {elapsed:.1f}s"
                        )
                        return True

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

            # Log every 10 seconds
            elapsed = time.time() - start_time
            if elapsed - last_log_time >= 10:
                self.logger.debug(f"{app_name}: Still waiting... ({elapsed:.0f}s)")
                last_log_time = elapsed

            time.sleep(1)

        return False

    def find_executable(self, paths: List[str]) -> Optional[str]:
        """
        Return the first existing path from a list.

        Args:
            paths: Candidate paths to check.

        Returns:
            The first existing path, or None.
        """
        for path in paths:
            if path and os.path.exists(path):
                return path
        return None

    @staticmethod
    def _default_locations(process_name: str) -> List[str]:
        """
        Return likely install locations for a given process name.

        Covers a couple of common cloud-sync clients so they can be located
        without an explicit "path" in the configuration.
        """
        username = os.environ.get("USERNAME", os.environ.get("USER", ""))
        local = os.environ.get("LOCALAPPDATA", f"C:\\Users\\{username}\\AppData\\Local")
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")

        known = {
            "onedrive.exe": [
                os.path.join(local, "Microsoft", "OneDrive", "OneDrive.exe"),
                os.path.join(program_files, "Microsoft OneDrive", "OneDrive.exe"),
            ],
        }
        return known.get(process_name.lower(), [])


def launch_startup_apps(logger: Optional[logging.Logger] = None) -> dict:
    """
    Launch the background helper applications defined in RequiredServices.

    Each entry is launched if its executable can be located, either via an
    explicit "path" or via a few well-known default install locations.

    Args:
        logger: Optional logger.

    Returns:
        dict: Launch results, {'app_name': bool}.
    """
    launcher = AppLauncher(logger)
    results = {}

    for service in RequiredServices.REQUIRED_PROCESSES:
        name = service.get("name", service.get("process", "unknown"))
        process = service.get("process", "")

        # Build the candidate path list: explicit path first, then defaults
        candidates: List[str] = []
        if service.get("path"):
            candidates.append(service["path"])
        candidates.extend(launcher._default_locations(process))

        exe_path = launcher.find_executable(candidates)
        if exe_path:
            launcher.logger.debug(f"{name} found at: {exe_path}")
            # Start cloud-sync clients in the background where supported
            args = ["/background"] if process.lower() == "onedrive.exe" else None
            results[name] = launcher.launch_app(name, exe_path, args)
        else:
            launcher.logger.warning(f"{name} not found in expected locations")
            results[name] = False

    # Summary
    successful = sum(results.values())
    total = len(results)
    launcher.logger.info(
        f"Startup completed: {successful}/{total} applications launched successfully"
    )

    return results


# Example usage
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    logger = logging.getLogger(__name__)

    results = launch_startup_apps(logger)

    print("\nResults:")
    for app, success in results.items():
        status = "SUCCESS" if success else "FAILED"
        print(f"  {app}: {status}")
