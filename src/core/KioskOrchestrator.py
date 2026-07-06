"""
KioskOrchestrator - Main coordinator of the KioskMode system.

Responsibilities:
    - Initialize and start the whole system
    - Manage application lifecycle (start, watchdog, restart)
    - Coordinate background services (network, scheduler, status, monitoring)
    - Handle hotkeys and application switching
    - Kiosk mode (kill explorer, block keys)
    - Splash screen and on-screen notifications
    - Graceful shutdown
"""

import sys
import time
import threading
import tkinter as tk
from datetime import datetime
from typing import Dict, Any, Optional, List

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "KioskOrchestrator")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class KioskOrchestrator:
    """
    Main coordinator of the KioskMode system.

    Manages the entire system lifecycle:
        1. Startup: splash screen -> load configuration -> check network ->
           launch applications -> kiosk mode -> start background services
        2. Runtime: watchdog (health check + restart), hotkey handling,
           application switching, notifications
        3. Shutdown: stop services -> stop applications ->
           restore explorer.exe -> cleanup

    Threading model:
        - Main thread: Tkinter event loop (dialogs and notifications)
        - Daemon threads: watchdog, network monitor, scheduler,
          status reporter, system monitor, mouse handler
    """

    # Fast alive-check interval (seconds) - detects closed windows
    ALIVE_CHECK_INTERVAL = 3

    # Full health-check interval (seconds) - checks the page, data, refresh
    HEALTH_CHECK_INTERVAL = 60

    # Resolution-check interval (seconds)
    RESOLUTION_CHECK_INTERVAL = 120

    def __init__(self):
        self.logger = Logger(module="KioskOrchestrator")
        self.logger.info("=" * 60)
        self.logger.info("KioskMode System starting...")
        self.logger.info("=" * 60)

        # State
        self._running = False
        self._shutdown_requested = False
        self._start_time = datetime.now()

        # Tkinter root (main thread)
        self._root: Optional[tk.Tk] = None

        # Components (initialized in _initialize())
        self._config_loader = None
        self._config: Dict[str, Any] = {}

        # Applications
        self._apps: List = []
        self._active_app_index: int = 0  # Which application is currently visible

        # Window and monitor management
        self._window_manager = None
        self._monitor_manager = None

        # Kiosk mode
        self._kiosk_manager = None
        self._keyboard_manager = None
        self._mouse_handler = None

        # Security (password authorization)
        self._kiosk_security = None

        # Background services
        self._network_manager = None
        self._scheduler_manager = None
        self._status_reporter = None
        self._system_monitor = None

        # UI
        self._notification_overlay = None
        self._shutdown_overlay = None

    def run(self):
        """
        Entry point - starts the whole system.
        Blocks on the Tkinter mainloop.
        """
        try:
            # Initialize the Tkinter root (must be on the main thread)
            self._root = tk.Tk()
            self._root.withdraw()  # Hide the main window
            self._root.protocol("WM_DELETE_WINDOW", self._on_close)

            # Full system initialization
            self._initialize()

            # Run the mainloop (blocks)
            self._running = True
            self.logger.info("Entering Tkinter mainloop...")
            self._root.mainloop()

        except Exception as e:
            self.logger.error(f"Fatal error: {e}")
            import traceback
            self.logger.error(traceback.format_exc())

        finally:
            self._shutdown()

    def _initialize(self):
        """
        Full system initialization - called once at startup.
        """
        total_steps = 8
        step = 0

        # 1. Splash screen
        step += 1
        self._init_notification_overlay()
        self._show_splash("KioskMode System", "Initializing...")
        self._update_splash(step / total_steps, "Loading configuration...")

        # 2. Configuration
        step += 1
        self._load_configuration()
        self._update_splash(step / total_steps, "Checking network...")

        # 3. Network
        step += 1
        self._init_network()
        self._update_splash(step / total_steps, "Detecting monitors...")

        # 4. Monitors
        step += 1
        self._init_monitors()
        self._update_splash(step / total_steps, "Launching applications...")

        # 5. Applications
        step += 1
        self._launch_applications()
        self._update_splash(step / total_steps, "Configuring kiosk mode...")

        # 6. Kiosk mode
        step += 1
        self._init_kiosk_mode()
        self._update_splash(step / total_steps, "Starting services...")

        # 7. Background services
        step += 1
        self._init_background_services()
        self._update_splash(step / total_steps, "Finalizing...")

        # 8. Finalization
        step += 1
        self._start_watchdog()
        self._update_splash(1.0, "System ready!")

        # Close the splash after a moment
        if self._root:
            self._root.after(1500, self._hide_splash)

        self.logger.info("=" * 60)
        self.logger.info("KioskMode System initialized successfully")
        self.logger.info(f"  Apps: {len(self._apps)}")
        self.logger.info(f"  Monitors: {self._monitor_manager.get_monitor_count() if self._monitor_manager else '?'}")
        self.logger.info("=" * 60)

    # ========================================================================
    # Component initialization
    # ========================================================================

    def _load_configuration(self):
        """Load configuration from the JSON files."""
        self.logger.info("Loading configuration...")

        try:
            from src.config.ConfigLoader import ConfigLoader

            self._config_loader = ConfigLoader()
            self._config = self._config_loader.load_config()

            self.logger.info(f"Configuration loaded for {self._config_loader.hostname}")

        except Exception as e:
            self.logger.error(f"Failed to load configuration: {e}")
            self._config = {}

    def _init_notification_overlay(self):
        """Initialize the notification system."""
        try:
            from src.ui.NotificationOverlay import NotificationOverlay
            self._notification_overlay = NotificationOverlay(
                root=self._root,
                logger=self.logger
            )
        except Exception as e:
            self.logger.warning(f"Notification overlay init failed: {e}")

    def _init_network(self):
        """Check the network and initialize the NetworkManager."""
        network_config = self._config.get("network", {})

        if not network_config.get("internet_check_enabled", True):
            self.logger.info("Network checks disabled in config")
            return

        try:
            from src.services.NetworkManager import NetworkManager

            self._network_manager = NetworkManager(
                config=network_config,
                logger=self.logger,
                on_connection_lost=self._on_connection_lost,
                on_connection_restored=self._on_connection_restored,
            )

            # Check connectivity at startup
            if self._network_manager.ensure_connectivity():
                self.logger.info("Network connectivity: OK")
            else:
                self.logger.warning("No network connectivity at startup")
                self._show_notification(
                    "No internet connection",
                    notification_type="warning",
                    persistent=True,
                    banner_id="no_internet"
                )

        except Exception as e:
            self.logger.error(f"Network init failed: {e}")

    def _init_monitors(self):
        """Detect the connected monitors."""
        try:
            from src.handlers.DualMonitors import MonitorManager
            self._monitor_manager = MonitorManager(logger=self.logger)

            monitors = self._monitor_manager.get_monitors()
            self.logger.info(f"Detected {len(monitors)} monitor(s)")
            for mon in monitors:
                self.logger.info(f"  Monitor {mon.index}: {mon.width}x{mon.height} "
                                f"at ({mon.x},{mon.y})"
                                f"{' [PRIMARY]' if mon.is_primary else ''}")

        except Exception as e:
            self.logger.error(f"Monitor detection failed: {e}")

    def _launch_applications(self):
        """Launch the applications configured for the monitors."""
        monitors_config = []
        if self._config_loader:
            monitors_config = self._config_loader.get_monitors_config()

        if not monitors_config:
            self.logger.warning("No monitors configured - nothing to launch")
            return

        try:
            from src.core.AppFactory import AppFactory

            self._apps = AppFactory.create_all(monitors_config, self.logger)
            self.logger.info(f"Created {len(self._apps)} app instance(s)")

        except Exception as e:
            self.logger.error(f"App creation failed: {e}")
            return

        # Launch each application
        from src.controllers.WindowManager import WindowManager
        self._window_manager = WindowManager()

        for app in self._apps:
            try:
                self.logger.info(f"Launching {app.app_type} on monitor {app.monitor_index}...")
                success = app.launch()

                if success:
                    self.logger.info(f"  {app.app_type} launched successfully")

                    # Move the window to the right monitor
                    hwnd = app.get_window_handle()
                    if hwnd and self._window_manager:
                        time.sleep(1)  # Give the window time to appear
                        self._window_manager.move_to_monitor(hwnd, app.monitor_index)
                        self._window_manager.set_always_on_top(hwnd)
                else:
                    self.logger.error(f"  {app.app_type} launch failed!")
                    self._show_notification(
                        f"Failed to launch: {app.app_type}",
                        notification_type="error"
                    )
                    if self._status_reporter:
                        self._status_reporter.add_error(
                            app.app_type,
                            "Application launch failed during startup",
                            severity="critical"
                        )

            except Exception as e:
                self.logger.error(f"Error launching {app.app_type}: {e}")

    def _init_kiosk_mode(self):
        """Initialize kiosk mode (kill explorer, block keys, hotkeys)."""
        import os
        kiosk_config = self._config.get("kiosk", {})

        # Check the --no-kiosk env variable (from main.py)
        no_kiosk_env = os.environ.get("KIOSK_NO_EXPLORER_KILL", "0") == "1"
        if no_kiosk_env:
            self.logger.info("NO-KIOSK mode active (env) - skipping explorer kill and key blocking")
            kiosk_config["kill_explorer"] = False
            kiosk_config["block_system_keys"] = False

        # 1. Kill explorer.exe
        if kiosk_config.get("kill_explorer", True):
            try:
                from src.handlers.KioskModeManager import KioskModeManager
                self._kiosk_manager = KioskModeManager(logger=self.logger)
                self._kiosk_manager.enter_kiosk_mode()
            except Exception as e:
                self.logger.error(f"Kiosk mode init failed: {e}")

        # 2. Keyboard Manager - ALWAYS initialize (needed for hotkeys).
        #    Blocking system keys is optional, but hotkeys must always work.
        try:
            from src.handlers.KeyboardManager import KeyboardManager
            self._keyboard_manager = KeyboardManager()

            if kiosk_config.get("block_system_keys", True):
                started = self._keyboard_manager.start()
            else:
                started = self._keyboard_manager.start_hotkeys_only()

            if not started:
                self.logger.error("KeyboardManager failed to start - hotkeys will not work!")

        except Exception as e:
            self.logger.warning(f"Keyboard manager init failed: {e}")
            import traceback
            self.logger.debug(traceback.format_exc())

        # 3. KioskSecurity - password verification for administrative hotkeys.
        #    Initialized after KeyboardManager, sharing the same notification overlay.
        #    process_dialog_queue starts here - before hotkey registration - so the
        #    queue is ready before the user can press a shortcut.
        self._init_kiosk_security()

        # 4. Hotkey registration (ALWAYS, regardless of block_system_keys)
        self._register_hotkeys()

        # 5. Mouse handler (right-button hold)
        mouse_hold = kiosk_config.get("mouse_hold_duration_seconds", 3)
        if len(self._apps) > 1:
            try:
                from src.handlers.MouseHandler import MouseHandler
                self._mouse_handler = MouseHandler(
                    hold_duration=mouse_hold,
                    callback=self._switch_apps,
                    logger=self.logger
                )
                self._mouse_handler.start()
                self.logger.info(f"Mouse handler started (hold: {mouse_hold}s)")
            except Exception as e:
                self.logger.warning(f"Mouse handler init failed: {e}")

    def _init_kiosk_security(self):
        """
        Initialize KioskSecurity and start the periodic dialog-queue processing.
        All authorization dialogs (exit kiosk, restart PC) go through
        KioskSecurity.request_auth() -> queue -> process_dialog_queue() on the
        Tk main thread. This guarantees that:
          - Two password windows never open at once
          - Pressing the hotkey again brings the existing window to the front
          - The password window is always topmost (never hidden by the browser)
        """
        try:
            from src.handlers.KioskSecurity import KioskSecurity
            from src.utils.InputDialogs import InputDialogs

            password_hash = None
            if self._config_loader and hasattr(self._config_loader, "get_admin_password_hash"):
                password_hash = self._config_loader.get_admin_password_hash()

            self._kiosk_security = KioskSecurity(
                password_hash=password_hash,
                dialogs=InputDialogs(),
                keyboard_manager=self._keyboard_manager,
                notification_overlay=self._notification_overlay,
            )

            # Start periodic queue processing on the Tk main thread.
            # Must be active before we register hotkeys.
            if self._root:
                self._root.after(100, lambda: self._kiosk_security.process_dialog_queue(self._root))

            self.logger.info("KioskSecurity initialized")

        except Exception as e:
            self.logger.warning(f"KioskSecurity init failed: {e}")
            import traceback
            self.logger.debug(traceback.format_exc())

    def _register_hotkeys(self):
        """Register hotkeys (they ALWAYS work, regardless of kiosk mode)."""
        if not self._keyboard_manager or not self._keyboard_manager.is_active():
            self.logger.warning("KeyboardManager not active - hotkeys not registered!")
            return

        # Ctrl+Alt+H - Exit kiosk (with password)
        self._keyboard_manager.add_hotkey("ctrl+alt+h", self._hotkey_exit_kiosk)

        # Ctrl+Alt+R - Restart applications (no password)
        self._keyboard_manager.add_hotkey("ctrl+alt+r", self._hotkey_restart_apps)

        # Ctrl+Alt+P - Restart the computer (with password)
        self._keyboard_manager.add_hotkey("ctrl+alt+p", self._hotkey_restart_pc)

        # Ctrl+Alt+O - Switch applications
        if len(self._apps) > 1:
            self._keyboard_manager.add_hotkey("ctrl+alt+o", self._switch_apps)

        self.logger.info("Hotkeys registered: Ctrl+Alt+H, Ctrl+Alt+R, Ctrl+Alt+P"
                        + (", Ctrl+Alt+O" if len(self._apps) > 1 else ""))

    def _init_background_services(self):
        """Start the background services."""

        # 1. Network monitoring
        if self._network_manager:
            self._network_manager.start_monitoring()

        # 2. Scheduler (scheduled restart)
        schedule_config = self._config.get("schedule", {})
        if schedule_config.get("restart_enabled", True):
            try:
                from src.services.SchedulerManager import SchedulerManager
                self._scheduler_manager = SchedulerManager(
                    config=schedule_config,
                    logger=self.logger,
                    on_before_restart=self._on_before_restart,
                    on_restart_warning=self._on_restart_warning,
                )
                self._scheduler_manager.start()
            except Exception as e:
                self.logger.error(f"Scheduler init failed: {e}")

        # 3. Status reporter
        status_config = self._config.get("status", {})
        try:
            from src.services.StatusReporter import StatusReporter
            self._status_reporter = StatusReporter(
                config=status_config,
                logger=self.logger,
                status_provider=self._get_full_status,
            )
            self._status_reporter.start()
        except Exception as e:
            self.logger.warning(f"Status reporter init failed: {e}")

        # 4. System monitor
        try:
            from src.services.SystemMonitor import SystemMonitor
            self._system_monitor = SystemMonitor()
            self._system_monitor.start_monitoring()

            if self._keyboard_manager and self._system_monitor:
                try:
                    self._keyboard_manager.start_input_logging(
                        self._system_monitor.on_keyboard_event
                    )
                except Exception as e:
                    self.logger.warning(f"Keyboard input logging init failed: {e}")
        except Exception as e:
            self.logger.warning(f"System monitor init failed: {e}")

        # 5. Browser driver compatibility check
        self._check_browser_drivers()

    def _check_browser_drivers(self):
        """
        Check whether the WebDriver versions match the installed browsers.
        On a mismatch, the correct driver is downloaded automatically.
        """
        try:
            from src.utils.DriverManager import DriverManager
            dm = DriverManager(logger=self.logger)
        except ImportError as e:
            self.logger.warning(f"[DriverCheck] DriverManager import failed: {e}")
            return

        browser_types = {app.app_type.lower() for app in self._apps}

        checks = []
        if "chrome" in browser_types:
            checks.append(("Chrome", dm.ensure_chrome_driver))
        if "edge" in browser_types:
            checks.append(("Edge", dm.ensure_edge_driver))
        if "firefox" in browser_types:
            checks.append(("Firefox", dm.ensure_firefox_driver))

        for app_type, check_func in checks:
            try:
                result = check_func()

                self.logger.info(
                    f"[DriverCheck] {app_type}: browser={result.get('browser_version', '?')} "
                    f"driver={result.get('driver_version', '?')} "
                    f"action={result.get('action', '?')}"
                )

                action = result.get("action", "ok")
                msg = result.get("message", "")

                if action == "updated":
                    self._show_notification(
                        f"{app_type} driver updated automatically",
                        notification_type="success",
                        duration=10000
                    )
                    if self._status_reporter:
                        self._status_reporter.add_error("DriverCheck", msg, severity="info")

                elif action == "failed":
                    self.logger.warning(f"[DriverCheck] {msg}")
                    self._show_notification(msg, notification_type="warning", duration=15000)
                    if self._status_reporter:
                        self._status_reporter.add_error("DriverCheck", msg, severity="warning")

                elif not result.get("match", True):
                    self.logger.warning(f"[DriverCheck] {msg}")
                    self._show_notification(msg, notification_type="warning", duration=15000)
                    if self._status_reporter:
                        self._status_reporter.add_error("DriverCheck", msg, severity="warning")

            except Exception as e:
                self.logger.debug(f"[DriverCheck] {app_type} check error: {e}")

    # ========================================================================
    # Watchdog - periodic application health checks
    # ========================================================================

    def _start_watchdog(self):
        """Start the watchdog - fast alive check (3s) + slow health check (60s)."""
        self._health_check_counter = 0
        self._resolution_check_counter = 0
        self._health_check_running = False

        if self._root:
            self._root.after(self.ALIVE_CHECK_INTERVAL * 1000, self._alive_check_tick)
            self.logger.info(
                f"Watchdog started (alive check: {self.ALIVE_CHECK_INTERVAL}s, "
                f"health check: {self.HEALTH_CHECK_INTERVAL}s)"
            )

    def _alive_check_tick(self):
        """
        Fast cycle (every 3s) - checks ONLY whether app processes/windows exist.
        No Selenium calls or health checks here - this must stay fast.
        """
        if not self._running or self._shutdown_requested:
            return

        try:
            for app in self._apps:
                if not app.state.is_running:
                    continue

                if not self._quick_alive_check(app):
                    self.logger.warning(
                        f"[Watchdog] {app.app_type} was closed externally! "
                        f"(was running but process not found)"
                    )
                    app.state.mark_failed("Closed externally (process lost)")

                    if self._status_reporter:
                        self._status_reporter.add_error(
                            app.app_type,
                            "Application closed externally (process lost)",
                            severity="warning"
                        )

                    if app.state.can_restart():
                        self.logger.info(
                            f"[Watchdog] Auto-restarting {app.app_type} "
                            f"(externally closed)..."
                        )
                        self._restart_app(app)
                        self._show_notification(
                            f"{app.app_type} closed - restarting...",
                            notification_type="warning",
                            duration=5000
                        )
                    else:
                        self.logger.error(
                            f"[Watchdog] {app.app_type} max restarts reached!"
                        )
                        self._show_notification(
                            f"{app.app_type} closed - restart limit reached",
                            notification_type="error",
                            persistent=True,
                            banner_id=f"max_restart_{app.app_type}"
                        )
                        if self._status_reporter:
                            self._status_reporter.add_error(
                                app.app_type,
                                "Max restart attempts reached - app will not be restarted",
                                severity="critical"
                            )

            self._health_check_counter += self.ALIVE_CHECK_INTERVAL
            self._resolution_check_counter += self.ALIVE_CHECK_INTERVAL

            if self._health_check_counter >= self.HEALTH_CHECK_INTERVAL:
                self._health_check_counter = 0
                if not getattr(self, '_health_check_running', False):
                    self._health_check_running = True
                    threading.Thread(
                        target=self._full_health_check_threaded,
                        daemon=True,
                        name="HealthCheck"
                    ).start()

            if self._resolution_check_counter >= self.RESOLUTION_CHECK_INTERVAL:
                self._resolution_check_counter = 0
                self._check_resolution_changes()

        except Exception as e:
            self.logger.error(f"[Watchdog] Error: {e}")

        if self._root and self._running:
            self._root.after(self.ALIVE_CHECK_INTERVAL * 1000, self._alive_check_tick)

    def _quick_alive_check(self, app) -> bool:
        """
        Quick check whether the application process is alive (no Selenium).
        Uses psutil to check the PID - takes <5ms.
        """
        import psutil

        pid = app.state.process_id
        if not pid:
            self.logger.debug(f"[Watchdog] {app.app_type} has no PID recorded")
            return False

        try:
            proc = psutil.Process(pid)
            if not (proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE):
                return False

            if hasattr(app, '_browser_controller'):
                children = proc.children(recursive=False)
                if not children:
                    self.logger.debug(
                        f"[Watchdog] {app.app_type} driver PID {pid} alive "
                        f"but no browser child processes -> browser closed"
                    )
                    return False

            return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return False

    def _full_health_check_threaded(self):
        """Wrapper run in a separate thread - prevents blocking the alive check."""
        try:
            self._full_health_check()
        except Exception as e:
            self.logger.error(f"[HealthCheck] Thread error: {e}")
        finally:
            self._health_check_running = False

    def _schedule_on_main_thread(self, callback, *args):
        """Schedule a callback on the Tkinter main thread (thread-safe)."""
        if self._root:
            try:
                self._root.after(0, callback, *args)
            except Exception:
                pass

    def _full_health_check(self):
        """
        Full health check (every 60s) - checks Selenium, the page, refresh.
        IMPORTANT: Runs in a separate thread (does not block the Tkinter loop).
        """
        health_check_enabled = True
        if self._config_loader:
            monitoring = self._config_loader.get_value("monitoring", {})
            health_check_enabled = monitoring.get("enable_health_check", True)

        for app in self._apps:
            if not app.state.is_running:
                continue

            if health_check_enabled:
                try:
                    healthy = app.health_check()
                    if not healthy:
                        self.logger.warning(
                            f"[HealthCheck] {app.app_type} unhealthy "
                            f"(failures: {app.state.consecutive_failures})"
                        )
                        if app.state.consecutive_failures >= 3:
                            self.logger.info(
                                f"[HealthCheck] Scheduling auto-restart for {app.app_type}..."
                            )
                            if self._status_reporter:
                                self._status_reporter.add_error(
                                    app.app_type,
                                    f"Unhealthy after {app.state.consecutive_failures} consecutive failures - auto-restarting",
                                    severity="error"
                                )
                            self._schedule_on_main_thread(self._restart_app, app)

                except Exception as e:
                    self.logger.error(f"[HealthCheck] Error for {app.app_type}: {e}")
                    if self._status_reporter:
                        self._status_reporter.add_error(
                            app.app_type,
                            f"Health check exception: {e}",
                            severity="error"
                        )

            try:
                if hasattr(app, 'refresh_if_due'):
                    app.refresh_if_due()
            except Exception as e:
                self.logger.debug(f"[HealthCheck] Refresh check error for {app.app_type}: {e}")

            try:
                if hasattr(app, 'validate_report'):
                    action = app.validate_report()
                    if action:
                        action_type = action.get("action")
                        self.logger.info(f"[ReportValidator] {app.app_type} -> {action_type}")
                        if action_type == "refresh_page":
                            app.refresh_page()
                        elif action_type == "restart_browser":
                            self._schedule_on_main_thread(self._restart_app, app)
            except Exception as e:
                self.logger.debug(f"[ReportValidator] Error for {app.app_type}: {e}")

    def _check_resolution_changes(self):
        """Check whether the resolution changed (TV on/off)."""
        if not self._monitor_manager:
            return

        try:
            if self._monitor_manager.has_resolution_changed():
                changes = self._monitor_manager.get_resolution_changes()
                self.logger.warning(f"Resolution changes detected: {changes}")

                for app in self._apps:
                    hwnd = app.get_window_handle()
                    if hwnd and self._window_manager:
                        self._window_manager.move_to_monitor(hwnd, app.monitor_index)

                self._show_notification(
                    "Resolution change detected - windows have been repositioned",
                    notification_type="info"
                )

        except Exception as e:
            self.logger.debug(f"Resolution check error: {e}")

    def _restart_app(self, app):
        """Restart a single application."""
        try:
            success = app.restart()
            if success:
                self.logger.info(f"{app.app_type} restarted successfully")
                hwnd = app.get_window_handle()
                if hwnd and self._window_manager:
                    time.sleep(1)
                    self._window_manager.move_to_monitor(hwnd, app.monitor_index)
                    self._window_manager.set_always_on_top(hwnd)
            else:
                self.logger.error(f"{app.app_type} restart failed!")
                self._show_notification(
                    f"{app.app_type} restart failed",
                    notification_type="error"
                )
                if self._status_reporter:
                    self._status_reporter.add_error(app.app_type, "Restart failed")
        except Exception as e:
            self.logger.error(f"Error restarting {app.app_type}: {e}")

    # ========================================================================
    # Application switching
    # ========================================================================

    def _switch_apps(self):
        """
        Switch between applications on the same monitor.
        Triggered by Ctrl+Alt+O or by holding the right mouse button.
        """
        if len(self._apps) < 2:
            return

        try:
            self._active_app_index = (self._active_app_index + 1) % len(self._apps)
            target_app = self._apps[self._active_app_index]

            self.logger.info(f"Switching to: {target_app.app_type} "
                           f"(monitor {target_app.monitor_index})")

            show_hwnd = target_app.get_window_handle()
            hide_hwnds = [
                app.get_window_handle()
                for app in self._apps
                if app != target_app
            ]

            if show_hwnd and self._window_manager:
                self._window_manager.switch_to_app(show_hwnd, hide_hwnds)

        except Exception as e:
            self.logger.error(f"App switch error: {e}")

    # ========================================================================
    # Hotkey callbacks
    # ========================================================================

    def _hotkey_exit_kiosk(self):
        """
        Ctrl+Alt+H callback - exit kiosk (with password).
        Delegates to KioskSecurity.request_auth() - guarantees that two password
        windows never open at once, and pressing the hotkey again brings the
        existing window to the front.
        Fallback (no KioskSecurity): opens the dialog directly on the main thread.
        """
        self.logger.info("Hotkey: Exit kiosk requested")

        if self._kiosk_security:
            self._kiosk_security.request_auth(
                title="Exit kiosk mode",
                prompt="Enter the administrator password:",
                on_success=self._on_exit_kiosk_authorized,
            )
        else:
            # Fallback when KioskSecurity is unavailable
            if self._root:
                self._root.after(0, self._show_exit_dialog_fallback)

    def _on_exit_kiosk_authorized(self):
        """
        Callback invoked by KioskSecurity after a successful exit authorization.
        Runs on the Tk main thread (via process_dialog_queue).
        """
        self.logger.info("Admin password verified - exiting kiosk mode")
        self._show_shutdown_overlay()
        # Small delay so the overlay can render
        if self._root:
            self._root.after(300, self._request_shutdown)

    def _hotkey_restart_apps(self):
        """Ctrl+Alt+R callback - restart all applications (no password)."""
        self.logger.info("Hotkey: Restart apps requested")
        self._show_notification("Restarting applications...", notification_type="info")

        for app in self._apps:
            try:
                self._restart_app(app)
            except Exception as e:
                self.logger.error(f"Restart error for {app.app_type}: {e}")

    def _hotkey_restart_pc(self):
        """
        Ctrl+Alt+P callback - restart the computer (with password).
        Delegates to KioskSecurity.request_auth() - same guarantees as exit kiosk.
        """
        self.logger.info("Hotkey: Restart PC requested")

        if self._kiosk_security:
            self._kiosk_security.request_auth(
                title="Restart computer",
                prompt="Enter the administrator password:",
                on_success=self._on_restart_pc_authorized,
            )
        else:
            # Fallback when KioskSecurity is unavailable
            if self._root:
                self._root.after(0, self._show_restart_pc_dialog_fallback)

    def _on_restart_pc_authorized(self):
        """
        Callback invoked by KioskSecurity after a successful PC-restart authorization.
        Runs on the Tk main thread (via process_dialog_queue).
        Shows a confirmation dialog - the second step, no password required again.
        """
        try:
            from src.utils.InputDialogs import InputDialogs
            dialogs = InputDialogs()

            confirmed = dialogs.confirm_dialog(
                title="Confirm restart",
                message="Are you sure you want to restart the computer?"
            )
            if confirmed:
                self.logger.info("PC restart confirmed by admin")
                self._show_notification(
                    "Restarting computer in 5 seconds...",
                    notification_type="success",
                    duration=6000
                )
                if self._scheduler_manager:
                    self._scheduler_manager.trigger_restart(
                        delay_seconds=5,
                        reason="Manual restart by admin"
                    )
        except Exception as e:
            self.logger.error(f"Restart PC confirm dialog error: {e}")

    # ========================================================================
    # Fallbacks (used when KioskSecurity is unavailable)
    # ========================================================================

    def _show_exit_dialog_fallback(self):
        """Fallback exit dialog - used only when KioskSecurity is unavailable."""
        try:
            from src.utils.InputDialogs import InputDialogs
            dialogs = InputDialogs()

            password = dialogs.password_input(
                title="Exit kiosk mode",
                prompt="Enter the administrator password:"
            )
            if password is None:
                return

            if self._config_loader and self._config_loader.verify_admin_password(password):
                self.logger.info("Admin password verified (fallback) - exiting kiosk mode")
                self._show_notification(
                    "Authorization successful - closing KioskMode...",
                    notification_type="success",
                    duration=3000
                )
                self._show_shutdown_overlay()
                if self._root:
                    self._root.after(300, self._request_shutdown)
            else:
                self.logger.warning("Invalid admin password attempt (fallback)")
                self._show_notification(
                    "Invalid administrator password!",
                    notification_type="error",
                    duration=5000
                )
        except Exception as e:
            self.logger.error(f"Exit dialog fallback error: {e}")

    def _show_restart_pc_dialog_fallback(self):
        """Fallback PC-restart dialog - used only when KioskSecurity is unavailable."""
        try:
            from src.utils.InputDialogs import InputDialogs
            dialogs = InputDialogs()

            password = dialogs.password_input(
                title="Restart computer",
                prompt="Enter the administrator password:"
            )
            if password is None:
                return

            if self._config_loader and self._config_loader.verify_admin_password(password):
                confirmed = dialogs.confirm_dialog(
                    title="Confirm restart",
                    message="Are you sure you want to restart the computer?"
                )
                if confirmed:
                    self.logger.info("PC restart confirmed by admin (fallback)")
                    self._show_notification(
                        "Restarting computer in 5 seconds...",
                        notification_type="success",
                        duration=6000
                    )
                    if self._scheduler_manager:
                        self._scheduler_manager.trigger_restart(
                            delay_seconds=5,
                            reason="Manual restart by admin"
                        )
            else:
                self.logger.warning("Invalid admin password attempt (fallback, PC restart)")
                self._show_notification(
                    "Invalid administrator password!",
                    notification_type="error",
                    duration=5000
                )
        except Exception as e:
            self.logger.error(f"Restart PC dialog fallback error: {e}")

    def _show_shutdown_overlay(self):
        """Show a fullscreen overlay indicating shutdown is in progress."""
        try:
            overlay = tk.Toplevel(self._root)
            overlay.attributes("-topmost", True)
            overlay.overrideredirect(True)

            screen_w = overlay.winfo_screenwidth()
            screen_h = overlay.winfo_screenheight()
            overlay.geometry(f"{screen_w}x{screen_h}+0+0")
            overlay.configure(bg="#0a0e17")

            frame = tk.Frame(overlay, bg="#0a0e17")
            frame.place(relx=0.5, rely=0.5, anchor="center")

            tk.Label(
                frame, text="Closing KioskMode...",
                font=("Segoe UI", 28, "bold"), fg="#f1f5f9", bg="#0a0e17"
            ).pack(pady=(0, 10))

            tk.Label(
                frame, text="Stopping applications and restoring the system.",
                font=("Segoe UI", 14), fg="#94a3b8", bg="#0a0e17"
            ).pack(pady=(0, 20))

            tk.Label(
                frame, text="Please wait...",
                font=("Segoe UI", 12), fg="#64748b", bg="#0a0e17"
            ).pack()

            overlay.update()
            self._shutdown_overlay = overlay
        except Exception as e:
            self.logger.debug(f"Shutdown overlay error: {e}")

    # ========================================================================
    # Network callbacks
    # ========================================================================

    def _on_connection_lost(self):
        """Callback - internet connection lost."""
        self.logger.warning("Internet connection lost!")
        self._show_notification(
            "Internet connection lost",
            notification_type="warning",
            persistent=True,
            banner_id="no_internet"
        )
        if self._status_reporter:
            self._status_reporter.add_error("Network", "Connection lost")

    def _on_connection_restored(self):
        """Callback - connection restored."""
        self.logger.info("Internet connection restored!")
        self._hide_persistent_notification("no_internet")
        self._show_notification(
            "Internet connection restored",
            notification_type="success"
        )

    # ========================================================================
    # Scheduler callbacks
    # ========================================================================

    def _on_before_restart(self):
        """Callback - invoked just before a computer restart."""
        self.logger.info("Preparing for scheduled restart...")

        if self._status_reporter:
            self._status_reporter.write_now()

        for app in self._apps:
            try:
                app.stop()
            except Exception:
                pass

    def _on_restart_warning(self, seconds_remaining: int):
        """Callback - warning before a restart."""
        self.logger.info(f"Restart in {seconds_remaining} seconds")

        if seconds_remaining > 120:
            self._show_notification(
                f"Scheduled restart in {seconds_remaining // 60} minutes",
                notification_type="warning",
                duration=10000
            )
        elif self._notification_overlay:
            self._notification_overlay.show_countdown(
                "Computer restart in",
                seconds_remaining
            )

    # ========================================================================
    # Status provider (for StatusReporter)
    # ========================================================================

    def _get_full_status(self) -> Dict[str, Any]:
        """Return the full system status (for StatusReporter)."""
        status: Dict[str, Any] = {}

        apps_status = []
        for app in self._apps:
            try:
                apps_status.append(app.get_status())
            except Exception as e:
                apps_status.append({
                    "app_type": getattr(app, "app_type", "unknown"),
                    "error": str(e)
                })
        status["applications"] = apps_status

        if self._network_manager:
            status["network"] = {
                "internet_connected": self._network_manager.is_connected,
                "servers": {}
            }
            try:
                status["network"]["servers"] = self._network_manager.check_all_servers()
            except Exception:
                pass

        if self._scheduler_manager:
            try:
                status["scheduler"] = self._scheduler_manager.get_status()
            except Exception:
                pass

        if self._kiosk_manager:
            status["kiosk_mode"] = self._kiosk_manager.is_kiosk_mode

        if self._monitor_manager:
            status["monitors"] = [
                {
                    "index": m.index,
                    "name": m.name,
                    "resolution": f"{m.width}x{m.height}",
                    "primary": m.is_primary
                }
                for m in self._monitor_manager.get_monitors()
            ]

        return status

    # ========================================================================
    # Notifications (thread-safe)
    # ========================================================================

    def _show_notification(self, message: str,
                           notification_type: str = "info",
                           duration: int = 5000,
                           persistent: bool = False,
                           banner_id: str = "default"):
        """Thread-safe notification display."""
        if not self._notification_overlay:
            return

        try:
            if persistent:
                from src.ui.NotificationOverlay import NotificationType
                ntype_map = {
                    "info": NotificationType.INFO,
                    "warning": NotificationType.WARNING,
                    "error": NotificationType.ERROR,
                    "success": NotificationType.SUCCESS,
                }
                ntype = ntype_map.get(notification_type, NotificationType.INFO)
                self._notification_overlay.show_persistent(message, ntype, banner_id)
            else:
                method_map = {
                    "info": self._notification_overlay.show_info,
                    "warning": self._notification_overlay.show_warning,
                    "error": self._notification_overlay.show_error,
                    "success": self._notification_overlay.show_success,
                }
                method = method_map.get(notification_type,
                                        self._notification_overlay.show_info)
                method(message, duration)
        except Exception as e:
            self.logger.debug(f"Notification error: {e}")

    def _hide_persistent_notification(self, banner_id: str):
        """Hide a persistent banner."""
        if self._notification_overlay:
            try:
                self._notification_overlay.hide_persistent(banner_id)
            except Exception:
                pass

    def _show_splash(self, title: str, subtitle: str):
        """Show the splash screen."""
        if self._notification_overlay:
            try:
                self._notification_overlay.show_splash(title, subtitle)
                if self._root:
                    self._root.update()
            except Exception:
                pass

    def _update_splash(self, progress: float, status_text: str):
        """Update the splash screen."""
        if self._notification_overlay:
            try:
                self._notification_overlay.update_splash(progress, status_text)
                if self._root:
                    self._root.update()
            except Exception:
                pass

    def _hide_splash(self):
        """Close the splash screen."""
        if self._notification_overlay:
            try:
                self._notification_overlay.hide_splash()
            except Exception:
                pass

    # ========================================================================
    # Shutdown
    # ========================================================================

    def _request_shutdown(self):
        """Request system shutdown (from the Tk main thread)."""
        self.logger.info("Shutdown requested...")
        self._shutdown_requested = True

        if self._root:
            self._root.after(100, self._root.quit)

    def _on_close(self):
        """Tk window close handler."""
        self._request_shutdown()

    def _shutdown(self):
        """Graceful shutdown of the whole system."""
        if not self._running and not self._shutdown_requested:
            return

        self.logger.info("=" * 60)
        self.logger.info("KioskMode System shutting down...")
        self.logger.info("=" * 60)

        self._running = False

        # 1. Send the final shutting_down status BEFORE stopping anything
        if self._status_reporter:
            try:
                self.logger.info("Sending shutdown status to server...")
                self._status_reporter.stop()
                self.logger.debug("  StatusReporter stopped (shutdown status sent)")
            except Exception as e:
                self.logger.warning(f"  StatusReporter stop error: {e}")

        # 2. Stop the remaining background services
        self.logger.info("Stopping background services...")
        services = [
            ("NetworkManager", self._network_manager),
            ("SchedulerManager", self._scheduler_manager),
            ("SystemMonitor", self._system_monitor),
            ("MouseHandler", self._mouse_handler),
        ]
        for name, service in services:
            if service:
                try:
                    stop_method = getattr(service, "stop", None) or getattr(service, "stop_monitoring", None)
                    if stop_method:
                        stop_method()
                        self.logger.debug(f"  {name} stopped")
                except Exception as e:
                    self.logger.warning(f"  {name} stop error: {e}")

        # 3. Stop the applications
        self.logger.info("Stopping applications...")
        for app in self._apps:
            try:
                app.stop()
                self.logger.debug(f"  {app.app_type} stopped")
            except Exception as e:
                self.logger.warning(f"  {app.app_type} stop error: {e}")

        # 4. Stop KioskSecurity
        if self._kiosk_security:
            try:
                self._kiosk_security.cleanup()
            except Exception:
                pass

        # 5. Stop the keyboard blocking
        if self._keyboard_manager:
            try:
                self._keyboard_manager.stop()
            except Exception:
                pass

        # 6. Restore explorer.exe
        if self._kiosk_manager:
            try:
                self._kiosk_manager.exit_kiosk_mode()
                self.logger.info("Explorer.exe restored")
            except Exception as e:
                self.logger.error(f"Explorer restore error: {e}")

        # 7. Clean up notifications and the shutdown overlay
        if self._notification_overlay:
            try:
                self._notification_overlay.stop()
            except Exception:
                pass

        if self._shutdown_overlay:
            try:
                self._shutdown_overlay.destroy()
            except Exception:
                pass

        # 8. Tkinter cleanup
        if self._root:
            try:
                self._root.destroy()
            except Exception:
                pass

        uptime = (datetime.now() - self._start_time).total_seconds()
        self.logger.info(f"System uptime: {int(uptime // 3600)}h {int((uptime % 3600) // 60)}m")
        self.logger.info("KioskMode System stopped.")
