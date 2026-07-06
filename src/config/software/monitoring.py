"""
MonitoringSettings - System monitoring thresholds and intervals.
"""


class MonitoringSettings:
    """System monitoring configuration."""

    # Check intervals (seconds)
    HEALTH_CHECK_INTERVAL = 60  # Application health check, once per minute
    RESOURCE_CHECK_INTERVAL = 300  # System resource sampling, every 5 minutes
    PROCESS_CHECK_INTERVAL = 30  # Process liveness check, every 30 seconds

    # System resource alert thresholds (percent)
    CPU_THRESHOLD = 90  # CPU usage
    MEMORY_THRESHOLD = 85  # RAM usage
    DISK_THRESHOLD = 90  # Disk usage

    # Maximum log file size (MB)
    MAX_LOG_SIZE_MB = 50

    # How long to keep logs (days)
    LOG_RETENTION_DAYS = 180

    # How long to keep error screenshots (days)
    SCREENSHOT_RETENTION_DAYS = 7

    # Log formatting
    LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
