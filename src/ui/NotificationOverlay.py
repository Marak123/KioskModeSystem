"""
NotificationOverlay - Translucent on-screen messages (Tkinter overlay).

Displays messages on the kiosk TV/monitor:
    - Informational messages (e.g. "Starting system...")
    - Warnings (e.g. "No internet", "Restart in 5 minutes")
    - Errors (e.g. "Could not load report")
    - A progress bar (e.g. during startup)
    - A restart countdown

The overlay is always-on-top, translucent, and borderless.
Messages disappear automatically after a set time.
"""

import tkinter as tk
import threading
import queue
from enum import Enum
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            pass
        def info(self, msg): print(f"[INFO] NotificationOverlay: {msg}")
        def debug(self, msg): print(f"[DEBUG] NotificationOverlay: {msg}")
        def error(self, msg): print(f"[ERROR] NotificationOverlay: {msg}")


class NotificationType(Enum):
    """Notification type - determines color and icon."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"
    COUNTDOWN = "countdown"


class NotificationOverlay:
    """
    On-screen notification overlay.

    Built on Tkinter - must run on the main thread, or be given an existing
    Tk root.

    Messages are shown as semi-transparent, borderless, always-on-top windows
    at the bottom of the screen.

    Usage with an existing Tk root (recommended):
        root = tk.Tk()
        overlay = NotificationOverlay(root=root)
        overlay.show_info("System started")
        overlay.show_warning("No internet")
        root.mainloop()

    Standalone usage (creates its own root):
        overlay = NotificationOverlay()
        overlay.show_info("Test", duration=3000)
        overlay.run()  # Blocks - runs the mainloop
    """

    # Colors per notification type
    COLORS: Dict[NotificationType, Dict[str, str]] = {
        NotificationType.INFO: {
            "bg": "#1a73e8",       # Blue
            "fg": "#ffffff",
            "border": "#1557b0"
        },
        NotificationType.WARNING: {
            "bg": "#f9a825",       # Yellow/orange
            "fg": "#000000",
            "border": "#c17900"
        },
        NotificationType.ERROR: {
            "bg": "#d32f2f",       # Red
            "fg": "#ffffff",
            "border": "#9a0007"
        },
        NotificationType.SUCCESS: {
            "bg": "#2e7d32",       # Green
            "fg": "#ffffff",
            "border": "#005005"
        },
        NotificationType.COUNTDOWN: {
            "bg": "#e65100",       # Orange
            "fg": "#ffffff",
            "border": "#ac1900"
        },
    }

    # Unicode icons per type
    ICONS: Dict[NotificationType, str] = {
        NotificationType.INFO: "ℹ",       # info
        NotificationType.WARNING: "⚠",    # warning
        NotificationType.ERROR: "✖",      # cross
        NotificationType.SUCCESS: "✔",    # check
        NotificationType.COUNTDOWN: "⏱",  # timer
    }

    def __init__(self, root: Optional[tk.Tk] = None, logger=None,
                 position: str = "bottom", monitor_index: int = 0):
        """
        Args:
            root: An existing Tk root (recommended). Creates its own if None.
            logger: Optional logger.
            position: Screen position ("top", "bottom", "center").
            monitor_index: Monitor index (0 = primary).
        """
        self._owns_root = root is None
        self._root = root or tk.Tk()
        self._position = position
        self._monitor_index = monitor_index

        if logger is None:
            try:
                self.logger = Logger(module="NotificationOverlay")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        if self._owns_root:
            self._root.withdraw()

        # Message queue (thread-safe)
        self._message_queue: queue.Queue = queue.Queue()

        # Active notification windows
        self._active_windows: Dict[str, tk.Toplevel] = {}
        self._window_counter = 0

        # Persistent banner (e.g. "No internet")
        self._persistent_banner: Optional[tk.Toplevel] = None
        self._persistent_banner_id: Optional[str] = None

        # Countdown
        self._countdown_window: Optional[tk.Toplevel] = None
        self._countdown_label: Optional[tk.Label] = None
        self._countdown_remaining: int = 0

        # Startup splash
        self._splash_window: Optional[tk.Toplevel] = None
        self._splash_progress_var: Optional[tk.DoubleVar] = None
        self._splash_status_label: Optional[tk.Label] = None

        # Poll the queue every 100ms
        self._poll_queue()

    # ========================================================================
    # Public API
    # ========================================================================

    def show_info(self, message: str, duration: int = 5000):
        """Show an informational message."""
        self._enqueue("show", NotificationType.INFO, message, duration)

    def show_warning(self, message: str, duration: int = 8000):
        """Show a warning."""
        self._enqueue("show", NotificationType.WARNING, message, duration)

    def show_error(self, message: str, duration: int = 10000):
        """Show an error."""
        self._enqueue("show", NotificationType.ERROR, message, duration)

    def show_success(self, message: str, duration: int = 4000):
        """Show a success message."""
        self._enqueue("show", NotificationType.SUCCESS, message, duration)

    def show_persistent(self, message: str,
                        notification_type: NotificationType = NotificationType.WARNING,
                        banner_id: str = "default"):
        """
        Show a persistent banner (does not disappear automatically).
        Useful for "No internet", "Data stale", etc.

        Args:
            message: The text.
            notification_type: Type (color).
            banner_id: Banner ID (for later removal).
        """
        self._enqueue("persistent", notification_type, message, 0, banner_id)

    def hide_persistent(self, banner_id: str = "default"):
        """Hide a persistent banner."""
        self._enqueue("hide_persistent", None, "", 0, banner_id)

    def show_countdown(self, message: str, seconds: int,
                       on_complete: Optional[callable] = None):
        """
        Show a countdown (e.g. "Restart in X seconds").

        Args:
            message: The text (e.g. "Computer restart in").
            seconds: How many seconds to count down.
            on_complete: Callback after the countdown ends.
        """
        self._enqueue("countdown", NotificationType.COUNTDOWN,
                       message, seconds, on_complete)

    def cancel_countdown(self):
        """Cancel the active countdown."""
        self._enqueue("cancel_countdown", None, "", 0)

    def show_splash(self, title: str = "KioskMode System",
                    subtitle: str = "Starting..."):
        """
        Show the startup splash screen with a progress bar.

        Args:
            title: Title.
            subtitle: Subtitle / description.
        """
        self._enqueue("splash_show", None, title, 0, subtitle)

    def update_splash(self, progress: float, status_text: str = ""):
        """
        Update the splash screen.

        Args:
            progress: Progress 0.0 - 1.0.
            status_text: Status text.
        """
        self._enqueue("splash_update", None, status_text, 0, progress)

    def hide_splash(self):
        """Hide the splash screen."""
        self._enqueue("splash_hide", None, "", 0)

    def dismiss_all(self):
        """Close all active notifications."""
        self._enqueue("dismiss_all", None, "", 0)

    def run(self):
        """Run the mainloop (blocking). Only if the overlay is standalone."""
        if self._owns_root:
            self._root.mainloop()

    def stop(self):
        """Close the overlay and clean up resources."""
        try:
            self.dismiss_all()
            if self._owns_root and self._root:
                self._root.after(100, self._root.quit)
        except Exception:
            pass

    # ========================================================================
    # Message queue (thread-safe)
    # ========================================================================

    def _enqueue(self, action: str, ntype, message: str, duration: int,
                 extra: Any = None):
        """Add a message to the queue (safe from any thread)."""
        self._message_queue.put((action, ntype, message, duration, extra))

    def _poll_queue(self):
        """Poll the queue and run operations on the Tk main thread."""
        try:
            while not self._message_queue.empty():
                action, ntype, message, duration, extra = self._message_queue.get_nowait()

                if action == "show":
                    self._create_notification(ntype, message, duration)
                elif action == "persistent":
                    self._create_persistent_banner(ntype, message, extra)
                elif action == "hide_persistent":
                    self._destroy_persistent_banner(extra)
                elif action == "countdown":
                    self._create_countdown(message, duration, extra)
                elif action == "cancel_countdown":
                    self._destroy_countdown()
                elif action == "splash_show":
                    self._create_splash(message, extra)
                elif action == "splash_update":
                    self._update_splash_progress(extra, message)
                elif action == "splash_hide":
                    self._destroy_splash()
                elif action == "dismiss_all":
                    self._dismiss_all_windows()

        except Exception as e:
            if self.logger:
                self.logger.error(f"Queue poll error: {e}")

        # Next poll in 100ms
        try:
            self._root.after(100, self._poll_queue)
        except Exception:
            pass  # Root was destroyed

    # ========================================================================
    # Building notification windows
    # ========================================================================

    def _create_notification(self, ntype: NotificationType, message: str,
                              duration: int):
        """Build and show a notification window."""
        self._window_counter += 1
        win_id = f"notif_{self._window_counter}"

        colors = self.COLORS[ntype]
        icon = self.ICONS.get(ntype, "")

        # Window
        win = tk.Toplevel(self._root)
        win.overrideredirect(True)      # Borderless
        win.attributes("-topmost", True)  # Always on top
        win.configure(bg=colors["border"])

        # Try to set transparency (Windows)
        try:
            win.attributes("-alpha", 0.92)
        except Exception:
            pass

        # Content
        inner = tk.Frame(win, bg=colors["bg"], padx=2, pady=2)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        content_frame = tk.Frame(inner, bg=colors["bg"], padx=15, pady=10)
        content_frame.pack(fill="both", expand=True)

        # Icon + text
        text = f"{icon}  {message}" if icon else message
        label = tk.Label(
            content_frame,
            text=text,
            fg=colors["fg"],
            bg=colors["bg"],
            font=("Segoe UI", 14),
            wraplength=600,
            justify="left"
        )
        label.pack(anchor="w")

        # Position
        self._position_window(win, offset_index=len(self._active_windows))

        # Remember it
        self._active_windows[win_id] = win

        # Auto-close
        if duration > 0:
            win.after(duration, lambda: self._destroy_notification(win_id))

        if self.logger:
            self.logger.debug(f"Notification [{ntype.value}]: {message}")

    def _destroy_notification(self, win_id: str):
        """Close a notification window."""
        win = self._active_windows.pop(win_id, None)
        if win:
            try:
                win.destroy()
            except Exception:
                pass

    def _create_persistent_banner(self, ntype: NotificationType,
                                   message: str, banner_id: str):
        """Build a persistent banner at the top of the screen."""
        # Close any existing banner with the same ID
        self._destroy_persistent_banner(banner_id)

        colors = self.COLORS[ntype]
        icon = self.ICONS.get(ntype, "")

        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)

        try:
            win.attributes("-alpha", 0.95)
        except Exception:
            pass

        win.configure(bg=colors["border"])

        inner = tk.Frame(win, bg=colors["bg"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        text = f"{icon}  {message}" if icon else message
        label = tk.Label(
            inner,
            text=text,
            fg=colors["fg"],
            bg=colors["bg"],
            font=("Segoe UI", 12, "bold"),
            pady=8,
            padx=20
        )
        label.pack()

        # Banner at the top of the screen, full width
        screen_w = self._root.winfo_screenwidth()
        win.update_idletasks()
        win_h = win.winfo_reqheight()
        win.geometry(f"{screen_w}x{win_h}+0+0")

        self._active_windows[f"banner_{banner_id}"] = win
        self._persistent_banner_id = banner_id

        if self.logger:
            self.logger.debug(f"Persistent banner [{banner_id}]: {message}")

    def _destroy_persistent_banner(self, banner_id: str):
        """Remove a persistent banner."""
        key = f"banner_{banner_id}"
        win = self._active_windows.pop(key, None)
        if win:
            try:
                win.destroy()
            except Exception:
                pass

    def _create_countdown(self, message: str, seconds: int,
                           on_complete: Optional[callable]):
        """Build a countdown window."""
        self._destroy_countdown()

        self._countdown_remaining = seconds

        colors = self.COLORS[NotificationType.COUNTDOWN]

        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)

        try:
            win.attributes("-alpha", 0.95)
        except Exception:
            pass

        win.configure(bg=colors["border"])

        inner = tk.Frame(win, bg=colors["bg"], padx=3, pady=3)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        content = tk.Frame(inner, bg=colors["bg"], padx=30, pady=20)
        content.pack(fill="both", expand=True)

        # Icon
        icon_label = tk.Label(
            content, text=self.ICONS[NotificationType.COUNTDOWN],
            fg=colors["fg"], bg=colors["bg"],
            font=("Segoe UI", 36)
        )
        icon_label.pack()

        # Message
        msg_label = tk.Label(
            content, text=message,
            fg=colors["fg"], bg=colors["bg"],
            font=("Segoe UI", 16, "bold")
        )
        msg_label.pack(pady=(10, 5))

        # Counter
        self._countdown_label = tk.Label(
            content, text=str(seconds),
            fg=colors["fg"], bg=colors["bg"],
            font=("Segoe UI", 48, "bold")
        )
        self._countdown_label.pack()

        # "seconds" label
        tk.Label(
            content, text="seconds",
            fg=colors["fg"], bg=colors["bg"],
            font=("Segoe UI", 12)
        ).pack()

        self._countdown_window = win

        # Position - centered
        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        win.geometry(f"+{x}+{y}")

        # Start the countdown
        self._tick_countdown(on_complete)

    def _tick_countdown(self, on_complete: Optional[callable]):
        """One countdown tick (once per second)."""
        if not self._countdown_window or self._countdown_remaining <= 0:
            self._destroy_countdown()
            if on_complete:
                try:
                    on_complete()
                except Exception:
                    pass
            return

        self._countdown_remaining -= 1

        if self._countdown_label:
            try:
                self._countdown_label.config(text=str(self._countdown_remaining))
            except Exception:
                return

        self._countdown_window.after(1000, lambda: self._tick_countdown(on_complete))

    def _destroy_countdown(self):
        """Close the countdown window."""
        self._countdown_remaining = 0
        if self._countdown_window:
            try:
                self._countdown_window.destroy()
            except Exception:
                pass
            self._countdown_window = None
            self._countdown_label = None

    # ========================================================================
    # Splash screen
    # ========================================================================

    def _create_splash(self, title: str, subtitle: str):
        """Build a splash screen with a progress bar."""
        self._destroy_splash()

        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)

        try:
            win.attributes("-alpha", 0.95)
        except Exception:
            pass

        bg_color = "#1e1e2e"
        fg_color = "#ffffff"
        accent_color = "#1a73e8"

        win.configure(bg=bg_color)

        # Dimensions
        width = 500
        height = 200

        content = tk.Frame(win, bg=bg_color, padx=40, pady=30)
        content.pack(fill="both", expand=True)

        # Title
        tk.Label(
            content, text=title,
            fg=fg_color, bg=bg_color,
            font=("Segoe UI", 22, "bold")
        ).pack(pady=(0, 5))

        # Subtitle
        tk.Label(
            content, text=subtitle,
            fg="#aaaaaa", bg=bg_color,
            font=("Segoe UI", 11)
        ).pack(pady=(0, 20))

        # Progress bar (Canvas)
        progress_frame = tk.Frame(content, bg=bg_color)
        progress_frame.pack(fill="x")

        self._splash_progress_var = tk.DoubleVar(value=0.0)

        canvas = tk.Canvas(progress_frame, height=6, bg="#333344",
                          highlightthickness=0, bd=0)
        canvas.pack(fill="x")

        # Progress rectangle
        self._splash_progress_bar = canvas.create_rectangle(
            0, 0, 0, 6, fill=accent_color, outline=""
        )
        self._splash_canvas = canvas

        # Status text
        self._splash_status_label = tk.Label(
            content, text="Initializing...",
            fg="#888888", bg=bg_color,
            font=("Segoe UI", 9)
        )
        self._splash_status_label.pack(pady=(10, 0))

        self._splash_window = win

        # Position - centered
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 2
        win.geometry(f"{width}x{height}+{x}+{y}")

    def _update_splash_progress(self, progress: float, status_text: str):
        """Update the splash progress bar and text."""
        if not self._splash_window:
            return

        try:
            # Progress bar
            if hasattr(self, '_splash_canvas') and self._splash_canvas:
                canvas_width = self._splash_canvas.winfo_width()
                bar_width = max(0, int(canvas_width * min(progress, 1.0)))
                self._splash_canvas.coords(
                    self._splash_progress_bar,
                    0, 0, bar_width, 6
                )

            # Status text
            if status_text and self._splash_status_label:
                self._splash_status_label.config(text=status_text)

        except Exception:
            pass

    def _destroy_splash(self):
        """Close the splash screen."""
        if self._splash_window:
            try:
                self._splash_window.destroy()
            except Exception:
                pass
            self._splash_window = None
            self._splash_progress_var = None
            self._splash_status_label = None
            self._splash_canvas = None

    # ========================================================================
    # Positioning and cleanup
    # ========================================================================

    def _position_window(self, win: tk.Toplevel, offset_index: int = 0):
        """
        Position a notification window on screen.

        Args:
            win: Window to position.
            offset_index: How many notifications are already shown (Y offset).
        """
        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()

        # Screen dimensions
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()

        # X position - bottom-right corner
        x = sw - w - 20

        # Y position
        margin = 20
        offset = offset_index * (h + 10)

        if self._position == "bottom":
            y = sh - h - margin - offset
        elif self._position == "top":
            y = margin + offset
        else:  # center
            y = (sh - h) // 2

        win.geometry(f"+{x}+{y}")

    def _dismiss_all_windows(self):
        """Close all active windows."""
        for win_id in list(self._active_windows.keys()):
            win = self._active_windows.pop(win_id, None)
            if win:
                try:
                    win.destroy()
                except Exception:
                    pass

        self._destroy_countdown()
        self._destroy_splash()
