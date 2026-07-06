"""
HotkeySettings - Keyboard shortcut definitions for the kiosk.
"""


class HotkeySettings:
    """Keyboard shortcut configuration."""

    # Shortcut definitions (consumed by the keyboard/pynput handlers)
    HOTKEYS = {
        "EXIT_KIOSK": {
            "keys": ["ctrl", "alt", "h"],
            "description": "Exit kiosk mode (requires password)",
            "requires_password": True,
        },
        "RESTART_APPLICATION": {
            "keys": ["ctrl", "alt", "r"],
            "description": "Restart the displayed applications",
            "requires_password": False,
        },
        "RESTART_COMPUTER": {
            "keys": ["ctrl", "alt", "p"],
            "description": "Restart the computer",
            "requires_password": True,
        },
        "SWITCH_APPLICATION": {
            "keys": ["ctrl", "alt", "o"],
            "description": "Switch between applications/monitors",
            "requires_password": False,
        },
    }

    # How long the right mouse button must be held to switch applications (seconds)
    MOUSE_HOLD_DURATION = 3
