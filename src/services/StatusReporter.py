"""
StatusReporter - Periodic status reporting to a shared/synced folder and HTTP server.

Writes a JSON status file for each computer to a shared location, and posts the
status to an HTTP monitoring server (if configured).

File format: <HOSTNAME>.status.json
Location: configurable path (e.g. a network share, or a cloud-synced folder)
"""

import json
import socket
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable, List

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "StatusReporter")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class StatusReporter:
    """
    Periodically writes a JSON status file to a shared folder and posts it to an
    HTTP server.

    The file contains:
        - hostname, timestamp, uptime
        - the state of each application (healthy/unhealthy/stopped)
        - network state (internet, servers)
        - system metrics (CPU, RAM)
        - last-restart information
        - errors and warnings
    """

    DEFAULT_REPORT_INTERVAL = 60

    def __init__(self, config: Dict[str, Any] = None, logger=None,
                 status_provider: Optional[Callable[[], Dict[str, Any]]] = None):
        self.config = config or {}
        self.status_provider = status_provider

        if logger is None:
            try:
                self.logger = Logger(module="StatusReporter")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        self._hostname = socket.gethostname()

        # Status dir (always has a fallback)
        self._status_dir = self._resolve_status_dir()
        self._status_file = self._status_dir / f"{self._hostname}.status.json" if self._status_dir else None

        # Report interval
        self._report_interval = self.config.get(
            "report_interval_seconds", self.DEFAULT_REPORT_INTERVAL
        )

        # State
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_report_time: Optional[datetime] = None
        self._consecutive_write_failures = 0
        self._max_write_failures = 10

        # HTTP Server (optional)
        self._server_url = self.config.get("server_url")
        self._server_available = True  # Assume available until proven otherwise
        self._server_check_interval = 60  # Re-check unavailable server every 60s
        self._last_server_fail_time: Optional[datetime] = None

        # Internal state
        self._start_time = datetime.now()
        self._errors: List[Dict[str, str]] = []
        self._sent_error_count = 0  # Track which errors have been sent
        self._max_errors = 50

    def start(self):
        """Start periodic status reporting."""
        if self._running:
            return

        self._log("info", f"StatusReporter init: hostname={self._hostname}, "
                  f"server_url={self._server_url}, status_dir={self._status_dir}, "
                  f"interval={self._report_interval}s")

        if not self._status_dir and not self._server_url:
            self._log("warning",
                       "Status directory and server_url not configured - reporter disabled. "
                       "Set 'status.server_url' in host config to enable server reporting.")
            return

        # Test the server connection at startup
        if self._server_url:
            self._test_server_connection()

        self._running = True
        self._thread = threading.Thread(target=self._report_loop, daemon=True)
        self._thread.start()

        destinations = []
        if self._status_dir:
            destinations.append(f"file: {self._status_dir}")
        if self._server_url:
            destinations.append(f"server: {self._server_url}")
        else:
            self._log("info", "Server URL not configured - status will NOT be sent to server. "
                      "Set 'status.server_url' in host config.")
        self._log("info", f"Status reporter started ({', '.join(destinations)}, "
                  f"interval: {self._report_interval}s)")

    def _test_server_connection(self):
        """Test the server connection at startup (informational)."""
        try:
            import urllib.request
            url = f"{self._server_url.rstrip('/')}/api/stats"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    self._log("info", f"Server connection test OK: {self._server_url}")
                    self._server_available = True
                    return
        except Exception as e:
            self._log("warning", f"Server connection test FAILED: {self._server_url} -> {e}")
            self._log("warning", "Status will be saved to file and retried on server every 60s")
            self._server_available = False
            self._last_server_fail_time = datetime.now()

    def stop(self):
        """Stop reporting and write the final status."""
        self._running = False

        try:
            self._write_status(shutting_down=True, force_server=True)
        except Exception as e:
            self._log("warning", f"Final shutdown status write failed: {e}")

        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

        self._log("info", "Status reporter stopped")

    def write_now(self):
        """Force an immediate status write."""
        try:
            self._write_status()
        except Exception as e:
            self._log("error", f"Forced status write failed: {e}")

    def add_error(self, source: str, message: str, severity: str = "error"):
        """
        Add an error to the list (shown in the status file and sent to the server).

        Args:
            source: Error source (e.g. "Firefox", "NetworkManager").
            message: Error text.
            severity: Severity: "error", "warning", "critical".
        """
        error_entry = {
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "message": message,
            "severity": severity,
        }
        self._errors.append(error_entry)

        if len(self._errors) > self._max_errors:
            # Keep track of how many we've "lost" from the front
            removed = len(self._errors) - self._max_errors
            self._errors = self._errors[-self._max_errors:]
            self._sent_error_count = max(0, self._sent_error_count - removed)

        # Log locally too
        self._log("debug", f"Error recorded: [{severity}] {source}: {message}")

    def get_status_file_path(self) -> Optional[str]:
        return str(self._status_file) if self._status_file else None

    def get_reporter_status(self) -> Dict[str, Any]:
        return {
            "running": self._running,
            "status_dir": str(self._status_dir) if self._status_dir else None,
            "status_file": str(self._status_file) if self._status_file else None,
            "server_url": self._server_url,
            "server_available": self._server_available,
            "last_report_time": self._last_report_time.isoformat() if self._last_report_time else None,
            "report_interval_seconds": self._report_interval,
            "consecutive_write_failures": self._consecutive_write_failures,
            "error_count": len(self._errors),
            "unsent_errors": len(self._errors) - self._sent_error_count,
        }

    # ========================================================================
    # Private methods
    # ========================================================================

    def _resolve_status_dir(self) -> Optional[Path]:
        """Resolve the status directory path."""
        config_path = self.config.get("status_dir")
        if config_path:
            return Path(config_path)

        try:
            from SoftwareConfiguration import NetworkSettings
            if hasattr(NetworkSettings, "STATUS_SERVER_PATH"):
                return Path(NetworkSettings.STATUS_SERVER_PATH)
        except ImportError:
            pass

        try:
            from SoftwareConfiguration import GlobalSettings
            return GlobalSettings.DATA_DIR / "status"
        except ImportError:
            project_dir = Path(__file__).parent.parent.parent
            return project_dir / "data" / "status"

    def _report_loop(self):
        """Main reporting loop."""
        # First report immediately
        try:
            self._write_status()
            self._log("info", f"Initial status report written "
                      f"(file={self._status_file is not None}, "
                      f"server={self._server_url is not None and self._server_available})")
        except Exception as e:
            self._log("warning", f"Initial status write failed: {e}")

        while self._running:
            # Wait, but stay interruptible
            for _ in range(int(self._report_interval)):
                if not self._running:
                    return
                time.sleep(1)

            try:
                self._write_status()
            except Exception as e:
                self._consecutive_write_failures += 1
                if self._consecutive_write_failures <= 3 or self._consecutive_write_failures % 10 == 0:
                    self._log("error",
                              f"Status write failed ({self._consecutive_write_failures}x): {e}")

    def _write_status(self, shutting_down: bool = False, force_server: bool = False):
        """
        Collect the status, write it to a JSON file, and post it to the HTTP server.

        Args:
            shutting_down: Whether the system is shutting down.
            force_server: Force the server send (skips the availability check).
                          Used at shutdown to ALWAYS send shutting_down.
        """
        status = self._build_status(shutting_down)

        # 1. Save to file (always)
        file_ok = False
        if self._status_file:
            try:
                self._status_dir.mkdir(parents=True, exist_ok=True)
                tmp_file = self._status_file.with_suffix(".tmp")
                with open(tmp_file, "w", encoding="utf-8") as f:
                    json.dump(status, f, indent=2, ensure_ascii=False, default=str)
                tmp_file.replace(self._status_file)
                file_ok = True
            except Exception as e:
                self._log("warning", f"File write failed: {e}")

        # 2. Send to HTTP server (if configured)
        server_ok = False
        if self._server_url:
            server_ok = self._send_to_server(status, force=force_server)

            # 3. Send unsent errors to server
            if server_ok:
                self._send_unsent_errors()
        elif self._consecutive_write_failures == 0:
            # Log once that the server is not configured
            self._log("debug", "No server_url configured, skipping server send")

        self._last_report_time = datetime.now()
        if file_ok or server_ok:
            self._consecutive_write_failures = 0

    def _send_to_server(self, status: Dict[str, Any], force: bool = False) -> bool:
        """Send the status to the HTTP server. Returns True on success.

        Args:
            force: Skip the server availability check (shutdown, critical status).
        """
        # If the server was unavailable, check periodically (unless force=True)
        if not force and not self._server_available and self._last_server_fail_time:
            elapsed = (datetime.now() - self._last_server_fail_time).total_seconds()
            if elapsed < self._server_check_interval:
                return False  # Don't hammer the unavailable server
            self._log("debug", f"Retrying server after {elapsed:.0f}s...")

        try:
            import urllib.request
            import urllib.error

            url = f"{self._server_url.rstrip('/')}/api/status"
            data = json.dumps(status, ensure_ascii=False, default=str).encode("utf-8")

            self._log("debug", f"Sending status to {url} ({len(data)} bytes)")

            req = urllib.request.Request(
                url, data=data,
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    if not self._server_available:
                        self._log("info", f"Status server connection restored: {url}")
                    self._server_available = True
                    self._last_server_fail_time = None
                    self._log("debug", f"Status sent OK to server ({len(data)} bytes)")
                    return True
                else:
                    self._log("warning", f"Server returned HTTP {resp.status}")

        except Exception as e:
            if self._server_available:
                self._log("warning", f"Status server unreachable: {url} -> {e}")
            else:
                self._log("debug", f"Server still unreachable: {e}")
            self._server_available = False
            self._last_server_fail_time = datetime.now()

        return False

    def _send_unsent_errors(self):
        """Send errors that have not yet been sent to the server."""
        if not self._server_available or not self._server_url:
            return

        unsent = self._errors[self._sent_error_count:]
        if not unsent:
            return

        try:
            import urllib.request
            url = f"{self._server_url.rstrip('/')}/api/error"

            for error in unsent:
                error_data = {
                    "hostname": self._hostname,
                    **error
                }
                data = json.dumps(error_data, ensure_ascii=False, default=str).encode("utf-8")
                req = urllib.request.Request(
                    url, data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST"
                )
                try:
                    urllib.request.urlopen(req, timeout=3)
                    self._sent_error_count += 1
                except Exception:
                    break  # Server unavailable, stop trying

        except Exception:
            pass

    def _build_status(self, shutting_down: bool = False) -> Dict[str, Any]:
        """Build the full status dictionary."""
        now = datetime.now()
        uptime_seconds = (now - self._start_time).total_seconds()

        status: Dict[str, Any] = {
            "hostname": self._hostname,
            "timestamp": now.isoformat(),
            "uptime_seconds": int(uptime_seconds),
            "uptime_human": self._format_uptime(uptime_seconds),
            "system_state": "shutting_down" if shutting_down else "running",
            "kiosk_version": self._get_app_version()
        }

        # Status from provider (apps, network, etc.)
        if self.status_provider:
            try:
                provider_status = self.status_provider()
                if isinstance(provider_status, dict):
                    status.update(provider_status)
            except Exception as e:
                status["status_provider_error"] = str(e)

        # System metrics
        status["system_metrics"] = self._collect_basic_metrics()

        # Recent errors (last 10)
        status["recent_errors"] = self._errors[-10:]

        # Reporter info
        status["reporter"] = {
            "last_successful_write": self._last_report_time.isoformat() if self._last_report_time else None,
            "write_failures": self._consecutive_write_failures,
            "server_available": self._server_available,
            "server_url": self._server_url,
        }

        return status

    def _collect_basic_metrics(self) -> Dict[str, Any]:
        """Collect basic system metrics."""
        metrics: Dict[str, Any] = {}

        try:
            import psutil

            # cpu_percent(interval=0) returns the value since the last call.
            # The first call always returns 0.0, so we use a short interval=0.1
            # on the first call.
            cpu = psutil.cpu_percent(interval=0)
            if cpu == 0.0 and not hasattr(self, '_cpu_initialized'):
                cpu = psutil.cpu_percent(interval=0.1)
                self._cpu_initialized = True
            metrics["cpu_percent"] = cpu

            memory = psutil.virtual_memory()
            metrics["memory_percent"] = memory.percent
            metrics["memory_used_mb"] = round(memory.used / 1024 / 1024)
            metrics["memory_total_mb"] = round(memory.total / 1024 / 1024)

            try:
                disk = psutil.disk_usage("C:\\")
                metrics["disk_c_percent"] = disk.percent
                metrics["disk_c_free_gb"] = round(disk.free / 1024 / 1024 / 1024, 1)
            except Exception:
                pass

        except ImportError:
            metrics["note"] = "psutil not available"

        return metrics

    @staticmethod
    def _format_uptime(seconds: float) -> str:
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        minutes = int((seconds % 3600) // 60)

        parts = []
        if days > 0:
            parts.append(f"{days}d")
        if hours > 0:
            parts.append(f"{hours}h")
        parts.append(f"{minutes}m")

        return " ".join(parts)

    @staticmethod
    def _get_app_version() -> str:
        try:
            from SoftwareConfiguration import GlobalSettings
            return getattr(GlobalSettings, "APP_VERSION", "unknown")
        except ImportError:
            return "unknown"

    def _log(self, level: str, msg: str):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
