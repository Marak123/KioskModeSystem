"""
KioskSecurity - Kiosk security with password protection and hotkeys
"""

import queue
from typing import Optional, Callable

from src.utils.Logger import Logger
from src.utils.InputDialogs import InputDialogs
from src.handlers.KeyboardManager import KeyboardManager
from src.ui.NotificationOverlay import NotificationOverlay, NotificationType
from src.config.software.security import SecuritySettings


class KioskSecurity:
    """Simple kiosk security with password protection."""

    def __init__(
        self,
        password_hash: Optional[str] = None,
        dialogs: Optional[InputDialogs] = None,
        keyboard_manager: Optional[KeyboardManager] = None,
        notification_overlay: Optional[NotificationOverlay] = None,
    ):
        self.logger = Logger(module="KioskSecurity")
        self._password_hash = (
            password_hash if password_hash else SecuritySettings.generate_default_password_hash()
        )
        self.dialogs = dialogs or InputDialogs()
        self.keyboard_manager = keyboard_manager or KeyboardManager()
        self._notification_overlay = notification_overlay
        self._dialog_active = False
        self._monitoring = False

        # Reference to the currently open dialog window (for focus_force)
        self._active_dialog_window = None

        # Request queue: each entry is a dict
        #   {"action": "open"|"focus", "title": str, "prompt": str,
        #    "on_success": callable, "on_cancel": callable|None}
        self._dialog_queue: queue.Queue = queue.Queue()

    # -------------------------------------------------------------------------
    # Notification helpers
    # -------------------------------------------------------------------------

    def _notify(self, message: str, notification_type: str = "info", duration: int = 5000):
        """Show a non-blocking overlay notification (falls back to logger if no overlay)."""
        if not self._notification_overlay:
            self.logger.info(f"[{notification_type.upper()}] {message}")
            return
        try:
            method_map = {
                "info":    self._notification_overlay.show_info,
                "warning": self._notification_overlay.show_warning,
                "error":   self._notification_overlay.show_error,
                "success": self._notification_overlay.show_success,
            }
            method = method_map.get(notification_type, self._notification_overlay.show_info)
            method(message, duration)
        except Exception as e:
            self.logger.error(f"Notification error: {e}")

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _verify_password(self, password: str) -> bool:
        """Verify password using SecuritySettings (shared salt and algorithm)."""
        if not password:
            return False
        return SecuritySettings.verify_password(password, self._password_hash)

    def _bring_dialog_to_front(self):
        """Bring the existing dialog window to the front."""
        if self._active_dialog_window is None:
            return
        try:
            win = self._active_dialog_window
            win.attributes("-topmost", True)
            win.lift()
            win.focus_force()
        except Exception as e:
            self.logger.debug(f"Bring to front error: {e}")

    def _show_auth_dialog(self, title: str, prompt: str,
                          on_success: Callable, on_cancel: Optional[Callable] = None):
        """
        Show the password dialog.
        - The window is always topmost - it cannot be hidden by the browser.
        - on_success() is called after a correct authorization.
        - on_cancel() is called when the user clicks Cancel (optional).
        """
        if self._dialog_active:
            return

        self._dialog_active = True

        try:
            # Get a reference to the window if InputDialogs exposes one
            self._active_dialog_window = (
                self.dialogs.get_last_window()
                if hasattr(self.dialogs, "get_last_window") else None
            )

            # Call the dialog with topmost if InputDialogs supports it
            try:
                password = self.dialogs.password_input(
                    title, prompt, topmost=True,
                )
            except TypeError:
                password = self.dialogs.password_input(title, prompt)

            if password is None:
                # The user cancelled - silently, no notification
                if on_cancel:
                    on_cancel()
                return

            if self._verify_password(password):
                self._notify("Authorization successful!", "success", duration=3000)
                on_success()
            else:
                self.logger.warning(f"Invalid admin password attempt (dialog: {title})")
                self._notify("Invalid administrator password!", "error", duration=5000)

        except Exception as e:
            self.logger.error(f"Error in auth dialog '{title}': {e}")

        finally:
            self._active_dialog_window = None
            self._dialog_active = False

    # -------------------------------------------------------------------------
    # Public API - authorization requests
    # -------------------------------------------------------------------------

    def request_auth(self, title: str, prompt: str,
                     on_success: Callable,
                     on_cancel: Optional[Callable] = None):
        """
        Enqueue an authorization request.
        If a dialog is already open, bring it to the front instead of opening a
        new window.
        Callable from any thread (thread-safe via Queue).
        """
        if self._dialog_active:
            # A dialog is already open - bring it to front, ignore the new request
            self._dialog_queue.put({
                "action": "focus",
                "title": title,
                "prompt": prompt,
                "on_success": on_success,
                "on_cancel": on_cancel,
            })
        else:
            self._dialog_queue.put({
                "action": "open",
                "title": title,
                "prompt": prompt,
                "on_success": on_success,
                "on_cancel": on_cancel,
            })

    def process_dialog_queue(self, root):
        """
        Process the dialog request queue - called periodically from the Tk main thread.
        Handles the signals:
          "open"  - open a new dialog (only when none is active)
          "focus" - bring the existing dialog to the front
        """
        try:
            open_request = None
            focus_requested = False

            while not self._dialog_queue.empty():
                item = self._dialog_queue.get_nowait()
                if item["action"] == "focus":
                    focus_requested = True
                elif item["action"] == "open":
                    # The latest open request wins (overrides older ones)
                    open_request = item

            if focus_requested and self._dialog_active:
                self._bring_dialog_to_front()
            elif open_request and not self._dialog_active:
                self._show_auth_dialog(
                    title=open_request["title"],
                    prompt=open_request["prompt"],
                    on_success=open_request["on_success"],
                    on_cancel=open_request.get("on_cancel"),
                )

        except Exception as e:
            self.logger.error(f"Queue processing error: {e}")
        finally:
            root.after(100, lambda: self.process_dialog_queue(root))

    # -------------------------------------------------------------------------
    # Monitoring (used when KioskSecurity manages its own hotkey)
    # -------------------------------------------------------------------------

    def start_monitoring(
        self,
        hotkey: str = "ctrl+alt+l",
        auth_callback: Optional[Callable[[bool], None]] = None,
    ):
        """
        Start monitoring for the security hotkey.
        Used when KioskSecurity registers its own hotkey
        (standalone mode, without KioskOrchestrator).
        """
        def _handle():
            self.request_auth(
                title="Kiosk Security",
                prompt="Enter administrator password:",
                on_success=lambda: auth_callback(True) if auth_callback else None,
                on_cancel=lambda: auth_callback(False) if auth_callback else None,
            )

        if self.keyboard_manager.start():
            success = self.keyboard_manager.add_hotkey(hotkey, _handle)
            if success:
                self._monitoring = True
                self.logger.info(f"Security monitoring started with hotkey: {hotkey}")
                return True
            else:
                self.logger.error(f"Failed to add security hotkey: {hotkey}")
                return False
        else:
            self.logger.error("Failed to start keyboard manager")
            return False

    def stop_monitoring(self):
        """Stop security monitoring."""
        if self._monitoring:
            self.keyboard_manager.stop()
            self._monitoring = False
            self.logger.info("Security monitoring stopped")

    # -------------------------------------------------------------------------
    # Other public methods
    # -------------------------------------------------------------------------

    def change_password(self) -> bool:
        """Change admin password with verification."""
        try:
            try:
                current = self.dialogs.password_input(
                    "Change Password", "Enter current password:", topmost=True,
                )
            except TypeError:
                current = self.dialogs.password_input(
                    "Change Password", "Enter current password:",
                )

            if not current or not self._verify_password(current):
                self._notify("Invalid current password!", "error", duration=6000)
                return False

            try:
                new_password = self.dialogs.password_input(
                    "Change Password", "Enter new password:", topmost=True,
                )
            except TypeError:
                new_password = self.dialogs.password_input(
                    "Change Password", "Enter new password:",
                )

            if not new_password:
                self._notify("Password change cancelled", "warning", duration=4000)
                return False

            try:
                confirm = self.dialogs.password_input(
                    "Change Password", "Confirm new password:", topmost=True,
                )
            except TypeError:
                confirm = self.dialogs.password_input(
                    "Change Password", "Confirm new password:",
                )

            if new_password != confirm:
                self._notify("Passwords do not match!", "error", duration=6000)
                return False

            self._password_hash = SecuritySettings.hash_password(new_password)
            self._notify("Password changed successfully!", "success", duration=5000)
            self.logger.info("Admin password changed")
            return True

        except Exception as e:
            self.logger.error(f"Error changing password: {e}")
            return False

    def set_password_hash(self, new_hash: str):
        """Update stored password hash programmatically."""
        self._password_hash = new_hash
        self.logger.info("Admin password hash updated")

    def is_monitoring(self) -> bool:
        """Check if security monitoring is active."""
        return self._monitoring

    def cleanup(self):
        """Clean up resources."""
        self.stop_monitoring()
        if hasattr(self.dialogs, "cleanup"):
            self.dialogs.cleanup()


if __name__ == "__main__":
    import tkinter as tk
    from src.ui.NotificationOverlay import NotificationOverlay
    from src.config.software.security import SecuritySettings

    root = tk.Tk()
    root.withdraw()

    overlay = NotificationOverlay(root=root)
    security = KioskSecurity(
        password_hash=SecuritySettings.generate_default_password_hash(),
        notification_overlay=overlay,
    )

    def on_auth_success():
        print("Authentication successful - action triggered")

    security.start_monitoring(
        auth_callback=lambda success: print(f"Authentication result: {success}")
    )
    print("Press Ctrl+Alt+L to trigger security dialog")

    root.after(100, lambda: security.process_dialog_queue(root))
    root.mainloop()