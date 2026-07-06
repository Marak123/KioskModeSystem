"""
WindowManager - Windows window management for the KioskMode system.

Handles: always-on-top, moving windows between monitors, cycling window focus,
and window handle validation.
"""

import time
import ctypes
import ctypes.wintypes as wintypes
from typing import Optional, Dict, Any, List

from src.utils.Logger import Logger

try:
    import win32gui
    import win32con
    import win32api

    WINDOWS_API_AVAILABLE = True
except ImportError:
    WINDOWS_API_AVAILABLE = False


# Win32 constants (fallback when win32con is unavailable)
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
SW_MAXIMIZE = 3
SW_RESTORE = 9
SW_MINIMIZE = 6


class WindowManager:
    """
    Windows window management for the KioskMode system.

    Handles:
        - Forcing focus and always-on-top
        - Moving windows between monitors
        - Maximizing on a specific monitor
        - Cycling window focus
        - Validating window handles
    """

    def __init__(self):
        self.logger = Logger(module="WindowManager")

        if not WINDOWS_API_AVAILABLE:
            self.logger.error("Windows API not available - WindowManager disabled")

    def _is_windows_available(self) -> bool:
        """Return whether the Windows API is available."""
        return WINDOWS_API_AVAILABLE

    def force_window_focus(self, hwnd: int) -> bool:
        """
        Aggressively bring a window to the front and set always-on-top.

        Args:
            hwnd: Window handle to focus.

        Returns:
            bool: True on success.
        """
        if not self._is_windows_available() or not hwnd:
            return False

        try:
            # Check whether the window still exists
            if not win32gui.IsWindow(hwnd):
                self.logger.warning(f"Window {hwnd} no longer exists")
                return False

            # Step 1: Restore and set topmost
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOPMOST,
                0,
                0,
                0,
                0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
            )
            win32gui.BringWindowToTop(hwnd)

            # Step 2: Aggressive foreground setting
            success = self._set_foreground_aggressive(hwnd)

            # Step 3: Maximize after setting focus
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)

            if success:
                self.logger.info(f"Successfully focused window {hwnd}")
            else:
                self.logger.warning(f"Partially focused window {hwnd}")

            return True

        except Exception as e:
            self.logger.error(f"Error forcing focus on window {hwnd}: {e}")
            return False

    def _set_foreground_aggressive(self, hwnd: int) -> bool:
        """
        Aggressively set the foreground window using thread attachment.

        Args:
            hwnd: Window handle.

        Returns:
            bool: True on success.
        """
        try:
            # Get the current foreground window thread
            foreground_hwnd = win32gui.GetForegroundWindow()
            if foreground_hwnd == hwnd:
                return True  # Already focused

            foreground_thread = win32api.GetWindowThreadProcessId(foreground_hwnd)[1]
            current_thread = win32api.GetCurrentThreadId()

            # Attach threads temporarily to bypass Windows restrictions
            attached = False
            if foreground_thread != current_thread:
                try:
                    win32api.AttachThreadInput(current_thread, foreground_thread, True)
                    attached = True
                except Exception:
                    pass

            # Set the foreground window
            try:
                win32gui.SetForegroundWindow(hwnd)
                win32gui.SetActiveWindow(hwnd)
                success = True
            except Exception:
                success = False

            # Detach threads
            if attached:
                try:
                    win32api.AttachThreadInput(current_thread, foreground_thread, False)
                except Exception:
                    pass

            return success

        except Exception:
            # Fallback - simple SetForegroundWindow
            try:
                win32gui.SetForegroundWindow(hwnd)
                return True
            except Exception:
                return False

    def verify_window_focus(self, hwnd: int) -> bool:
        """
        Verify whether a window currently has focus.

        Args:
            hwnd: Window handle to check.

        Returns:
            bool: True if the window has focus.
        """
        if not self._is_windows_available():
            return False

        try:
            current_fg = win32gui.GetForegroundWindow()
            return current_fg == hwnd
        except Exception:
            return False

    def switch_window_focus(self, target_hwnd: int, current_focused_hwnd: Optional[int] = None) -> bool:
        """
        Switch focus from the current window to the target window.

        Args:
            target_hwnd: Window handle to focus.
            current_focused_hwnd: Currently focused window (detected if None).

        Returns:
            bool: True on success.
        """
        if not self._is_windows_available() or not target_hwnd:
            return False

        try:
            # Detect the current focused window if not provided
            if current_focused_hwnd is None:
                current_focused_hwnd = win32gui.GetForegroundWindow()

            # Check whether the target window exists
            if not win32gui.IsWindow(target_hwnd):
                self.logger.warning(f"Target window {target_hwnd} does not exist")
                return False

            # If already focused, nothing to do
            if current_focused_hwnd == target_hwnd:
                self.logger.info(f"Window {target_hwnd} already has focus")
                return True

            # Remove topmost from the current window (if it exists)
            if current_focused_hwnd and win32gui.IsWindow(current_focused_hwnd):
                try:
                    win32gui.SetWindowPos(
                        current_focused_hwnd,
                        win32con.HWND_NOTOPMOST,
                        0,
                        0,
                        0,
                        0,
                        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
                    )
                except Exception:
                    pass  # Ignore errors when removing topmost

            # Focus the target window
            success = self.force_window_focus(target_hwnd)

            if success:
                self.logger.info(
                    f"Successfully switched focus from {current_focused_hwnd} to {target_hwnd}"
                )
            else:
                self.logger.warning(f"Failed to switch focus to {target_hwnd}")

            return success

        except Exception as e:
            self.logger.error(f"Error switching window focus: {e}")
            return False

    def get_current_focused_window(self) -> Optional[int]:
        """
        Get the currently focused window handle.

        Returns:
            int: The focused window HWND, or None.
        """
        if not self._is_windows_available():
            return None

        try:
            return win32gui.GetForegroundWindow()
        except Exception as e:
            self.logger.error(f"Error getting current focused window: {e}")
            return None

    def cycle_window_focus(self, hwnds: List[int]) -> Optional[int]:
        """
        Cycle to the next window in the list based on the current focus.

        Args:
            hwnds: List of window handles to cycle through.

        Returns:
            int: HWND of the newly focused window, or None on failure.
        """
        if not hwnds:
            return None

        current_focused = self.get_current_focused_window()

        try:
            # Find the current window in the list
            if current_focused in hwnds:
                current_index = hwnds.index(current_focused)
                next_index = (current_index + 1) % len(hwnds)
            else:
                # If the current window is not in the list, start with the first
                next_index = 0

            next_hwnd = hwnds[next_index]

            if self.switch_window_focus(next_hwnd, current_focused):
                return next_hwnd
            else:
                return None

        except Exception as e:
            self.logger.error(f"Error cycling window focus: {e}")
            return None

    def get_window_info(self, hwnd: int) -> Dict[str, Any]:
        """
        Get information about a window.

        Args:
            hwnd: Window handle.

        Returns:
            dict: Window information.
        """
        if not hwnd or not self._is_windows_available():
            return {}

        try:
            if not win32gui.IsWindow(hwnd):
                return {"error": "Window no longer exists"}

            rect = win32gui.GetWindowRect(hwnd)
            title = win32gui.GetWindowText(hwnd)
            class_name = win32gui.GetClassName(hwnd)

            return {
                "hwnd": hwnd,
                "title": title,
                "class_name": class_name,
                "rect": {
                    "left": rect[0],
                    "top": rect[1],
                    "right": rect[2],
                    "bottom": rect[3],
                },
                "is_visible": win32gui.IsWindowVisible(hwnd),
                "is_minimized": win32gui.IsIconic(hwnd),
                "is_foreground": win32gui.GetForegroundWindow() == hwnd,
            }
        except Exception as e:
            self.logger.error(f"Error getting window info for {hwnd}: {e}")
            return {"error": str(e)}

    def validate_windows(self, hwnds: List[int]) -> List[int]:
        """
        Validate a list of window handles and return only the valid ones.

        Args:
            hwnds: List of window handles to validate.

        Returns:
            List[int]: Valid window handles.
        """
        if not self._is_windows_available():
            return []

        valid_hwnds = []
        for hwnd in hwnds:
            try:
                if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                    valid_hwnds.append(hwnd)
                else:
                    self.logger.warning(f"Invalid or invisible window: {hwnd}")
            except Exception:
                self.logger.warning(f"Error validating window: {hwnd}")

        self.logger.info(f"Validated {len(valid_hwnds)}/{len(hwnds)} windows")
        return valid_hwnds

    def manage_dialog_focus(self, dialog_hwnd: int) -> bool:
        """
        Force a dialog window to always stay on top.

        Args:
            dialog_hwnd: Dialog window handle.

        Returns:
            bool: True on success.
        """
        if not self._is_windows_available() or not dialog_hwnd:
            return False

        try:
            if not win32gui.IsWindow(dialog_hwnd):
                return False

            # Set always-on-top for the dialog
            win32gui.SetWindowPos(
                dialog_hwnd,
                win32con.HWND_TOPMOST,
                0,
                0,
                0,
                0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
            )

            # Bring to front
            win32gui.BringWindowToTop(dialog_hwnd)
            self._set_foreground_aggressive(dialog_hwnd)

            return True

        except Exception as e:
            self.logger.error(f"Error managing dialog focus: {e}")
            return False

    # ========================================================================
    # Monitor management and always-on-top
    # ========================================================================

    def move_to_monitor(self, hwnd: int, monitor_index: int) -> bool:
        """
        Move a window to the given monitor and maximize it.

        Args:
            hwnd: Window handle.
            monitor_index: Target monitor index (0-based).

        Returns:
            True on success.
        """
        if not self._is_windows_available() or not hwnd:
            return False

        try:
            from src.handlers.DualMonitors import MonitorManager
            mm = MonitorManager(logger=self.logger)
            target = mm.get_monitor(monitor_index)

            if not target:
                self.logger.warning(
                    f"Monitor {monitor_index} not found, using primary"
                )
                target = mm.get_primary_monitor()

            if not target:
                self.logger.error("No monitors detected")
                return False

            self.logger.info(
                f"Moving window {hwnd} to monitor {target.index} "
                f"({target.width}x{target.height} at {target.x},{target.y})"
            )

            # Restore the window (if minimized)
            win32gui.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.2)

            # Move the window onto the monitor
            win32gui.SetWindowPos(
                hwnd, 0,
                target.x, target.y,
                target.width, target.height,
                SWP_SHOWWINDOW,
            )
            time.sleep(0.2)

            # Maximize
            win32gui.ShowWindow(hwnd, SW_MAXIMIZE)

            self.logger.debug(f"Window {hwnd} moved to monitor {target.index}")
            return True

        except Exception as e:
            self.logger.error(f"Error moving window to monitor: {e}")
            return False

    def set_always_on_top(self, hwnd: int) -> bool:
        """
        Set a window as TOPMOST (always on top).

        Args:
            hwnd: Window handle.

        Returns:
            True on success.
        """
        if not self._is_windows_available() or not hwnd:
            return False

        try:
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_TOPMOST,
                0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
            )
            self.logger.debug(f"Window {hwnd} set to always-on-top")
            return True
        except Exception as e:
            self.logger.error(f"Error setting always-on-top: {e}")
            return False

    def remove_always_on_top(self, hwnd: int) -> bool:
        """
        Remove TOPMOST from a window.

        Args:
            hwnd: Window handle.

        Returns:
            True on success.
        """
        if not self._is_windows_available() or not hwnd:
            return False

        try:
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_NOTOPMOST,
                0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
            )
            self.logger.debug(f"Window {hwnd} removed from always-on-top")
            return True
        except Exception as e:
            self.logger.error(f"Error removing always-on-top: {e}")
            return False

    def minimize_window(self, hwnd: int) -> bool:
        """Minimize a window."""
        if not self._is_windows_available() or not hwnd:
            return False
        try:
            win32gui.ShowWindow(hwnd, SW_MINIMIZE)
            return True
        except Exception as e:
            self.logger.error(f"Error minimizing window: {e}")
            return False

    def maximize_window(self, hwnd: int) -> bool:
        """Maximize a window."""
        if not self._is_windows_available() or not hwnd:
            return False
        try:
            win32gui.ShowWindow(hwnd, SW_MAXIMIZE)
            return True
        except Exception as e:
            self.logger.error(f"Error maximizing window: {e}")
            return False

    def restore_window(self, hwnd: int) -> bool:
        """Restore a window from minimized state."""
        if not self._is_windows_available() or not hwnd:
            return False
        try:
            win32gui.ShowWindow(hwnd, SW_RESTORE)
            return True
        except Exception as e:
            self.logger.error(f"Error restoring window: {e}")
            return False

    def switch_to_app(self, show_hwnd: int, hide_hwnds: List[int]) -> bool:
        """
        Switch to a given application, hiding the others.
        Used to switch between the browser and the camera viewer.

        Args:
            show_hwnd: HWND of the window to show.
            hide_hwnds: HWNDs of the windows to hide/minimize.

        Returns:
            True on success.
        """
        if not self._is_windows_available():
            return False

        try:
            # Hide the other windows
            for hwnd in hide_hwnds:
                if hwnd and hwnd != show_hwnd:
                    self.remove_always_on_top(hwnd)
                    self.minimize_window(hwnd)

            # Show the target window
            if show_hwnd:
                self.restore_window(show_hwnd)
                self.maximize_window(show_hwnd)
                self.set_always_on_top(show_hwnd)
                self.force_window_focus(show_hwnd)

            return True
        except Exception as e:
            self.logger.error(f"Error switching app: {e}")
            return False
