"""
ConfigLoader - JSON configuration management for KioskMode System.
"""

import json
import socket
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

try:
    from SoftwareConfiguration import (
        GlobalSettings,
        SupportedPrograms,
        SupportedReports,
        DefaultConfigValues,
    )
except ImportError:
    # Fallback if the module is not importable
    class GlobalSettings:
        CONFIG_DIR = Path(__file__).parent.parent.parent / "data" / "config"

    class DefaultConfigValues:
        DEFAULT_CONFIG = {}

    class SupportedPrograms:
        BROWSER_PROGRAMS = ["Chrome", "Firefox", "Edge"]


try:
    from src.utils.Logger import Logger
except ImportError:
    # Fallback - simple console logger
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "ConfigLoader")

        def info(self, msg, module=None):
            print(f"[INFO] {module or self.module}: {msg}")

        def error(self, msg, module=None):
            print(f"[ERROR] {module or self.module}: {msg}")

        def warning(self, msg, module=None):
            print(f"[WARNING] {module or self.module}: {msg}")

        def debug(self, msg, module=None):
            print(f"[DEBUG] {module or self.module}: {msg}")


class ConfigLoader:
    """
    JSON configuration manager for the KioskMode system.
    Handles per-host configuration merged on top of shared defaults.
    """

    def __init__(self, config_dir: Optional[str] = None, logger=None):
        """
        Initialize the configuration loader.

        Args:
            config_dir: Path to the configuration directory (defaults to GlobalSettings).
            logger: Optional logger (a new Logger is created when None).
        """
        # Configuration directory
        if config_dir:
            self.config_dir = Path(config_dir)
        else:
            self.config_dir = GlobalSettings.CONFIG_DIR

        # Hostname
        self.hostname = socket.gethostname()

        # Configuration file paths
        self.default_config_path = self.config_dir / "default_config.json"
        self.host_config_path = self.config_dir / f"{self.hostname}_config.json"

        # Merged configuration
        self.merged_config: Dict[str, Any] = {}

        # Logger - use the one provided or create a new one
        if logger is None:
            try:
                self.logger = Logger(module="ConfigLoader")
                self.logger.info("ConfigLoader initialized with new Logger instance")
            except Exception as e:
                # Fall back to plain print
                print(
                    f"[WARNING] Failed to create Logger: {e}. Using fallback logging."
                )
                self.logger = None
        else:
            self.logger = logger

        # Create the configuration directory
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._log_debug(f"Config directory: {self.config_dir}")

        # Make sure a default configuration exists
        self._ensure_default_config()

        # Create the host config file automatically if missing
        self._ensure_host_config()

        # Load the configuration automatically on init
        self.load_config()

    def _log_info(self, message: str):
        """Log at INFO level."""
        if self.logger:
            self.logger.info(message)

    def _log_error(self, message: str):
        """Log at ERROR level."""
        if self.logger:
            self.logger.error(message)

    def _log_warning(self, message: str):
        """Log at WARNING level."""
        if self.logger:
            self.logger.warning(message)

    def _log_debug(self, message: str):
        """Log at DEBUG level."""
        if self.logger:
            self.logger.debug(message)

    def _ensure_default_config(self):
        """Create the default configuration file if it does not exist."""
        if not self.default_config_path.exists():
            default_config = DefaultConfigValues.DEFAULT_CONFIG.copy()
            default_config["_comment"] = (
                "Default configuration - DO NOT EDIT directly. Use host-specific config files."
            )
            default_config["_created"] = datetime.now().isoformat()

            self._save_config(self.default_config_path, default_config)
            self._log_info(f"Created default config: {self.default_config_path}")
        else:
            self._log_debug(f"Default config exists: {self.default_config_path}")

    def _ensure_host_config(self):
        """Create the host configuration file if it does not exist."""
        if not self.host_config_path.exists():
            host_config = {
                "_comment": f"Host-specific configuration for {self.hostname}. "
                           f"Override default_config.json values here.",
                "_hostname": self.hostname,
                "_created": datetime.now().isoformat(),
            }
            self._save_config(self.host_config_path, host_config)
            self._log_info(
                f"Created host config: {self.host_config_path} "
                f"(edit this file to configure this host)"
            )
        else:
            self._log_debug(f"Host config exists: {self.host_config_path}")

    def _load_config(self, path: Path) -> Dict[str, Any]:
        """
        Load a JSON configuration file.

        Args:
            path: Path to the configuration file.

        Returns:
            The configuration dict, or an empty dict on error.
        """
        self._log_debug(f"Loading config from: {path}")

        try:
            with open(path, "r", encoding="utf-8") as f:
                config = json.load(f)
                self._log_debug(
                    f"Successfully loaded config from {path} ({len(config)} keys)"
                )
                return config
        except FileNotFoundError:
            self._log_debug(f"Config file not found: {path}")
            return {}
        except json.JSONDecodeError as e:
            self._log_error(f"Invalid JSON in {path}: {e}")
            return {}
        except Exception as e:
            self._log_error(f"Error loading config from {path}: {e}")
            return {}

    def _save_config(self, path: Path, config: Dict[str, Any]):
        """
        Save a configuration dict to a JSON file.

        Args:
            path: Destination file path.
            config: Configuration dict.
        """
        self._log_debug(f"Saving config to: {path}")

        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
            self._log_debug(f"Config saved successfully to {path}")
        except Exception as e:
            self._log_error(f"Error saving config {path}: {e}")

    def _deep_merge(
        self, base: Dict[str, Any], override: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Deep-merge two configuration dicts.

        Args:
            base: Base configuration.
            override: Overriding configuration.

        Returns:
            The merged configuration.
        """
        result = base.copy()

        for key, value in override.items():
            # Skip keys starting with '_' (comments, metadata)
            if key.startswith("_"):
                continue

            # If both values are dicts, merge recursively
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = self._deep_merge(result[key], value)
            # Otherwise overwrite (unless None or empty string)
            elif value is not None and value != "":
                result[key] = value

        return result

    def load_config(self) -> Dict[str, Any]:
        """
        Load and merge the configuration (default + host-specific).
        Automatically converts the legacy format (PROGRAM_TO_RUN) to the new
        monitors[] format.

        Returns:
            The merged configuration.
        """
        self._log_info(f"Loading configuration for host: {self.hostname}")

        # Load the default configuration
        default_config = self._load_config(self.default_config_path)
        if not default_config:
            self._log_warning("Default config is empty, creating from template")
            default_config = DefaultConfigValues.DEFAULT_CONFIG.copy()
            self._save_config(self.default_config_path, default_config)

        # Load the host-specific configuration
        host_config = self._load_config(self.host_config_path)
        if host_config:
            self._log_info(f"Host-specific config loaded: {self.host_config_path}")
        else:
            self._log_debug(f"No host-specific config found for {self.hostname}")

        # Merge (host overrides default)
        self.merged_config = self._deep_merge(default_config, host_config)

        # Automatically convert the legacy format to the new monitors[] format
        self._convert_legacy_config()

        self._log_info(
            f"Configuration loaded successfully ({len(self.merged_config)} top-level keys)"
        )
        self._log_debug(f"Config keys: {list(self.merged_config.keys())}")

        return self.merged_config

    def _convert_legacy_config(self):
        """
        Convert the legacy configuration format (PROGRAM_TO_RUN /
        SECOND_PROGRAM_TO_RUN) to the new monitors[] array format.

        Legacy format:
            {"PROGRAM_TO_RUN": "Firefox", "REPORT_NAME": "ExampleDashboard", ...}

        New format:
            {"monitors": [{"monitor_index": 0, "app_type": "Firefox",
                           "report_name": "ExampleDashboard", ...}]}
        """
        # If monitors[] already exists, do not convert
        if "monitors" in self.merged_config and isinstance(self.merged_config["monitors"], list):
            self._log_debug("Config already uses monitors[] format")
            return

        # Check for the legacy format
        program = self.merged_config.get("PROGRAM_TO_RUN")
        if not program:
            return

        self._log_info("Converting legacy config format to monitors[] array")

        monitors = []

        # Monitor 0 - the primary program
        monitor_0 = {
            "monitor_index": 0,
            "app_type": program,
        }

        # Add report settings for browsers
        try:
            if program in SupportedPrograms.BROWSER_PROGRAMS:
                monitor_0["report_name"] = self.merged_config.get("REPORT_NAME", "ExampleDashboard")
                monitor_0["refresh_interval_minutes"] = self.merged_config.get("REPORT_REFRESH_INTERVAL", 15)
                monitor_0["use_selenium"] = True
        except Exception:
            monitor_0["report_name"] = self.merged_config.get("REPORT_NAME", "ExampleDashboard")
            monitor_0["refresh_interval_minutes"] = self.merged_config.get("REPORT_REFRESH_INTERVAL", 15)
            monitor_0["use_selenium"] = True

        # Add camera settings for the native viewer
        if program in ("HikvisionViewer", "HikViewer"):
            cameras = self.merged_config.get("CCTV_CAMERA_TO_VIEW", [])
            monitor_0["cameras"] = cameras
            monitor_0["kiosk"] = True

        monitors.append(monitor_0)

        # Monitor 1 - the optional second program
        second_program = self.merged_config.get("SECOND_PROGRAM_TO_RUN")
        if second_program:
            monitor_1 = {
                "monitor_index": 1,
                "app_type": second_program,
            }

            if second_program in ("HikvisionViewer", "HikViewer"):
                cameras = self.merged_config.get("CCTV_CAMERA_TO_VIEW", [])
                monitor_1["cameras"] = cameras
                monitor_1["kiosk"] = True

            monitors.append(monitor_1)

        # Build the monitors section
        self.merged_config["monitors"] = monitors

        # Convert schedule
        if "monitors" not in self.merged_config.get("schedule", {}):
            self.merged_config.setdefault("schedule", {
                "restart_enabled": self.merged_config.get("PERFORM_SCHEDULE_RESTART", True),
                "restart_hour": 2,
                "restart_minute": 0,
            })

        # Convert network
        net_config = self.merged_config.get("network", {})
        net_config.setdefault("internet_check_enabled",
                              self.merged_config.get("PERFORM_INTERNET_CONNECTION_CHECK", True))
        net_config.setdefault("cctv_check_enabled",
                              self.merged_config.get("PERFORM_CCTV_CONNECTION_CHECK", False))
        self.merged_config["network"] = net_config

        # Convert security
        self.merged_config.setdefault("security", {
            "admin_password_hash": self.merged_config.get("admin_password_hash", ""),
        })

        # Convert kiosk
        self.merged_config.setdefault("kiosk", {
            "kill_explorer": True,
            "block_system_keys": True,
            "mouse_hold_duration_seconds": 3,
        })

        self._log_info(f"Legacy config converted: {len(monitors)} monitor(s) configured")

    def reload_config(self) -> Dict[str, Any]:
        """
        Reload the configuration from disk.

        Returns:
            The freshly loaded configuration.
        """
        self._log_info("Reloading configuration from disk...")
        return self.load_config()

    def get_value(self, key_path: str, default: Any = None) -> Any:
        """
        Read a configuration value using dotted notation.

        Args:
            key_path: Dotted key path (e.g. "monitoring.enable_resource_monitoring").
            default: Value to return if the key does not exist.

        Returns:
            The configuration value or the default.
        """
        keys = key_path.split(".")
        current = self.merged_config

        try:
            for key in keys:
                current = current[key]
            return current
        except (KeyError, TypeError):
            return default

    def set_host_value(self, key_path: str, value: Any):
        """
        Set a value in the host-specific configuration.

        Args:
            key_path: Dotted key path.
            value: Value to set.
        """
        self._log_info(f"Setting {key_path} = {value}")

        # Load the current host configuration
        host_config = self._load_config(self.host_config_path)

        # Add metadata for a brand-new file
        if not host_config:
            self._log_info(f"Creating new host config for {self.hostname}")
            host_config["_comment"] = f"Host-specific configuration for {self.hostname}"
            host_config["_hostname"] = self.hostname
            host_config["_created"] = datetime.now().isoformat()

        # Update the modification timestamp
        host_config["_modified"] = datetime.now().isoformat()

        # Build the nested structure
        keys = key_path.split(".")
        current = host_config

        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]

        # Set the value
        current[keys[-1]] = value

        # Save and reload the configuration
        self._save_config(self.host_config_path, host_config)
        self.load_config()

        self._log_info(f"Host config updated: {key_path}")

    def delete_host_value(self, key_path: str):
        """
        Remove a value from the host configuration (revert to the default).

        Args:
            key_path: Dotted key path.
        """
        self._log_info(f"Deleting host value: {key_path}")

        host_config = self._load_config(self.host_config_path)

        if not host_config:
            self._log_warning("No host config to delete from")
            return

        keys = key_path.split(".")
        current = host_config

        try:
            # Navigate to the second-to-last key
            for key in keys[:-1]:
                current = current[key]

            # Remove the last key
            if keys[-1] in current:
                del current[keys[-1]]
                host_config["_modified"] = datetime.now().isoformat()
                self._save_config(self.host_config_path, host_config)
                self.load_config()
                self._log_info(f"Deleted {key_path} from host config")
            else:
                self._log_warning(f"Key {key_path} not found in host config")
        except (KeyError, TypeError) as e:
            self._log_error(f"Error deleting {key_path}: {e}")

    # ========================================================================
    # Helper accessors for KioskMode
    # ========================================================================

    def get_program_to_run(self) -> str:
        """Return the primary program to launch."""
        program = self.get_value("PROGRAM_TO_RUN", "Chrome")
        self._log_debug(f"PROGRAM_TO_RUN: {program}")
        return program

    def get_second_program_to_run(self) -> Optional[str]:
        """Return the optional second program to launch."""
        program = self.get_value("SECOND_PROGRAM_TO_RUN", None)
        self._log_debug(f"SECOND_PROGRAM_TO_RUN: {program}")
        return program

    def get_report_name(self) -> str:
        """Return the report to display."""
        report = self.get_value("REPORT_NAME", "ExampleDashboard")
        self._log_debug(f"REPORT_NAME: {report}")
        return report

    def get_report_refresh_interval(self) -> int:
        """Return the report refresh interval (minutes)."""
        interval = self.get_value("REPORT_REFRESH_INTERVAL", 15)
        self._log_debug(f"REPORT_REFRESH_INTERVAL: {interval} min")
        return interval

    def is_schedule_restart_enabled(self) -> bool:
        """Return whether scheduled restarts are enabled."""
        enabled = self.get_value("PERFORM_SCHEDULE_RESTART", True)
        self._log_debug(f"PERFORM_SCHEDULE_RESTART: {enabled}")
        return enabled

    def is_internet_check_enabled(self) -> bool:
        """Return whether the internet connectivity check is enabled."""
        enabled = self.get_value("PERFORM_INTERNET_CONNECTION_CHECK", True)
        self._log_debug(f"PERFORM_INTERNET_CONNECTION_CHECK: {enabled}")
        return enabled

    def is_cctv_check_enabled(self) -> bool:
        """Return whether the CCTV connectivity check is enabled."""
        enabled = self.get_value("PERFORM_CCTV_CONNECTION_CHECK", False)
        self._log_debug(f"PERFORM_CCTV_CONNECTION_CHECK: {enabled}")
        return enabled

    def get_cctv_cameras_to_view(self) -> List[str]:
        """
        Return the list of cameras to display.

        Returns:
            List of camera strings, e.g. ["NVR1:3", "NVR2:20"].
        """
        cameras = self.get_value("CCTV_CAMERA_TO_VIEW", [])
        if not isinstance(cameras, list):
            self._log_warning(
                "CCTV_CAMERA_TO_VIEW is not a list, returning empty list"
            )
            return []
        self._log_debug(f"CCTV_CAMERA_TO_VIEW: {cameras}")
        return cameras

    def set_cctv_cameras_to_view(self, cameras: List[str]):
        """
        Set the list of cameras to display.

        Args:
            cameras: List of camera strings, e.g. ["NVR1:3", "NVR2:20"].
        """
        self._log_info(f"Setting CCTV cameras: {cameras}")
        self.set_host_value("CCTV_CAMERA_TO_VIEW", cameras)

    def add_cctv_camera(self, camera_string: str):
        """
        Add a camera to the list.

        Args:
            camera_string: Camera string, e.g. "NVR1:3".
        """
        cameras = self.get_cctv_cameras_to_view()
        if camera_string not in cameras:
            cameras.append(camera_string)
            self.set_cctv_cameras_to_view(cameras)
            self._log_info(f"Added camera: {camera_string}")
        else:
            self._log_debug(f"Camera {camera_string} already in list")

    def remove_cctv_camera(self, camera_string: str):
        """
        Remove a camera from the list.

        Args:
            camera_string: Camera string, e.g. "NVR1:3".
        """
        cameras = self.get_cctv_cameras_to_view()
        if camera_string in cameras:
            cameras.remove(camera_string)
            self.set_cctv_cameras_to_view(cameras)
            self._log_info(f"Removed camera: {camera_string}")
        else:
            self._log_debug(f"Camera {camera_string} not in list")

    def get_admin_password_hash(self) -> str:
        """
        Return the admin password hash.

        Returns:
            The SHA-256 password hash.
        """
        hash_val = self.get_value("admin_password_hash", "")
        self._log_debug("Retrieved admin password hash")
        return hash_val

    def set_admin_password(self, new_password: str):
        """
        Set a new admin password (hashed automatically).

        Args:
            new_password: New plain-text password.
        """
        self._log_info("Changing admin password")
        try:
            from SoftwareConfiguration import SecuritySettings

            password_hash = SecuritySettings.hash_password(new_password)
            self.set_host_value("admin_password_hash", password_hash)
            self._log_info("Admin password updated successfully")
        except Exception as e:
            self._log_error(f"Error setting admin password: {e}")

    def verify_admin_password(self, password: str) -> bool:
        """
        Verify the admin password.

        If admin_password_hash is empty in the configuration, the built-in
        default password from SecuritySettings is used.

        Args:
            password: Plain-text password to check.

        Returns:
            True if the password is correct.
        """
        self._log_debug("Verifying admin password")
        try:
            from SoftwareConfiguration import SecuritySettings

            stored_hash = self.get_admin_password_hash()

            # Fall back to the default password if no hash is set
            if not stored_hash:
                stored_hash = SecuritySettings.generate_default_password_hash()
                self._log_debug("Using default password hash (admin_password_hash not configured)")

            result = SecuritySettings.verify_password(password, stored_hash)
            if result:
                self._log_info("Password verification successful")
            else:
                self._log_warning("Password verification failed")
            return result
        except Exception as e:
            self._log_error(f"Error verifying password: {e}")
            return False

    def get_monitoring_config(self) -> Dict[str, Any]:
        """Return the monitoring configuration."""
        return self.get_value(
            "monitoring",
            {
                "enable_resource_monitoring": True,
                "enable_process_monitoring": True,
                "enable_screenshot_on_error": True,
            },
        )

    def get_network_config(self) -> Dict[str, Any]:
        """Return the network configuration."""
        return self.get_value(
            "network",
            {
                "internet_check_interval": 300,
                "server_check_interval": 60,
                "cctv_check_interval": 120,
            },
        )

    def get_logging_config(self) -> Dict[str, Any]:
        """Return the logging configuration."""
        return self.get_value(
            "logging",
            {
                "log_level": "INFO",
                "enable_file_logging": True,
                "enable_console_logging": True,
            },
        )

    # ========================================================================
    # Accessors - new monitors[] format
    # ========================================================================

    def get_monitors_config(self) -> List[Dict[str, Any]]:
        """
        Return the monitors configuration (new format).

        Returns:
            List of monitor configurations.
        """
        monitors = self.get_value("monitors", [])
        if not isinstance(monitors, list):
            self._log_warning("monitors is not a list, returning empty list")
            return []
        return monitors

    def get_monitor_config(self, monitor_index: int) -> Optional[Dict[str, Any]]:
        """
        Return the configuration of a specific monitor.

        Args:
            monitor_index: Monitor index.

        Returns:
            The monitor configuration or None.
        """
        for monitor in self.get_monitors_config():
            if monitor.get("monitor_index") == monitor_index:
                return monitor
        return None

    def get_schedule_config(self) -> Dict[str, Any]:
        """Return the schedule configuration."""
        return self.get_value("schedule", {
            "restart_enabled": True,
            "restart_hour": 2,
            "restart_minute": 0,
        })

    def get_security_config(self) -> Dict[str, Any]:
        """Return the security configuration."""
        return self.get_value("security", {
            "admin_password_hash": "",
            "max_login_attempts": 3,
            "lockout_time_seconds": 300,
        })

    def get_kiosk_config(self) -> Dict[str, Any]:
        """Return the kiosk-mode configuration."""
        return self.get_value("kiosk", {
            "kill_explorer": True,
            "block_system_keys": True,
            "mouse_hold_duration_seconds": 3,
        })

    def get_status_config(self) -> Dict[str, Any]:
        """Return the status-reporting configuration."""
        return self.get_value("status", {
            "status_server_path": "",
            "status_interval_seconds": 60,
        })

    def get_startup_apps_config(self) -> Dict[str, Any]:
        """Return the startup-applications configuration."""
        return self.get_value("startup_apps", {
            "launch_onedrive": True,
        })

    # ========================================================================
    # Diagnostics
    # ========================================================================

    def get_info(self) -> Dict[str, Any]:
        """
        Return diagnostic information about the configuration.

        Returns:
            A dict with diagnostic details.
        """
        return {
            "hostname": self.hostname,
            "config_dir": str(self.config_dir),
            "default_config_path": str(self.default_config_path),
            "host_config_path": str(self.host_config_path),
            "default_config_exists": self.default_config_path.exists(),
            "host_config_exists": self.host_config_path.exists(),
            "config_loaded": bool(self.merged_config),
            "config_keys": (
                list(self.merged_config.keys()) if self.merged_config else []
            ),
        }

    def get_all_config(self) -> Dict[str, Any]:
        """
        Return the full merged configuration.

        Returns:
            The complete merged configuration.
        """
        return self.merged_config.copy()

    def export_config_to_file(self, filepath: Path):
        """
        Export the current configuration to a file.

        Args:
            filepath: Destination file path.
        """
        self._log_info(f"Exporting configuration to {filepath}")
        try:
            export_data = {
                "_exported": datetime.now().isoformat(),
                "_hostname": self.hostname,
                "config": self.merged_config,
            }

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(export_data, f, indent=4, ensure_ascii=False)

            self._log_info(f"Configuration exported successfully to {filepath}")
        except Exception as e:
            self._log_error(f"Error exporting config: {e}")

    def print_config(self):
        """Print the current configuration (for debugging)."""
        print(json.dumps(self.merged_config, indent=2, ensure_ascii=False))
