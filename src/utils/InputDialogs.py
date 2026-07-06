"""
InputDialogs - Data-entry dialogs for kiosk mode.

All dialogs:
    - stay always-on-top (above the kiosk browser)
    - force focus via Win32 SetForegroundWindow
    - autofocus the input field
    - re-grab focus every 200ms (protection against focus theft by the browser)
"""

import tkinter as tk
from tkinter import messagebox
from typing import Optional, Dict, Any


class InputDialogs:
    """
    Dialog manager with aggressive focus enforcement.
    Kiosk-mode browsers steal focus, so we use Win32 SetForegroundWindow plus a
    repeating timer.
    """

    def __init__(self):
        self._root = None

    @property
    def root(self) -> tk.Tk:
        """Get or create the root window."""
        if self._root is None or not self._root.winfo_exists():
            self._root = tk.Tk()
            self._root.withdraw()  # Hide the main window
        return self._root

    def _center_window(self, window: tk.Toplevel, width: int, height: int):
        """Center a window on screen."""
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        window.geometry(f"{width}x{height}+{x}+{y}")

    def _force_focus_win32(self, window: tk.Toplevel):
        """Force window focus via the Win32 API (works even when another app has focus)."""
        try:
            import ctypes
            window.update_idletasks()
            hwnd = int(window.wm_frame(), 16) if window.wm_frame() else window.winfo_id()
            # Attach to the foreground thread so SetForegroundWindow works
            user32 = ctypes.windll.user32
            foreground_hwnd = user32.GetForegroundWindow()
            foreground_tid = user32.GetWindowThreadProcessId(foreground_hwnd, None)
            current_tid = user32.GetCurrentThreadId()
            if foreground_tid != current_tid:
                user32.AttachThreadInput(foreground_tid, current_tid, True)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            if foreground_tid != current_tid:
                user32.AttachThreadInput(foreground_tid, current_tid, False)
        except Exception:
            # Fallback - standard Tk focus
            try:
                window.focus_force()
                window.lift()
            except Exception:
                pass

    def _keep_focus(self, dialog: tk.Toplevel, entry: tk.Entry, remaining: int = 10):
        """
        Repeating timer that keeps focus on the dialog and entry.
        Protects against focus theft by the kiosk browser.
        Runs every 200ms for ~2 seconds.
        """
        if remaining <= 0:
            return
        try:
            if dialog.winfo_exists():
                dialog.attributes("-topmost", True)
                dialog.lift()
                self._force_focus_win32(dialog)
                entry.focus_force()
                dialog.after(200, self._keep_focus, dialog, entry, remaining - 1)
        except Exception:
            pass

    def _create_dialog(
        self, title: str, width: int = 400, height: int = 150
    ) -> tk.Toplevel:
        """Create a basic dialog window with always-on-top and forced focus."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.resizable(False, False)
        dialog.attributes("-topmost", True)
        self._center_window(dialog, width, height)
        dialog.grab_set()
        dialog.lift()
        dialog.focus_force()
        # Force focus via the Win32 API after rendering
        dialog.after(50, lambda: self._force_focus_win32(dialog))
        return dialog

    def text_input(
        self, title: str = "Input", prompt: str = "Enter value:", default: str = ""
    ) -> Optional[str]:
        """Get text input from the user. Autofocuses the entry field."""
        dialog = self._create_dialog(title)
        result = {"value": None}

        frame = tk.Frame(dialog, padx=20, pady=20)
        frame.pack(fill="both", expand=True)

        tk.Label(frame, text=prompt).pack(pady=(0, 10))
        entry = tk.Entry(frame, width=30)
        entry.insert(0, default)
        entry.pack(pady=(0, 15))

        def on_ok():
            result["value"] = entry.get()
            dialog.destroy()

        def on_cancel():
            dialog.destroy()

        button_frame = tk.Frame(frame)
        button_frame.pack()

        tk.Button(button_frame, text="OK", command=on_ok, width=10).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Button(button_frame, text="Cancel", command=on_cancel, width=10).pack(
            side=tk.LEFT
        )

        entry.bind("<Return>", lambda e: on_ok())
        dialog.bind("<Escape>", lambda e: on_cancel())

        # Aggressive autofocus - force focus every 200ms for 2s
        entry.focus_force()
        dialog.after(100, self._keep_focus, dialog, entry, 10)
        dialog.wait_window()

        return result["value"]

    def password_input(
        self, title: str = "Password", prompt: str = "Enter password:"
    ) -> Optional[str]:
        """Get a password (hidden). Autofocused so you can type right after Ctrl+Alt+H."""
        dialog = self._create_dialog(title)
        result = {"value": None}

        frame = tk.Frame(dialog, padx=20, pady=20)
        frame.pack(fill="both", expand=True)

        tk.Label(frame, text=prompt).pack(pady=(0, 10))
        entry = tk.Entry(frame, width=30, show="*")
        entry.pack(pady=(0, 15))

        def on_ok():
            result["value"] = entry.get()
            dialog.destroy()

        def on_cancel():
            dialog.destroy()

        button_frame = tk.Frame(frame)
        button_frame.pack()

        tk.Button(button_frame, text="OK", command=on_ok, width=10).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Button(button_frame, text="Cancel", command=on_cancel, width=10).pack(
            side=tk.LEFT
        )

        entry.bind("<Return>", lambda e: on_ok())
        dialog.bind("<Escape>", lambda e: on_cancel())

        # Aggressive autofocus - force focus every 200ms for 2s.
        # Lets you type the password right after Ctrl+Alt+H without clicking.
        entry.focus_force()
        dialog.after(100, self._keep_focus, dialog, entry, 10)
        dialog.wait_window()

        return result["value"]

    def confirm_dialog(
        self, title: str = "Confirm", message: str = "Are you sure?"
    ) -> bool:
        """Show a yes/no confirmation dialog with autofocus."""
        dialog = self._create_dialog(title, 350, 120)
        result = {"value": False}

        frame = tk.Frame(dialog, padx=20, pady=20)
        frame.pack(fill="both", expand=True)

        tk.Label(frame, text=message, wraplength=300).pack(pady=(0, 15))

        def on_yes():
            result["value"] = True
            dialog.destroy()

        def on_no():
            result["value"] = False
            dialog.destroy()

        button_frame = tk.Frame(frame)
        button_frame.pack()

        yes_btn = tk.Button(button_frame, text="Yes", command=on_yes, width=10)
        yes_btn.pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(button_frame, text="No", command=on_no, width=10).pack(side=tk.LEFT)

        dialog.bind("<Return>", lambda e: on_yes())
        dialog.bind("<Escape>", lambda e: on_no())

        # Focus the "Yes" button + force focus via Win32
        yes_btn.focus_force()
        dialog.after(100, self._keep_focus, dialog, yes_btn, 10)
        dialog.wait_window()
        return result["value"]

    def get_dialog_hwnd(self, dialog: tk.Toplevel) -> Optional[int]:
        """
        Get the window handle (HWND) of a dialog window.

        Args:
            dialog: Tkinter dialog window.

        Returns:
            int: Window handle, or None if not found.
        """
        try:
            # Get the window ID from tkinter (on Windows this is the HWND)
            return dialog.winfo_id()
        except Exception as e:
            print(f"Error getting dialog HWND: {e}")
            return None

    def get_root_hwnd(self) -> Optional[int]:
        """
        Get the HWND of the root window.

        Returns:
            int: Root window handle, or None if not found.
        """
        try:
            return self.root.winfo_id()
        except Exception as e:
            print(f"Error getting root HWND: {e}")
            return None

    def info(self, title: str = "Information", message: str = ""):
        """Show an information message."""
        messagebox.showinfo(title, message, parent=self.root)

    def error(self, title: str = "Error", message: str = ""):
        """Show an error message."""
        messagebox.showerror(title, message, parent=self.root)

    def warning(self, title: str = "Warning", message: str = ""):
        """Show a warning message."""
        messagebox.showwarning(title, message, parent=self.root)

    def cleanup(self):
        """Clean up resources."""
        if self._root and self._root.winfo_exists():
            self._root.quit()
            self._root.destroy()
            self._root = None


if __name__ == "__main__":
    from WindowManager import WindowManager

    dialogs = InputDialogs()
    wm = WindowManager()

    # Create a dialog
    dialog = dialogs._create_dialog("Test")
    dialog_hwnd = dialogs.get_dialog_hwnd(dialog)

    # WindowManager manages focus
    if dialog_hwnd:
        wm.manage_dialog_focus(dialog_hwnd)
