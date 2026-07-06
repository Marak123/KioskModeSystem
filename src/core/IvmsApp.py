"""
IvmsApp - Launcher for the Hikvision iVMS-4200 desktop client.

iVMS-4200 is Hikvision's standard desktop application for managing surveillance
devices (cameras, NVRs). It is launched as a standalone process with no special
CLI arguments. The application itself is third-party software you install
separately - this class only launches and supervises it.
"""

from typing import Dict, Any, List, Optional

from src.core.NativeApp import NativeApp


# Default iVMS-4200 installation path
_DEFAULT_IVMS_PATH = (
    r"C:\Program Files (x86)\iVMS-4200 Site\iVMS-4200 Client\Client\iVMS-4200.Framework.C.exe"
)


class IvmsApp(NativeApp):
    r"""
    Launcher for the Hikvision iVMS-4200 client.

    Configuration (config dict):
        - executable_path: path to iVMS-4200.Framework.C.exe (optional; default install path)

    Example monitor configuration::

        {
            "monitor_index": 1,
            "app_type": "iVMS",
            "executable_path": "C:\Program Files (x86)\iVMS-4200 Site\iVMS-4200 Client\Client\iVMS-4200.Framework.C.exe"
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
        return "iVMS"

    def _get_executable_path(self) -> str:
        """
        Return the path to the iVMS-4200 executable.

        Priority:
            1. config["executable_path"] - explicit path from configuration
            2. The default iVMS-4200 installation path

        Returns:
            Path to iVMS-4200.Framework.C.exe.
        """
        custom_path = self.config.get("executable_path")
        if custom_path:
            return str(custom_path)

        return _DEFAULT_IVMS_PATH

    def _get_launch_args(self) -> List[str]:
        """
        Return the CLI arguments for iVMS-4200.

        iVMS-4200 needs no special launch arguments.

        Returns:
            An empty list.
        """
        return []

    def _get_window_title_pattern(self) -> str:
        """
        Return the iVMS-4200 window title pattern.

        Returns:
            Window title pattern.
        """
        return "iVMS-4200"

    def _get_process_name(self) -> str:
        """
        Return the iVMS-4200 process name.

        Returns:
            Process name.
        """
        return "iVMS-4200.Framework.C.exe"
