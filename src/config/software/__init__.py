"""
Software Configuration Package - Re-exports all configuration classes.
"""

from src.config.software.global_settings import GlobalSettings
from src.config.software.programs import SupportedPrograms
from src.config.software.reports import SupportedReports
from src.config.software.network import NetworkSettings, CCTVCameraSettings
from src.config.software.monitoring import MonitoringSettings
from src.config.software.schedule import ScheduleSettings
from src.config.software.security import SecuritySettings
from src.config.software.hotkeys import HotkeySettings
from src.config.software.services import RequiredServices
from src.config.software.defaults import DefaultConfigValues

__all__ = [
    "GlobalSettings", "SupportedPrograms", "SupportedReports",
    "NetworkSettings", "CCTVCameraSettings", "MonitoringSettings",
    "ScheduleSettings", "SecuritySettings", "HotkeySettings",
    "RequiredServices", "DefaultConfigValues",
]
