"""
DefaultConfigValues - Built-in default configuration values.
"""

from .programs import SupportedPrograms
from .security import SecuritySettings


class DefaultConfigValues:
    """Default configuration for a brand-new host."""

    DEFAULT_CONFIG = {
        "PROGRAM_TO_RUN": SupportedPrograms.FIREFOX,  # Firefox for HTML dashboards
        "SECOND_PROGRAM_TO_RUN": None,  # Optional second program
        "REPORT_NAME": "ExampleDashboard",
        "REPORT_REFRESH_INTERVAL": 15,  # minutes
        "PERFORM_SCHEDULE_RESTART": True,
        "PERFORM_INTERNET_CONNECTION_CHECK": True,
        "PERFORM_CCTV_CONNECTION_CHECK": False,  # Only when using a camera viewer
        "CCTV_CAMERA_TO_VIEW": [],  # e.g. ["NVR1:3", "NVR2:20", "NVR3:12"]
        # Admin password (stored as a salted SHA-256 hash)
        "admin_password_hash": SecuritySettings.generate_default_password_hash(),
        # Optional extra sections
        "monitoring": {
            "enable_resource_monitoring": True,
            "enable_process_monitoring": True,
            "enable_screenshot_on_error": True,
        },
        "network": {
            "internet_check_interval": 300,  # seconds
            "server_check_interval": 60,
            "cctv_check_interval": 120,
        },
        "logging": {
            "log_level": "INFO",  # DEBUG, INFO, WARNING, ERROR, CRITICAL
            "enable_file_logging": True,
            "enable_console_logging": True,
        },
    }
