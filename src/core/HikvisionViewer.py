"""
HikvisionViewer - Launcher for the external "HikVision Kiosk Mode Viewer" app.

This class only *launches and supervises* a companion native application; that
viewer is not part of this repository. Get it here:
    https://github.com/Marak123/HikVision-KioskMode-Viewer

Place the built HikvisionViewer.exe in bin/ (or point "executable_path" at it in
your monitor config). The viewer is started with CLI arguments describing the
cameras, stream, layout, and optional password.
"""

from typing import Dict, Any, List, Optional

from src.core.NativeApp import NativeApp

try:
    from SoftwareConfiguration import GlobalSettings
except ImportError:
    GlobalSettings = None


class HikViewerApp(NativeApp):
    """
    Launcher for the external HikVision Kiosk Mode Viewer.

    Configuration (config dict):
        - executable_path: path to HikvisionViewer.exe (optional; defaults to GlobalSettings)
        - cameras: list of cameras like ["NVR1:3", "NVR2:20", ...] (required)
        - substream: stream type ("sub" or "main", default "sub")
        - layout: window layout, e.g. "2x2", "3x3" (optional)
        - password: recorder password (optional)

    Example monitor configuration:
        {
            "monitor_index": 1,
            "app_type": "HikViewer",
            "cameras": ["NVR1:3", "NVR2:20"],
            "substream": "sub",
            "layout": "2x2",
            "password": "your-password"
        }
    """

    def __init__(self, config: Dict[str, Any], monitor_index: int = 0, logger=None):
        """
        Args:
            config: Monitor/application configuration.
            monitor_index: Monitor index.
            logger: Optional logger.
        """
        super().__init__(config, monitor_index, logger)

    @property
    def app_type(self) -> str:
        """Application type name."""
        return "HikViewer"

    def _get_executable_path(self) -> str:
        """
        Return the path to the HikViewer executable.

        Priority:
            1. config["executable_path"] - explicit path from configuration
            2. GlobalSettings.HIKVISION_VIEWER_PATH - default path (bin/)

        Returns:
            Path to HikvisionViewer.exe.
        """
        # Explicit path from configuration
        custom_path = self.config.get("executable_path")
        if custom_path:
            return str(custom_path)

        # Default path from GlobalSettings
        if GlobalSettings and hasattr(GlobalSettings, "HIKVISION_VIEWER_PATH"):
            return str(GlobalSettings.HIKVISION_VIEWER_PATH)

        # Fallback
        return "HikvisionViewer.exe"

    def _get_launch_args(self) -> List[str]:
        """
        Build the CLI argument list for HikViewer.

        Arguments:
            -c NVR1:3 NVR2:20   Cameras to display
            -s sub               Stream type (sub/main)
            -k                   Kiosk mode (always enabled)
            -l 2x2               Window layout (optional)
            -p PASSWORD          Recorder password (optional)

        Returns:
            List of CLI arguments.
        """
        args: List[str] = []

        # Cameras (-c NVR1:3 NVR2:20)
        cameras: List[str] = self.config.get("cameras", [])
        if cameras:
            args.append("-c")
            args.extend(cameras)

        # Stream (-s sub)
        substream: str = self.config.get("substream", "sub")
        args.extend(["-s", substream])

        # Kiosk mode (-k) - always enabled
        args.append("-k")

        # Layout (-l 2x2) - optional
        layout: Optional[str] = self.config.get("layout")
        if layout:
            args.extend(["-l", layout])

        # Password (-p PASSWORD) - only if provided in the config
        password: Optional[str] = self.config.get("password")
        if password:
            args.extend(["-p", password])

        return args

    def _get_window_title_pattern(self) -> str:
        """
        Return the HikViewer window title pattern.

        The window title may be "HikViewer" or "Hikvision Viewer", so we match the
        common fragment "hikvi" (case-insensitive in NativeApp).

        Returns:
            Window title pattern.
        """
        return "hikvi"

    def _get_process_name(self) -> str:
        """
        Return the HikViewer process name.

        Returns:
            Process name.
        """
        return "HikvisionViewer.exe"
