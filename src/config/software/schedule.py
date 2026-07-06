"""
ScheduleSettings - Default settings for the scheduled restart feature.
"""


class ScheduleSettings:
    """Scheduled restart configuration."""

    # Scheduled restart time (24-hour format)
    SCHEDULED_RESTART_HOUR = 2
    SCHEDULED_RESTART_MINUTE = 0

    # Days of week for the restart (0 = Monday, 6 = Sunday)
    # None = every day, [] = never
    RESTART_DAYS = [0, 1, 2, 3, 4]  # Monday - Friday

    # Countdown before the restart actually happens (seconds)
    RESTART_COUNTDOWN = 5

    # How long before the restart a warning is shown (seconds)
    RESTART_WARNING_TIME = 5
