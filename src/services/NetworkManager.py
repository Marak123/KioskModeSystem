"""
NetworkManager - Network connectivity management and WiFi fallback.

Checks internet connectivity and configured servers, and can automatically
switch to WiFi when the Ethernet link is unavailable.
"""

import subprocess
import threading
import time
import socket
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime
from src.config.software.network import NetworkSettings

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "NetworkManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class NetworkManager:
    """
    Manages network connectivity.

    Features:
        - Internet checks (ping)
        - Checks of specific configured servers
        - WiFi fallback when Ethernet is unavailable
        - Periodic background monitoring
        - Callbacks on connection loss/restore
    """

    # Hosts used to check internet connectivity
    DEFAULT_CHECK_HOSTS = NetworkSettings.INTERNET_CHECK_HOSTS or ["8.8.8.8"]

    def __init__(self, config: Dict[str, Any] = None, logger=None,
                 on_connection_lost: Optional[Callable] = None,
                 on_connection_restored: Optional[Callable] = None):
        """
        Args:
            config: Network configuration from ConfigLoader.
            on_connection_lost: Callback invoked when the connection is lost.
            on_connection_restored: Callback invoked when the connection returns.
        """
        self.config = config or {}
        self.on_connection_lost = on_connection_lost
        self.on_connection_restored = on_connection_restored

        if logger is None:
            try:
                self.logger = Logger(module="NetworkManager")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        # State
        self._is_connected = True
        self._fail_count = 0
        self._max_fail_count = 5
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Intervals (seconds)
        self._check_interval = self.config.get("internet_check_interval_seconds", 30)
        self._fail_check_interval = 10  # Faster checks while failing

        # WiFi
        self._wifi_enabled = self.config.get("wifi_fallback_enabled", False)
        self._wifi_ssid = self.config.get("wifi_ssid")

    def ensure_connectivity(self) -> bool:
        """
        Check connectivity at system startup.
        If Ethernet is down, try the WiFi fallback.

        Returns:
            True if any connection is available.
        """
        self._log("info", "Checking network connectivity...")

        # Check the internet
        if self.check_internet():
            self._log("info", "Internet connection: OK")
            self._is_connected = True
            return True

        self._log("warning", "No internet connection detected")

        # Check Ethernet
        if not self._check_ethernet_status():
            self._log("warning", "Ethernet adapter is disconnected")

            # Try WiFi fallback
            if self._wifi_enabled and self._wifi_ssid:
                self._log("info", f"Attempting WiFi fallback (SSID: {self._wifi_ssid})...")
                if self._enable_wifi_fallback():
                    # Wait for the connection
                    for i in range(15):
                        time.sleep(2)
                        if self.check_internet():
                            self._log("info", "WiFi connection established")
                            self._is_connected = True
                            return True
                    self._log("error", "WiFi connection timeout")
                else:
                    self._log("error", "WiFi fallback failed")
            else:
                self._log("debug", "WiFi fallback not configured")

        self._is_connected = False
        return False

    def check_internet(self, timeout: int = 3) -> bool:
        """
        Check internet connectivity (ping the configured hosts).

        Args:
            timeout: Timeout in seconds.

        Returns:
            True if the internet is reachable.
        """
        for host in self.DEFAULT_CHECK_HOSTS:
            try:
                result = subprocess.run(
                    ["ping", "-n", "1", "-w", str(timeout * 1000), host],
                    capture_output=True, timeout=timeout + 2
                )
                if result.returncode == 0:
                    return True
            except (subprocess.TimeoutExpired, Exception):
                continue

        return False

    def check_server(self, host: str, port: int = 80, timeout: int = 5) -> bool:
        """
        Check connectivity to a specific server.

        Args:
            host: IP address or hostname.
            port: Port.
            timeout: Timeout in seconds.

        Returns:
            True if the server is reachable.
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception:
            return False

    def check_all_servers(self) -> Dict[str, bool]:
        """
        Check every configured server.
        Respects the server_check_enabled toggle from the configuration.

        Returns:
            Dict: {"My Server": True, "Camera Recorder": False, ...}
        """
        # Is the server check enabled?
        if not self.config.get("server_check_enabled", True):
            self._log("debug", "Server check disabled in config")
            return {}

        results = {}

        # Servers from the configuration
        server_checks = self.config.get("server_checks", [])
        for server in server_checks:
            name = server.get("name", server.get("host", "unknown"))
            host = server.get("host", "")
            port = server.get("port", 80)
            results[name] = self.check_server(host, port)

        return results

    def start_monitoring(self):
        """Start periodic background network checks."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self._thread.start()
        self._log("info", f"Network monitoring started (interval: {self._check_interval}s)")

    def stop(self):
        """Stop monitoring."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        self._log("info", "Network monitoring stopped")

    @property
    def is_connected(self) -> bool:
        """Whether the internet is reachable."""
        return self._is_connected

    # ========================================================================
    # Private methods
    # ========================================================================

    def _monitoring_loop(self):
        """Network monitoring loop."""
        while self._running:
            try:
                was_connected = self._is_connected
                self._is_connected = self.check_internet()

                if self._is_connected:
                    if not was_connected:
                        self._log("info", "Internet connection restored")
                        self._fail_count = 0
                        if self.on_connection_restored:
                            try:
                                self.on_connection_restored()
                            except Exception as e:
                                self._log("error", f"Restored callback error: {e}")

                    interval = self._check_interval
                else:
                    self._fail_count += 1
                    self._log("warning",
                              f"Internet check failed ({self._fail_count}/{self._max_fail_count})")

                    if self._fail_count >= self._max_fail_count and was_connected:
                        self._log("error", "Internet connection lost!")
                        if self.on_connection_lost:
                            try:
                                self.on_connection_lost()
                            except Exception as e:
                                self._log("error", f"Lost callback error: {e}")

                    interval = self._fail_check_interval

            except Exception as e:
                self._log("error", f"Monitoring error: {e}")
                interval = self._check_interval

            # Wait, but stay interruptible
            for _ in range(int(interval)):
                if not self._running:
                    return
                time.sleep(1)

    def _check_ethernet_status(self) -> bool:
        """Return whether the Ethernet adapter is connected."""
        try:
            import psutil
            net_ifs = psutil.net_if_stats()
            for name, stats in net_ifs.items():
                name_lower = name.lower()
                if ("ethernet" in name_lower or "eth" in name_lower
                        or "local area" in name_lower):
                    if stats.isup:
                        return True
        except Exception:
            pass

        # Fallback - netsh
        try:
            result = subprocess.run(
                ["netsh", "interface", "show", "interface"],
                capture_output=True, text=True, timeout=5
            )
            for line in result.stdout.splitlines():
                if "Ethernet" in line and "Connected" in line:
                    return True
        except Exception:
            pass

        return False

    def _enable_wifi_fallback(self) -> bool:
        """Enable the WiFi adapter and connect to the SSID."""
        try:
            # Enable the WiFi adapter
            subprocess.run(
                ["netsh", "interface", "set", "interface", "Wi-Fi", "admin=enable"],
                capture_output=True, timeout=10
            )
            time.sleep(2)

            # Connect to the SSID
            if self._wifi_ssid:
                result = subprocess.run(
                    ["netsh", "wlan", "connect", f"name={self._wifi_ssid}"],
                    capture_output=True, text=True, timeout=10
                )
                self._log("debug", f"WiFi connect result: {result.stdout.strip()}")
                return result.returncode == 0

        except Exception as e:
            self._log("error", f"WiFi fallback error: {e}")

        return False

    def _log(self, level: str, msg: str):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)
