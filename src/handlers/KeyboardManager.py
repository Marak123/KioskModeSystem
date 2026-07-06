"""
KeyboardManager - Keyboard hook management for hotkeys and system key blocking.

Two independent subsystems:
    1. System key blocking (suppress=True) - blocks Alt+Tab, Win+D etc.
    2. Hotkey registration (suppress=False) - Ctrl+Alt+H, Ctrl+Alt+R etc.

Hotkeys always work regardless of whether system keys are blocked.
"""

import threading
import time
import ctypes
import ctypes.wintypes
from typing import Dict, Callable, Optional

from src.utils.Logger import Logger


class KeyboardManager:
    """
    Keyboard manager with independent blocking and hotkey subsystems.

    Usage:
        km = KeyboardManager()
        km.start()               # Full mode: block system keys + enable hotkeys
        km.start_hotkeys_only()  # Hotkey-only mode: no blocking, just hotkeys
        km.add_hotkey("ctrl+alt+h", callback)
        ...
        km.stop()
    """

    def __init__(self):
        self.active = False
        self.logger = Logger(module="KeyboardManager")
        self.custom_hotkeys: Dict[str, Callable] = {}
        self._lock = threading.Lock()
        self._keyboard_available = self._check_keyboard_library()
        self._blocking_active = False
        self._hotkeys_only = False
        self._hotkey_thread: Optional[threading.Thread] = None
        self._hotkey_stop_event = threading.Event()
        self._input_logging_active = False
        self._input_callback = None  # callable(key_char: str)

    def _check_keyboard_library(self) -> bool:
        """Check if keyboard library is available."""
        try:
            import keyboard
            return True
        except ImportError:
            self.logger.warning("keyboard library not available")
            return False
        except Exception as e:
            self.logger.warning(f"keyboard library error: {e}")
            return False

    def start(self) -> bool:
        """
        Start full keyboard management: block system keys + enable hotkeys.
        """
        if not self._keyboard_available:
            self.logger.error("keyboard library not available")
            return False

        if self.active:
            self.logger.warning("KeyboardManager already active")
            return True

        try:
            import keyboard

            # Block common system shortcuts (suppress=True prevents them)
            blocked_keys = [
                "alt+tab",
                # "alt+f4",
                "ctrl+shift+esc",
                "windows+r",
                "windows+l",
                "windows+d",
            ]

            for key_combo in blocked_keys:
                try:
                    keyboard.add_hotkey(key_combo, lambda: None, suppress=True)
                except Exception as e:
                    self.logger.debug(f"Could not block {key_combo}: {e}")

            self._blocking_active = True
            self._hotkeys_only = False
            self.active = True
            self.logger.info("KeyboardManager started (full mode: blocking + hotkeys)")
            return True

        except Exception as e:
            self.logger.error(f"Error starting KeyboardManager: {e}")
            return False

    def start_hotkeys_only(self) -> bool:
        """
        Start hotkey-only mode: no system key blocking, just hotkey registration.
        Used when --no-kiosk or block_system_keys=False.
        """
        if not self._keyboard_available:
            self.logger.error("keyboard library not available")
            return False

        if self.active:
            self.logger.warning("KeyboardManager already active")
            return True

        self._blocking_active = False
        self._hotkeys_only = True
        self.active = True
        self.logger.info("KeyboardManager started (hotkeys-only mode)")
        return True

    def stop(self):
        """Stop keyboard monitoring and remove all hooks."""
        if not self.active:
            return

        try:
            import keyboard
            keyboard.unhook_all()
        except Exception as e:
            self.logger.debug(f"keyboard unhook error: {e}")

        # Stop polling thread if running
        self._hotkey_stop_event.set()
        if self._hotkey_thread and self._hotkey_thread.is_alive():
            self._hotkey_thread.join(timeout=3)
        self._hotkey_thread = None

        self.active = False
        self._blocking_active = False
        self.custom_hotkeys.clear()
        self.logger.info("KeyboardManager stopped")

    def add_hotkey(self, key_combo: str, callback: Callable) -> bool:
        """
        Add custom hotkey. Uses suppress=False to avoid conflicts with blocking.

        Args:
            key_combo: Key combination string (e.g. "ctrl+alt+h")
            callback: Function to call when hotkey is pressed

        Returns:
            True if hotkey was registered successfully
        """
        if not self._keyboard_available or not self.active:
            self.logger.warning(
                f"Cannot add hotkey {key_combo}: "
                f"available={self._keyboard_available}, active={self.active}"
            )
            return False

        with self._lock:
            try:
                import keyboard

                def safe_callback():
                    try:
                        callback()
                    except Exception as e:
                        self.logger.error(f"Hotkey callback error for {key_combo}: {e}")

                # IMPORTANT: suppress=False for custom hotkeys
                # suppress=True would conflict with system key blocking
                keyboard.add_hotkey(
                    key_combo,
                    safe_callback,
                    suppress=False,
                    trigger_on_release=False,
                )
                self.custom_hotkeys[key_combo] = callback
                self.logger.info(f"Added hotkey: {key_combo}")
                return True

            except Exception as e:
                self.logger.error(f"Error adding hotkey {key_combo}: {e}")
                return False

    def remove_hotkey(self, key_combo: str) -> bool:
        """Remove custom hotkey."""
        if not self._keyboard_available or key_combo not in self.custom_hotkeys:
            return False

        with self._lock:
            try:
                import keyboard
                keyboard.remove_hotkey(key_combo)
                del self.custom_hotkeys[key_combo]
                self.logger.info(f"Removed hotkey: {key_combo}")
                return True
            except Exception as e:
                self.logger.error(f"Error removing hotkey {key_combo}: {e}")
                return False

    def start_input_logging(self, callback: Callable):
        """
        Start logging all keyboard input. Each printable key press calls
        callback(key_char). Used by SystemMonitor for keyboard_inputs table.

        Args:
            callback: function(key_char: str) called on each key press
        """
        if not self._keyboard_available:
            self.logger.warning("Cannot start input logging: keyboard library unavailable")
            return

        self._input_callback = callback
        if self._input_logging_active:
            return

        try:
            import keyboard

            def _on_key_event(event):
                if event.event_type != "down" or not self._input_callback:
                    return
                char = event.name
                if not char:
                    return
                # Map special keys
                if char == "space":
                    char = " "
                elif char == "enter":
                    char = "\n"
                elif char == "tab":
                    char = "\t"
                elif char == "backspace":
                    char = "\b"
                elif len(char) > 1:
                    # Skip modifier keys and other non-printable keys
                    return
                try:
                    self._input_callback(char)
                except Exception:
                    pass

            keyboard.hook(_on_key_event)
            self._input_logging_active = True
            self.logger.info("Keyboard input logging started")
        except Exception as e:
            self.logger.error(f"Error starting keyboard input logging: {e}")

    def stop_input_logging(self):
        """Stop keyboard input logging."""
        self._input_logging_active = False
        self._input_callback = None

    def is_active(self) -> bool:
        """Check if keyboard manager is active."""
        return self.active

    def is_blocking(self) -> bool:
        """Check if system key blocking is active."""
        return self._blocking_active

    def get_hotkeys(self) -> Dict[str, Callable]:
        """Get registered hotkeys."""
        return self.custom_hotkeys.copy()


if __name__ == "__main__":
    km = KeyboardManager()
    if km.start_hotkeys_only():
        km.add_hotkey("ctrl+alt+h", lambda: print("EXIT HOTKEY triggered!"))
        km.add_hotkey("ctrl+alt+r", lambda: print("RESTART HOTKEY triggered!"))
        print("Press Ctrl+Alt+H or Ctrl+Alt+R to test. Ctrl+C to exit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            km.stop()
