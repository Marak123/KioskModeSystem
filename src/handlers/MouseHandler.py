"""
MouseHandler - Detects a held right mouse button.

Detects the right mouse button being held for a set time (3 seconds by default)
and invokes a callback - used to switch between applications (e.g. browser <-> cameras).
"""

import time
import threading
from typing import Callable, Optional
from datetime import datetime

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            pass
        def info(self, msg): print(f"[INFO] MouseHandler: {msg}")
        def debug(self, msg): print(f"[DEBUG] MouseHandler: {msg}")
        def error(self, msg): print(f"[ERROR] MouseHandler: {msg}")


class MouseHandler:
    """
    Detects a held right mouse button.

    When the user holds the right mouse button for hold_duration seconds, the
    registered callback is invoked (e.g. to switch applications).

    Usage:
        handler = MouseHandler(hold_duration=3, callback=on_switch_app)
        handler.start()
        ...
        handler.stop()
    """

    def __init__(self, hold_duration: int = 3, callback: Optional[Callable] = None, logger=None):
        """
        Args:
            hold_duration: Hold time in seconds.
            callback: Function invoked after the hold.
            logger: Optional logger.
        """
        self.hold_duration = hold_duration
        self.callback = callback
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._mouse_listener = None

        if logger is None:
            try:
                self.logger = Logger(module="MouseHandler")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        # Button state
        self._right_pressed_time: Optional[datetime] = None
        self._callback_fired: bool = False  # Prevents firing more than once

    def start(self):
        """Start listening for the right mouse button."""
        if self._running:
            return

        self._running = True

        try:
            from pynput import mouse

            def on_click(x, y, button, pressed):
                if not self._running:
                    return False

                if button == mouse.Button.right:
                    if pressed:
                        self._right_pressed_time = datetime.now()
                        self._callback_fired = False
                        if self.logger:
                            self.logger.debug("Right mouse button pressed")
                    else:
                        self._right_pressed_time = None
                        self._callback_fired = False

            self._mouse_listener = mouse.Listener(on_click=on_click)
            self._mouse_listener.daemon = True
            self._mouse_listener.start()

            # Thread that checks the hold duration
            self._thread = threading.Thread(target=self._check_hold_loop, daemon=True)
            self._thread.start()

            if self.logger:
                self.logger.info(f"Mouse handler started (hold: {self.hold_duration}s)")

        except ImportError:
            if self.logger:
                self.logger.warning("pynput not available - mouse handler disabled")
            self._running = False

    def stop(self):
        """Stop listening."""
        self._running = False
        if self._mouse_listener:
            try:
                self._mouse_listener.stop()
            except Exception:
                pass
            self._mouse_listener = None

        if self.logger:
            self.logger.info("Mouse handler stopped")

    def _check_hold_loop(self):
        """Loop that checks whether the button has been held long enough."""
        while self._running:
            try:
                if (self._right_pressed_time
                        and not self._callback_fired):
                    elapsed = (datetime.now() - self._right_pressed_time).total_seconds()
                    if elapsed >= self.hold_duration:
                        self._callback_fired = True
                        if self.logger:
                            self.logger.info(
                                f"Right mouse held for {elapsed:.1f}s - triggering callback"
                            )
                        if self.callback:
                            try:
                                self.callback()
                            except Exception as e:
                                if self.logger:
                                    self.logger.error(f"Mouse callback error: {e}")
            except Exception:
                pass

            time.sleep(0.1)

    @property
    def is_running(self) -> bool:
        """Whether the handler is active."""
        return self._running
