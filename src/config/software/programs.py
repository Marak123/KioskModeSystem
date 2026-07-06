"""
SupportedPrograms - List of supported applications and how to launch them.
"""

from typing import List, Dict

from .global_settings import GlobalSettings

# Resolve the Chrome binary once at import time (portable build or system install)
_CHROME_BINARY = GlobalSettings.get_chrome_binary()
_CHROME_PATH = str(_CHROME_BINARY) if _CHROME_BINARY else "chrome.exe"


class SupportedPrograms:
    """Registry of the applications the kiosk can launch on a monitor."""

    # Program identifiers
    FIREFOX = "Firefox"
    CHROME = "Chrome"
    EDGE = "Edge"
    HIKVISION_VIEWER = "HikvisionViewer"
    IVMS_4200 = "iVMS"

    # Every supported program identifier
    ALL_PROGRAMS: List[str] = [FIREFOX, CHROME, EDGE, HIKVISION_VIEWER, IVMS_4200]

    # Mapping of program identifiers to their executable path / command
    PROGRAM_PATHS: Dict[str, str] = {
        FIREFOX: "firefox.exe",
        CHROME: _CHROME_PATH,
        EDGE: "msedge.exe",
        # External native viewer (see https://github.com/Marak123/HikVision-KioskMode-Viewer)
        HIKVISION_VIEWER: str(GlobalSettings.HIKVISION_VIEWER_PATH),
        IVMS_4200: r"C:\Program Files (x86)\iVMS-4200 Site\iVMS-4200 Client\Client\iVMS-4200.Framework.C.exe",
    }

    # Programs backed by a web browser (Selenium-controlled)
    BROWSER_PROGRAMS: List[str] = [FIREFOX, CHROME, EDGE]

    # Programs that display cameras through a native viewer
    CAMERA_PROGRAMS: List[str] = [HIKVISION_VIEWER, IVMS_4200]

    # Native (non-browser) programs
    SPECIAL_PROGRAMS: List[str] = [HIKVISION_VIEWER, IVMS_4200]

    # Process names used for health/liveness monitoring
    PROCESS_NAMES: Dict[str, str] = {
        FIREFOX: "firefox.exe",
        CHROME: "chrome.exe",
        EDGE: "msedge.exe",
        HIKVISION_VIEWER: "HikvisionViewer.exe",
        IVMS_4200: "iVMS-4200.Framework.C.exe",
    }
