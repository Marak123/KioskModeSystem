"""
ConfigValidator - Configuration validation for the KioskMode system.
"""

from typing import Dict, Any, List, Tuple, Optional
from pathlib import Path

try:
    from SoftwareConfiguration import (
        SupportedPrograms,
        SupportedReports,
        NetworkSettings,
        ScheduleSettings
    )
except ImportError:
    # Fallback for isolated tests
    class SupportedPrograms:
        ALL_PROGRAMS = ["Chrome", "Firefox", "Edge", "HikvisionViewer"]

    class SupportedReports:
        ALL_REPORTS = []

try:
    from src.utils.Logger import Logger
except ImportError:
    # Fallback - simple console logger
    class Logger:
        def __init__(self, *args, **kwargs):
            pass

        def info(self, msg, module=None):
            print(f"[INFO] {msg}")

        def error(self, msg, module=None):
            print(f"[ERROR] {msg}")

        def warning(self, msg, module=None):
            print(f"[WARNING] {msg}")

        def debug(self, msg, module=None):
            print(f"[DEBUG] {msg}")


class ValidationError:
    """A single validation error/warning."""

    def __init__(self, field: str, message: str, severity: str = "ERROR"):
        """
        Args:
            field: Name of the field that failed validation.
            message: Human-readable description.
            severity: Severity level (ERROR, WARNING, INFO).
        """
        self.field = field
        self.message = message
        self.severity = severity

    def __str__(self):
        return f"[{self.severity}] {self.field}: {self.message}"

    def __repr__(self):
        return f"ValidationError(field='{self.field}', message='{self.message}', severity='{self.severity}')"

    def to_dict(self) -> Dict[str, str]:
        """Convert to a dict."""
        return {
            "field": self.field,
            "message": self.message,
            "severity": self.severity
        }


class ConfigValidator:
    """
    Configuration validator for the KioskMode system.
    Checks that all configuration values are well-formed and consistent.
    """

    def __init__(self, logger=None):
        """
        Args:
            logger: Optional logger for validation messages.
        """
        # Logger - use the one provided or create a new one
        if logger is None:
            try:
                self.logger = Logger(module="ConfigValidator")
            except Exception:
                self.logger = None
        else:
            self.logger = logger

        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []

        if self.logger:
            self.logger.debug("ConfigValidator initialized")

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

    def _add_error(self, field: str, message: str):
        """Record a validation error."""
        error = ValidationError(field, message, "ERROR")
        self.errors.append(error)
        self._log_error(str(error))

    def _add_warning(self, field: str, message: str):
        """Record a validation warning."""
        warning = ValidationError(field, message, "WARNING")
        self.warnings.append(warning)
        self._log_warning(str(warning))

    def clear_errors(self):
        """Clear the error and warning lists."""
        self.errors.clear()
        self.warnings.clear()

    # ========================================================================
    # Field validators
    # ========================================================================

    def validate_program_to_run(self, value: Any) -> bool:
        """
        Validate PROGRAM_TO_RUN.

        Args:
            value: Value to validate.

        Returns:
            True if the value is valid.
        """
        if value is None:
            self._add_error("PROGRAM_TO_RUN", "Program to run cannot be None")
            return False

        if not isinstance(value, str):
            self._add_error("PROGRAM_TO_RUN", f"Must be a string, got {type(value).__name__}")
            return False

        if value not in SupportedPrograms.ALL_PROGRAMS:
            self._add_error(
                "PROGRAM_TO_RUN",
                f"Unsupported program: '{value}'. Allowed: {', '.join(SupportedPrograms.ALL_PROGRAMS)}"
            )
            return False

        return True

    def validate_second_program_to_run(self, value: Any) -> bool:
        """
        Validate SECOND_PROGRAM_TO_RUN.

        Args:
            value: Value to validate.

        Returns:
            True if the value is valid.
        """
        # May be None (optional)
        if value is None:
            return True

        if not isinstance(value, str):
            self._add_error("SECOND_PROGRAM_TO_RUN", f"Must be a string or None, got {type(value).__name__}")
            return False

        if value not in SupportedPrograms.ALL_PROGRAMS:
            self._add_error(
                "SECOND_PROGRAM_TO_RUN",
                f"Unsupported program: '{value}'. Allowed: {', '.join(SupportedPrograms.ALL_PROGRAMS)}"
            )
            return False

        return True

    def validate_report_name(self, value: Any, program_to_run: Optional[str] = None) -> bool:
        """
        Validate REPORT_NAME.

        Args:
            value: Value to validate.
            program_to_run: Optional primary program (for compatibility checks).

        Returns:
            True if the value is valid.
        """
        # A report is only required for browsers
        if program_to_run and program_to_run not in SupportedPrograms.BROWSER_PROGRAMS:
            if value is not None:
                self._add_warning(
                    "REPORT_NAME",
                    f"Report name is set but program '{program_to_run}' is not a browser"
                )
            return True

        if value is None:
            if program_to_run in SupportedPrograms.BROWSER_PROGRAMS:
                self._add_error("REPORT_NAME", "Report name is required for browser programs")
                return False
            return True

        if not isinstance(value, str):
            self._add_error("REPORT_NAME", f"Must be a string, got {type(value).__name__}")
            return False

        if value not in SupportedReports.ALL_REPORTS:
            self._add_error(
                "REPORT_NAME",
                f"Unsupported report: '{value}'. Allowed: {', '.join(SupportedReports.ALL_REPORTS)}"
            )
            return False

        return True

    def validate_report_refresh_interval(self, value: Any) -> bool:
        """
        Validate REPORT_REFRESH_INTERVAL.

        Args:
            value: Value to validate (minutes).

        Returns:
            True if the value is valid.
        """
        if value is None:
            self._add_error("REPORT_REFRESH_INTERVAL", "Refresh interval cannot be None")
            return False

        if not isinstance(value, (int, float)):
            self._add_error("REPORT_REFRESH_INTERVAL", f"Must be a number, got {type(value).__name__}")
            return False

        if value <= 0:
            self._add_error("REPORT_REFRESH_INTERVAL", f"Must be positive, got {value}")
            return False

        if value < 1:
            self._add_warning("REPORT_REFRESH_INTERVAL", f"Very short interval ({value} min) may cause performance issues")

        if value > 1440:  # 24 hours
            self._add_warning("REPORT_REFRESH_INTERVAL", f"Very long interval ({value} min)")

        return True

    def validate_boolean_option(self, field_name: str, value: Any) -> bool:
        """
        Validate a boolean option (PERFORM_*).

        Args:
            field_name: Field name.
            value: Value to validate.

        Returns:
            True if the value is valid.
        """
        if not isinstance(value, bool):
            self._add_error(field_name, f"Must be a boolean (true/false), got {type(value).__name__}")
            return False

        return True

    def validate_cctv_camera_list(self, value: Any, program_to_run: Optional[str] = None, second_program: Optional[str] = None) -> bool:
        """
        Validate CCTV_CAMERA_TO_VIEW.

        Args:
            value: Camera list to validate.
            program_to_run: Primary program.
            second_program: Second program.

        Returns:
            True if the value is valid.
        """
        # If no camera viewer is used, the list should be empty
        uses_viewer = (
            program_to_run == SupportedPrograms.HIKVISION_VIEWER or
            second_program == SupportedPrograms.HIKVISION_VIEWER
        )

        if not uses_viewer and value:
            self._add_warning(
                "CCTV_CAMERA_TO_VIEW",
                "Camera list is configured but no camera viewer is in use"
            )

        # May be None or an empty list
        if value is None or value == []:
            if uses_viewer:
                self._add_warning(
                    "CCTV_CAMERA_TO_VIEW",
                    "A camera viewer is configured but no cameras are specified"
                )
            return True

        # Must be a list
        if not isinstance(value, list):
            self._add_error("CCTV_CAMERA_TO_VIEW", f"Must be a list, got {type(value).__name__}")
            return False

        # Validate every entry
        valid = True
        try:
            from SoftwareConfiguration import CCTVCameraSettings

            for idx, camera_str in enumerate(value):
                if not isinstance(camera_str, str):
                    self._add_error(
                        f"CCTV_CAMERA_TO_VIEW[{idx}]",
                        f"Camera must be a string, got {type(camera_str).__name__}"
                    )
                    valid = False
                    continue

                # Validate the camera format
                is_valid, error_msg = CCTVCameraSettings.validate_camera_string(camera_str)
                if not is_valid:
                    self._add_error(f"CCTV_CAMERA_TO_VIEW[{idx}]", error_msg)
                    valid = False
        except ImportError:
            # Skip detailed validation if CCTVCameraSettings is unavailable
            pass

        return valid

    def validate_monitoring_config(self, config: Any) -> bool:
        """
        Validate the "monitoring" section.

        Args:
            config: Monitoring configuration.

        Returns:
            True if the configuration is valid.
        """
        if not isinstance(config, dict):
            self._add_error("monitoring", f"Must be a dict, got {type(config).__name__}")
            return False

        valid = True

        # Check the known boolean fields
        if "enable_resource_monitoring" in config:
            if not isinstance(config["enable_resource_monitoring"], bool):
                self._add_error("monitoring.enable_resource_monitoring", "Must be boolean")
                valid = False

        if "enable_process_monitoring" in config:
            if not isinstance(config["enable_process_monitoring"], bool):
                self._add_error("monitoring.enable_process_monitoring", "Must be boolean")
                valid = False

        if "enable_screenshot_on_error" in config:
            if not isinstance(config["enable_screenshot_on_error"], bool):
                self._add_error("monitoring.enable_screenshot_on_error", "Must be boolean")
                valid = False

        return valid

    def validate_network_config(self, config: Any) -> bool:
        """
        Validate the "network" section.

        Args:
            config: Network configuration.

        Returns:
            True if the configuration is valid.
        """
        if not isinstance(config, dict):
            self._add_error("network", f"Must be a dict, got {type(config).__name__}")
            return False

        valid = True

        # Validate the check intervals
        intervals = ["internet_check_interval", "server_check_interval", "cctv_check_interval"]

        for interval_name in intervals:
            if interval_name in config:
                value = config[interval_name]
                if not isinstance(value, (int, float)) or value <= 0:
                    self._add_error(f"network.{interval_name}", f"Must be a positive number, got {value}")
                    valid = False

        return valid

    def validate_logging_config(self, config: Any) -> bool:
        """
        Validate the "logging" section.

        Args:
            config: Logging configuration.

        Returns:
            True if the configuration is valid.
        """
        if not isinstance(config, dict):
            self._add_error("logging", f"Must be a dict, got {type(config).__name__}")
            return False

        valid = True

        # Check log_level
        if "log_level" in config:
            valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
            if config["log_level"] not in valid_levels:
                self._add_error(
                    "logging.log_level",
                    f"Invalid log level: '{config['log_level']}'. Allowed: {', '.join(valid_levels)}"
                )
                valid = False

        # Check the boolean options
        bool_options = ["enable_file_logging", "enable_console_logging"]
        for option in bool_options:
            if option in config:
                if not isinstance(config[option], bool):
                    self._add_error(f"logging.{option}", "Must be boolean")
                    valid = False

        return valid

    # ========================================================================
    # Main validation entry point
    # ========================================================================

    def validate_config(self, config: Dict[str, Any]) -> Tuple[bool, List[ValidationError], List[ValidationError]]:
        """
        Validate the whole configuration.
        Supports both the new (monitors[]) and legacy (PROGRAM_TO_RUN) formats.

        Args:
            config: Configuration dict to validate.

        Returns:
            Tuple (is_valid, errors, warnings).
        """
        self._log_info("Starting configuration validation")

        # Clear previous results
        self.clear_errors()

        # Detect the configuration format
        if "monitors" in config and isinstance(config.get("monitors"), list):
            self._validate_monitors_config(config)
        else:
            # Legacy format
            self._validate_legacy_config(config)

        # Validate the shared sections
        if "monitoring" in config:
            self._log_debug("Validating monitoring section")
            self.validate_monitoring_config(config["monitoring"])

        if "network" in config:
            self._log_debug("Validating network section")
            self.validate_network_config(config["network"])

        if "logging" in config:
            self._log_debug("Validating logging section")
            self.validate_logging_config(config["logging"])

        if "schedule" in config:
            self._log_debug("Validating schedule section")
            self._validate_schedule_config(config["schedule"])

        if "kiosk" in config:
            self._log_debug("Validating kiosk section")
            self._validate_kiosk_config(config["kiosk"])

        # Did validation pass?
        is_valid = len(self.errors) == 0

        if is_valid:
            self._log_info(f"Validation PASSED (0 errors, {len(self.warnings)} warnings)")
        else:
            self._log_error(f"Validation FAILED ({len(self.errors)} errors, {len(self.warnings)} warnings)")

        return is_valid, self.errors.copy(), self.warnings.copy()

    def _validate_monitors_config(self, config: Dict[str, Any]):
        """Validate the new monitors[] configuration format."""
        monitors = config.get("monitors", [])

        if not monitors:
            self._add_error("monitors", "Monitors list is empty - at least one monitor must be configured")
            return

        monitor_indices = []

        for idx, monitor in enumerate(monitors):
            prefix = f"monitors[{idx}]"

            if not isinstance(monitor, dict):
                self._add_error(prefix, f"Monitor entry must be a dict, got {type(monitor).__name__}")
                continue

            # Validate monitor_index
            monitor_index = monitor.get("monitor_index")
            if monitor_index is None:
                self._add_warning(f"{prefix}.monitor_index", "Missing monitor_index, defaulting to 0")
            elif not isinstance(monitor_index, int) or monitor_index < 0:
                self._add_error(f"{prefix}.monitor_index", f"Must be a non-negative integer, got {monitor_index}")
            else:
                if monitor_index in monitor_indices:
                    self._add_warning(f"{prefix}.monitor_index", f"Duplicate monitor_index: {monitor_index}")
                monitor_indices.append(monitor_index)

            # Validate app_type
            app_type = monitor.get("app_type")
            if not app_type:
                self._add_error(f"{prefix}.app_type", "app_type is required")
                continue

            all_supported = SupportedPrograms.ALL_PROGRAMS + ["HikViewer", "iVMS-4200"]
            if app_type not in all_supported:
                self._add_error(
                    f"{prefix}.app_type",
                    f"Unsupported app type: '{app_type}'. Allowed: {', '.join(SupportedPrograms.ALL_PROGRAMS)}"
                )
                continue

            # Validate browser-specific fields
            if app_type in SupportedPrograms.BROWSER_PROGRAMS:
                self._validate_browser_monitor(monitor, prefix)

            # Validate camera-viewer-specific fields
            if app_type in ("HikvisionViewer", "HikViewer"):
                self._validate_camera_monitor(monitor, prefix)

            # Validate iVMS-specific fields
            if app_type in ("iVMS", "iVMS-4200"):
                self._validate_ivms_monitor(monitor, prefix)

    def _validate_browser_monitor(self, monitor: Dict[str, Any], prefix: str):
        """Validate a browser monitor configuration."""
        report_name = monitor.get("report_name")
        report_url = monitor.get("report_url")

        # Either report_name or report_url is required
        if not report_name and not report_url:
            self._add_error(f"{prefix}", "Browser monitor must have 'report_name' or 'report_url'")
            return

        if report_name and report_name not in SupportedReports.ALL_REPORTS:
            self._add_error(
                f"{prefix}.report_name",
                f"Unsupported report: '{report_name}'. Allowed: {', '.join(SupportedReports.ALL_REPORTS)}"
            )

        # Validate refresh_interval
        refresh = monitor.get("refresh_interval_minutes")
        if refresh is not None:
            if not isinstance(refresh, (int, float)) or refresh < 0:
                self._add_error(f"{prefix}.refresh_interval_minutes", f"Must be a non-negative number, got {refresh}")

    def _validate_camera_monitor(self, monitor: Dict[str, Any], prefix: str):
        """Validate a native camera-viewer monitor configuration."""
        cameras = monitor.get("cameras", [])
        if not cameras:
            self._add_warning(f"{prefix}.cameras", "No cameras configured for the camera viewer")

        for cam_idx, cam in enumerate(cameras):
            if not isinstance(cam, str) or ":" not in cam:
                self._add_error(
                    f"{prefix}.cameras[{cam_idx}]",
                    f"Invalid camera format: '{cam}'. Expected 'NVR_NAME:CHANNEL'"
                )

        # Validate substream
        substream = monitor.get("substream")
        if substream and substream not in ("main", "sub", "third"):
            self._add_error(f"{prefix}.substream", f"Invalid substream: '{substream}'. Allowed: main, sub, third")

    def _validate_ivms_monitor(self, monitor: Dict[str, Any], prefix: str):
        """Validate an iVMS-4200 monitor configuration."""
        exe_path = monitor.get("executable_path")
        if exe_path:
            if not Path(exe_path).exists():
                self._add_warning(f"{prefix}.executable_path", f"Executable not found: {exe_path}")

    def _validate_schedule_config(self, config: Dict[str, Any]):
        """Validate the "schedule" section."""
        if not isinstance(config, dict):
            self._add_error("schedule", f"Must be a dict, got {type(config).__name__}")
            return

        restart_hour = config.get("restart_hour")
        if restart_hour is not None:
            if not isinstance(restart_hour, int) or restart_hour < 0 or restart_hour > 23:
                self._add_error("schedule.restart_hour", f"Must be 0-23, got {restart_hour}")

        restart_minute = config.get("restart_minute")
        if restart_minute is not None:
            if not isinstance(restart_minute, int) or restart_minute < 0 or restart_minute > 59:
                self._add_error("schedule.restart_minute", f"Must be 0-59, got {restart_minute}")

    def _validate_kiosk_config(self, config: Dict[str, Any]):
        """Validate the "kiosk" section."""
        if not isinstance(config, dict):
            self._add_error("kiosk", f"Must be a dict, got {type(config).__name__}")
            return

        mouse_hold = config.get("mouse_hold_duration_seconds")
        if mouse_hold is not None:
            if not isinstance(mouse_hold, (int, float)) or mouse_hold <= 0:
                self._add_error("kiosk.mouse_hold_duration_seconds", f"Must be positive number, got {mouse_hold}")

    def _validate_legacy_config(self, config: Dict[str, Any]):
        """Validate the legacy configuration format (PROGRAM_TO_RUN)."""
        program_to_run = config.get("PROGRAM_TO_RUN")
        second_program = config.get("SECOND_PROGRAM_TO_RUN")

        self._log_debug(f"Validating PROGRAM_TO_RUN: {program_to_run}")
        self.validate_program_to_run(program_to_run)

        self._log_debug(f"Validating SECOND_PROGRAM_TO_RUN: {second_program}")
        self.validate_second_program_to_run(second_program)

        self._log_debug(f"Validating REPORT_NAME: {config.get('REPORT_NAME')}")
        self.validate_report_name(config.get("REPORT_NAME"), program_to_run)

        self._log_debug(f"Validating REPORT_REFRESH_INTERVAL: {config.get('REPORT_REFRESH_INTERVAL')}")
        self.validate_report_refresh_interval(config.get("REPORT_REFRESH_INTERVAL"))

        # Validate the boolean options
        self.validate_boolean_option("PERFORM_SCHEDULE_RESTART", config.get("PERFORM_SCHEDULE_RESTART", True))
        self.validate_boolean_option("PERFORM_INTERNET_CONNECTION_CHECK", config.get("PERFORM_INTERNET_CONNECTION_CHECK", True))
        self.validate_boolean_option("PERFORM_CCTV_CONNECTION_CHECK", config.get("PERFORM_CCTV_CONNECTION_CHECK", False))

        # Validate the CCTV camera list
        self._log_debug(f"Validating CCTV_CAMERA_TO_VIEW: {config.get('CCTV_CAMERA_TO_VIEW')}")
        self.validate_cctv_camera_list(config.get("CCTV_CAMERA_TO_VIEW"), program_to_run, second_program)

        # Additional logical checks
        self._log_debug("Validating logical consistency")
        self._validate_logical_consistency(config)

    def _validate_logical_consistency(self, config: Dict[str, Any]):
        """
        Check the logical consistency of the configuration.

        Args:
            config: Configuration to check.
        """
        program = config.get("PROGRAM_TO_RUN")
        second_program = config.get("SECOND_PROGRAM_TO_RUN")
        report_name = config.get("REPORT_NAME")
        cctv_check = config.get("PERFORM_CCTV_CONNECTION_CHECK", False)

        # If the primary program is the camera viewer, a report is unexpected
        if program == SupportedPrograms.HIKVISION_VIEWER and report_name:
            self._add_warning(
                "REPORT_NAME",
                "Report is configured but the main program is the camera viewer"
            )

        # CCTV check is enabled but no camera viewer is configured
        if cctv_check and program != SupportedPrograms.HIKVISION_VIEWER and second_program != SupportedPrograms.HIKVISION_VIEWER:
            self._add_warning(
                "PERFORM_CCTV_CONNECTION_CHECK",
                "CCTV check is enabled but no camera viewer is configured"
            )

        # A camera viewer is configured but the CCTV check is disabled
        if (program == SupportedPrograms.HIKVISION_VIEWER or second_program == SupportedPrograms.HIKVISION_VIEWER) and not cctv_check:
            self._add_warning(
                "PERFORM_CCTV_CONNECTION_CHECK",
                "A camera viewer is configured but the CCTV check is disabled"
            )

        # The same program should not be set twice
        if program and second_program and program == second_program:
            self._add_warning(
                "SECOND_PROGRAM_TO_RUN",
                f"Same program ({program}) is set as both primary and secondary"
            )

    # ========================================================================
    # Helpers
    # ========================================================================

    def get_validation_summary(self) -> str:
        """
        Return a textual summary of the validation results.

        Returns:
            The validation summary.
        """
        summary = []

        if self.errors:
            summary.append(f"ERRORS ({len(self.errors)}):")
            for error in self.errors:
                summary.append(f"  - {error}")

        if self.warnings:
            summary.append(f"WARNINGS ({len(self.warnings)}):")
            for warning in self.warnings:
                summary.append(f"  - {warning}")

        if not self.errors and not self.warnings:
            summary.append("Configuration is valid (no errors or warnings)")

        return "\n".join(summary)

    def print_validation_results(self):
        """Print the validation results."""
        print(self.get_validation_summary())

    def has_errors(self) -> bool:
        """Return whether there are validation errors."""
        return len(self.errors) > 0

    def has_warnings(self) -> bool:
        """Return whether there are validation warnings."""
        return len(self.warnings) > 0

    def get_errors_dict(self) -> List[Dict[str, str]]:
        """Return the errors as a list of dicts."""
        return [error.to_dict() for error in self.errors]

    def get_warnings_dict(self) -> List[Dict[str, str]]:
        """Return the warnings as a list of dicts."""
        return [warning.to_dict() for warning in self.warnings]
