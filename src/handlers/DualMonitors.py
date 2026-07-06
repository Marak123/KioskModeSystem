"""
MonitorManager - Monitor detection and resolution-change tracking.

Uses the Win32 API (EnumDisplayMonitors, GetMonitorInfo) to enumerate connected
monitors. Tracks resolution changes (e.g. a TV powering off can change the
resolution from 1920x1080 to 1280x720).
"""

import ctypes
import ctypes.wintypes as wintypes
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict
from datetime import datetime

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "MonitorManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


@dataclass
class MonitorInfo:
    """Information about a connected monitor."""
    index: int
    name: str
    x: int
    y: int
    width: int
    height: int
    is_primary: bool

    @property
    def rect(self) -> Tuple[int, int, int, int]:
        """Return (x, y, width, height)."""
        return (self.x, self.y, self.width, self.height)

    @property
    def resolution(self) -> Tuple[int, int]:
        """Return (width, height)."""
        return (self.width, self.height)

    def __repr__(self) -> str:
        primary_str = " [PRIMARY]" if self.is_primary else ""
        return (
            f"Monitor({self.index}: {self.name} "
            f"{self.width}x{self.height} "
            f"at ({self.x},{self.y}){primary_str})"
        )


class MonitorManager:
    """
    Manages monitor detection and resolution-change tracking.

    Used by KioskOrchestrator to:
        - Detect connected monitors at startup
        - Map applications to monitors
        - Detect resolution changes (TV on/off)
    """

    # Resolution comparison tolerance (pixels).
    # Windows DPI scaling can report e.g. 1919x1079 instead of 1920x1080.
    RESOLUTION_TOLERANCE = 5

    def __init__(self, logger=None):
        if logger is None:
            try:
                self.logger = Logger(module="MonitorManager")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        # Monitor cache
        self._monitors: List[MonitorInfo] = []
        self._last_snapshot: List[MonitorInfo] = []
        self._last_check_time: Optional[datetime] = None
        self._initialized = False  # First-detection flag

        # Initial detection
        self.refresh_monitors()
        # After the first detection, set snapshot = current state
        # (so the first check does not report a false change)
        self._last_snapshot = list(self._monitors)
        self._initialized = True

    def _log(self, level: str, msg: str):
        if self.logger:
            getattr(self.logger, level, self.logger.info)(msg)

    def refresh_monitors(self) -> List[MonitorInfo]:
        """
        Refresh the list of connected monitors via the Win32 API.

        Returns:
            List of MonitorInfo.
        """
        self._last_snapshot = list(self._monitors)
        self._monitors = []

        try:
            monitors_data = []

            # Callback for EnumDisplayMonitors
            @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                                ctypes.POINTER(wintypes.RECT), ctypes.c_double)
            def monitor_enum_callback(hmonitor, hdc, lprect, lparam):
                monitors_data.append(hmonitor)
                return 1

            # Enumerate monitors
            ctypes.windll.user32.EnumDisplayMonitors(
                None, None, monitor_enum_callback, 0
            )

            # Get the details of each monitor
            for idx, hmonitor in enumerate(monitors_data):
                info = self._get_monitor_info(hmonitor, idx)
                if info:
                    self._monitors.append(info)

            self._last_check_time = datetime.now()

            self._log("info", f"Detected {len(self._monitors)} monitor(s)")
            for mon in self._monitors:
                self._log("debug", f"  {mon}")

        except Exception as e:
            self._log("error", f"Error detecting monitors: {e}")
            # Fallback - use GetSystemMetrics
            self._fallback_detection()

        return self._monitors

    def _get_monitor_info(self, hmonitor: int, index: int) -> Optional[MonitorInfo]:
        """Get monitor details from the Win32 API."""
        try:
            # MONITORINFOEX structure
            class MONITORINFOEX(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                    ("szDevice", wintypes.WCHAR * 32),
                ]

            mi = MONITORINFOEX()
            mi.cbSize = ctypes.sizeof(MONITORINFOEX)

            if ctypes.windll.user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
                rc = mi.rcMonitor
                is_primary = bool(mi.dwFlags & 1)  # MONITORINFOF_PRIMARY = 1

                return MonitorInfo(
                    index=index,
                    name=mi.szDevice.strip("\x00"),
                    x=rc.left,
                    y=rc.top,
                    width=rc.right - rc.left,
                    height=rc.bottom - rc.top,
                    is_primary=is_primary,
                )
        except Exception as e:
            self._log("error", f"Error getting monitor {index} info: {e}")

        return None

    def _fallback_detection(self):
        """Fallback - detect at least the primary monitor via GetSystemMetrics."""
        try:
            user32 = ctypes.windll.user32
            width = user32.GetSystemMetrics(0)  # SM_CXSCREEN
            height = user32.GetSystemMetrics(1)  # SM_CYSCREEN

            self._monitors = [MonitorInfo(
                index=0,
                name="PRIMARY",
                x=0, y=0,
                width=width, height=height,
                is_primary=True,
            )]
            self._log("warning", f"Fallback: detected primary monitor {width}x{height}")
        except Exception:
            self._monitors = []

    def get_monitors(self) -> List[MonitorInfo]:
        """Return the list of detected monitors."""
        return list(self._monitors)

    def get_monitor(self, index: int) -> Optional[MonitorInfo]:
        """
        Get a monitor by index.

        Args:
            index: Monitor index (0-based).

        Returns:
            MonitorInfo or None.
        """
        for mon in self._monitors:
            if mon.index == index:
                return mon
        return None

    def get_primary_monitor(self) -> Optional[MonitorInfo]:
        """Return the primary monitor."""
        for mon in self._monitors:
            if mon.is_primary:
                return mon
        return self._monitors[0] if self._monitors else None

    def get_monitor_count(self) -> int:
        """Return the number of connected monitors."""
        return len(self._monitors)

    def _resolution_similar(self, res_a: Tuple[int, int], res_b: Tuple[int, int]) -> bool:
        """
        Compare two resolutions with tolerance.
        Windows DPI scaling can report e.g. 1919x1079 instead of 1920x1080.
        Small differences (<= RESOLUTION_TOLERANCE px) are ignored.
        """
        return (
            abs(res_a[0] - res_b[0]) <= self.RESOLUTION_TOLERANCE
            and abs(res_a[1] - res_b[1]) <= self.RESOLUTION_TOLERANCE
        )

    def has_resolution_changed(self) -> bool:
        """
        Check whether any monitor's resolution changed since the last refresh.

        Typical scenario: a TV powering off changes the resolution from
        1920x1080 to 1280x720, or vice versa.

        Compares monitors by device name (not enumeration order), with tolerance
        for small DPI differences (+/-5px).

        Returns:
            True if a meaningful resolution change was detected.
        """
        old_monitors = list(self._last_snapshot)  # copy in case of modification
        self.refresh_monitors()
        new_monitors = self._monitors

        # No data to compare against (e.g. the first check)
        if not old_monitors:
            return False

        # A change in monitor count is a meaningful change
        if len(old_monitors) != len(new_monitors):
            self._log("info",
                       f"Monitor count changed: {len(old_monitors)} -> {len(new_monitors)}")
            return True

        # Map by device name (a stable identifier, e.g. "\\.\DISPLAY1")
        old_by_name = {m.name: m for m in old_monitors}
        new_by_name = {m.name: m for m in new_monitors}

        # Compare monitors with the same names
        for name, old_mon in old_by_name.items():
            new_mon = new_by_name.get(name)
            if not new_mon:
                # Monitor gone (the set changed) - but count is the same?
                # The identifier may have changed - fall back to index comparison
                self._log("debug",
                           f"Monitor '{name}' not found in new set, "
                           f"old names={list(old_by_name.keys())}, "
                           f"new names={list(new_by_name.keys())}")
                continue

            if not self._resolution_similar(old_mon.resolution, new_mon.resolution):
                self._log("info",
                           f"Monitor '{name}' (idx {old_mon.index}) resolution changed: "
                           f"{old_mon.width}x{old_mon.height} -> "
                           f"{new_mon.width}x{new_mon.height}")
                return True

        return False

    def get_resolution_changes(self) -> List[Dict]:
        """
        Return the details of resolution changes (snapshot vs current).
        Matches monitors by device name with DPI tolerance.

        Returns:
            List of changes: [{"monitor": "DISPLAY1", "old": (1920,1080), "new": (1280,720)}]
        """
        changes = []
        old_map = {m.name: m for m in self._last_snapshot}
        new_map = {m.name: m for m in self._monitors}

        all_names = set(old_map.keys()) | set(new_map.keys())

        for name in all_names:
            old = old_map.get(name)
            new = new_map.get(name)

            if old and new:
                if not self._resolution_similar(old.resolution, new.resolution):
                    changes.append({
                        "monitor": name,
                        "index": new.index,
                        "old_resolution": old.resolution,
                        "new_resolution": new.resolution,
                    })
            elif old and not new:
                changes.append({
                    "monitor": name,
                    "index": old.index,
                    "old_resolution": old.resolution,
                    "new_resolution": None,
                    "disconnected": True,
                })
            elif new and not old:
                changes.append({
                    "monitor": name,
                    "index": new.index,
                    "old_resolution": None,
                    "new_resolution": new.resolution,
                    "connected": True,
                })

        return changes

    def take_snapshot(self):
        """Save the current monitor state as a snapshot for comparison."""
        self._last_snapshot = list(self._monitors)
