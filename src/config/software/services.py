"""
RequiredServices - Background processes the kiosk keeps alive.

These are optional helper processes (for example a cloud-sync client used to
distribute the portable folder, a VPN client, or a remote-access tool). The list
below is only an example - adjust it to match your environment, or leave it empty
if you do not need any background helpers.
"""

from typing import List, Dict, Any


class RequiredServices:
    """Background processes that should stay running."""

    # Processes that should always be running while the kiosk is active.
    #
    # Example entries you might add:
    #   - a cloud-sync client (OneDrive / Dropbox / Google Drive)
    #   - a VPN client
    #   - a remote-access tool (TeamViewer / AnyDesk / RustDesk)
    REQUIRED_PROCESSES: List[Dict[str, Any]] = [
        {
            "name": "OneDrive",
            "process": "OneDrive.exe",
            "path": None,  # Located automatically when possible
            "description": "Cloud sync client (example - remove if not used)",
        },
    ]

    @classmethod
    def get_process_names(cls) -> List[str]:
        """Return the list of process names to monitor."""
        return [proc["process"] for proc in cls.REQUIRED_PROCESSES]
