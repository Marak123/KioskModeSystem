"""
NetworkSettings + CCTVCameraSettings - Network settings and optional camera helpers.

All addresses below are neutral examples. Override them per-host in your
<HOSTNAME>_config.json (see the "network" section) to match your environment.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from src.config.software.global_settings import GlobalSettings


class NetworkSettings:
    """Network settings and reachability targets."""

    # Hosts used to verify internet/LAN connectivity. Replace with a host that is
    # meaningful on your network (e.g. your gateway or an internal server).
    INTERNET_CHECK_HOSTS: List[str] = [
        "8.8.8.8",  # Public DNS (example)
        "1.1.1.1",  # Public DNS (example)
    ]

    # Timeout for connectivity checks (seconds)
    CONNECTION_TIMEOUT = 5

    # Optional NVR / recorder definitions used only by a native camera viewer.
    # These are placeholder examples - change or clear them for your setup.
    CCTV_RECORDERS: List[Dict[str, Any]] = [
        {
            "name": "NVR1",
            "ip": "192.168.1.201",
            "port": 80,
            "description": "Example recorder 1",
        },
        {
            "name": "NVR2",
            "ip": "192.168.1.202",
            "port": 80,
            "description": "Example recorder 2",
        },
    ]

    # Folder used when writing status files to a shared/synced location
    STATUS_SERVER_PATH = Path(GlobalSettings.DATA_DIR, "status")

    STATUS_FILE_EXTENSION = ".status.json"

    @classmethod
    def get_recorder_by_name(cls, name: str) -> Optional[Dict[str, Any]]:
        """Return the recorder configuration for a given name."""
        for recorder in cls.CCTV_RECORDERS:
            if recorder["name"] == name:
                return recorder
        return None

    @classmethod
    def get_all_recorder_names(cls) -> List[str]:
        """Return the names of all configured recorders."""
        return [recorder["name"] for recorder in cls.CCTV_RECORDERS]


class CCTVCameraSettings:
    """Helpers for parsing/validating camera identifiers used by a native viewer."""

    # Camera identifier format: "RECORDER_NAME:CHANNEL_NUMBER"
    # Example: "NVR1:3" means channel 3 on recorder NVR1.

    @staticmethod
    def parse_camera_string(camera_str: str) -> Optional[Dict[str, Any]]:
        """
        Parse a camera identifier into a dictionary.

        Args:
            camera_str: Identifier in the form "NVR1:3".

        Returns:
            Dict with 'nvr' and 'camera' keys, or None if the format is invalid.
        """
        try:
            if ":" not in camera_str:
                return None

            nvr_name, camera_num = camera_str.split(":", 1)
            camera_num = int(camera_num)

            # The recorder must be known
            if nvr_name not in NetworkSettings.get_all_recorder_names():
                return None

            return {
                "nvr": nvr_name,
                "camera": camera_num,
                "nvr_config": NetworkSettings.get_recorder_by_name(nvr_name),
            }
        except (ValueError, AttributeError):
            return None

    @staticmethod
    def parse_camera_list(camera_list: List[str]) -> List[Dict[str, Any]]:
        """
        Parse a list of camera identifiers.

        Args:
            camera_list: e.g. ["NVR1:3", "NVR2:20"].

        Returns:
            List of successfully parsed camera dictionaries.
        """
        parsed = []
        for camera_str in camera_list:
            camera_data = CCTVCameraSettings.parse_camera_string(camera_str)
            if camera_data:
                parsed.append(camera_data)
        return parsed

    @staticmethod
    def validate_camera_string(camera_str: str) -> Tuple[bool, str]:
        """
        Validate a single camera identifier.

        Args:
            camera_str: Identifier to validate.

        Returns:
            Tuple (is_valid, error_message).
        """
        if not camera_str or not isinstance(camera_str, str):
            return False, "Camera string cannot be empty"

        if ":" not in camera_str:
            return False, "Invalid format. Expected 'NVR_NAME:CHANNEL_NUMBER'"

        try:
            nvr_name, camera_num_str = camera_str.split(":", 1)

            # The recorder must be known
            if nvr_name not in NetworkSettings.get_all_recorder_names():
                return (
                    False,
                    f"Unknown recorder: '{nvr_name}'. Available: {', '.join(NetworkSettings.get_all_recorder_names())}",
                )

            # The channel number must be an integer
            camera_num = int(camera_num_str)

            if camera_num < 1:
                return False, f"Channel number must be positive, got {camera_num}"

            if camera_num > 64:  # Recorders typically support up to 64 channels
                return False, f"Channel number too high: {camera_num} (max 64)"

            return True, ""

        except ValueError:
            return False, f"Invalid channel number: '{camera_num_str}' is not a number"

    @staticmethod
    def format_camera_string(nvr_name: str, camera_num: int) -> str:
        """
        Build a camera identifier string.

        Args:
            nvr_name: Recorder name.
            camera_num: Channel number.

        Returns:
            Formatted identifier "NVR_NAME:CHANNEL_NUMBER".
        """
        return f"{nvr_name}:{camera_num}"
