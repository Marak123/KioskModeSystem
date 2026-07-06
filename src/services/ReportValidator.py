"""
ReportValidator - Validates on-page report/dashboard content.

Provides configurable checks for HTML elements on a loaded page:
- Define CSS elements that must be present (success_elements)
- Read text from status_element and map it to an action
- Each report can have its own validation configuration

Configuration in monitors[].report_validation:
{
    "enabled": true,
    "check_interval_seconds": 30,
    "success_elements": [".report-content", "[data-report-ready]"],
    "status_element": ".report-status",
    "status_actions": {
        "No data": {"action": "wait", "recheck_seconds": 300},
        "Error": {"action": "refresh_page"},
        "Loading": {"action": "wait", "recheck_seconds": 30}
    },
    "default_action": {"action": "refresh_page", "delay_seconds": 60}
}

Available actions:
    - "wait"           : Do nothing, wait. Optional recheck_seconds.
    - "refresh_page"   : Refresh the page (Selenium refresh). Optional delay_seconds.
    - "restart_browser": Restart the whole browser.
    - "do_nothing"     : Ignore - never take action.
"""

import time
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime


class ReportValidationConfig:
    """Validation configuration for a single report/monitor."""

    def __init__(self, config: Dict[str, Any]):
        self.enabled: bool = config.get("enabled", False)
        self.check_interval: int = config.get("check_interval_seconds", 30)
        self.success_elements: List[str] = config.get("success_elements", [])
        self.status_element: Optional[str] = config.get("status_element", None)
        self.status_actions: Dict[str, Dict] = config.get("status_actions", {})
        self.default_action: Dict[str, Any] = config.get("default_action", {
            "action": "refresh_page",
            "delay_seconds": 60,
        })

    def get_action_for_status(self, status_text: str) -> Dict[str, Any]:
        """
        Return the action to take based on the status text.

        Args:
            status_text: Text read from status_element.

        Returns:
            Dict with an 'action' key and optional parameters.
        """
        # Look for an exact match
        if status_text in self.status_actions:
            return self.status_actions[status_text]

        # Look for a partial match (case-insensitive)
        status_lower = status_text.lower().strip()
        for pattern, action in self.status_actions.items():
            if pattern.lower().strip() in status_lower:
                return action

        # Empty text - check the empty-string key
        if not status_text.strip() and "" in self.status_actions:
            return self.status_actions[""]

        # Default action
        return self.default_action


class ReportValidator:
    """
    Report validator - checks HTML elements and decides on an action.

    Usage:
        validator = ReportValidator(validation_config, browser_app, logger)
        action = validator.validate()
        # action = {"action": "refresh_page", "delay_seconds": 60}
        # or       {"action": "wait", "recheck_seconds": 300}
    """

    def __init__(self, config: Dict[str, Any], browser_app=None, logger=None):
        """
        Args:
            config: The report_validation section of the monitor configuration.
            browser_app: BrowserApp instance (for checking elements).
            logger: Logger.
        """
        self.config = ReportValidationConfig(config)
        self._browser_app = browser_app
        self.logger = logger
        self._last_check_time: Optional[datetime] = None
        self._last_action_time: Optional[datetime] = None
        self._pending_action: Optional[Dict[str, Any]] = None
        self._pending_action_execute_at: Optional[float] = None

    def is_enabled(self) -> bool:
        return self.config.enabled

    def is_check_due(self) -> bool:
        """Return whether it is time for another check."""
        if not self.config.enabled:
            return False
        if self._last_check_time is None:
            return True
        elapsed = (datetime.now() - self._last_check_time).total_seconds()
        return elapsed >= self.config.check_interval

    def validate(self) -> Optional[Dict[str, Any]]:
        """
        Run report validation.

        Returns:
            Dict with an action to take, or None if everything is OK.
            'action' key: 'wait' | 'refresh_page' | 'restart_browser' | 'do_nothing'
        """
        if not self.config.enabled or not self._browser_app:
            return None

        self._last_check_time = datetime.now()

        # Check for a pending delayed action
        if self._pending_action and self._pending_action_execute_at:
            if time.time() >= self._pending_action_execute_at:
                action = self._pending_action
                self._pending_action = None
                self._pending_action_execute_at = None
                self._log(f"Executing delayed action: {action['action']}")
                return action
            return None  # Wait for execution

        # 1. Check success_elements
        success = self._check_success_elements()
        if success:
            self._pending_action = None
            self._pending_action_execute_at = None
            return None  # Report loaded correctly

        # 2. Check status_element
        if self.config.status_element:
            status_text = self._get_status_text()
            if status_text is not None:
                action = self.config.get_action_for_status(status_text)
                self._log(
                    f"Status text: '{status_text[:50]}' -> action: {action.get('action')}"
                )
                return self._process_action(action)

        # 3. No success elements and no status - use default_action
        self._log("No success elements found, using default action")
        return self._process_action(self.config.default_action)

    def _check_success_elements(self) -> bool:
        """Return whether any of the success_elements are present on the page."""
        if not self.config.success_elements:
            return True  # No elements to check = OK

        for selector in self.config.success_elements:
            try:
                found = self._browser_app.check_data_loaded(selector, timeout=3)
                if found:
                    return True  # One present element is enough
            except Exception as e:
                self._log(f"Error checking element '{selector}': {e}")

        return False

    def _get_status_text(self) -> Optional[str]:
        """Read the text from status_element."""
        if not self.config.status_element:
            return None

        try:
            text = self._browser_app.get_page_element_text(self.config.status_element)
            return text.strip() if text else ""
        except Exception as e:
            self._log(f"Error reading status element: {e}")
            return None

    def _process_action(self, action: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process an action - handles delay_seconds."""
        if not action:
            return None

        action_type = action.get("action", "do_nothing")

        if action_type == "do_nothing":
            return None

        if action_type == "wait":
            recheck = action.get("recheck_seconds")
            if recheck:
                self._last_check_time = datetime.now()
                # Push the next check further out
                self.config.check_interval = max(self.config.check_interval, recheck)
            return None

        # Delayed actions
        delay = action.get("delay_seconds", 0)
        if delay > 0 and self._pending_action is None:
            self._pending_action = action
            self._pending_action_execute_at = time.time() + delay
            self._log(f"Action '{action_type}' delayed by {delay}s")
            return None

        return action

    def _log(self, message: str):
        if self.logger:
            try:
                self.logger.debug(f"[ReportValidator] {message}")
            except Exception:
                pass

    def get_status(self) -> Dict[str, Any]:
        """Validator status for diagnostics."""
        return {
            "enabled": self.config.enabled,
            "check_interval": self.config.check_interval,
            "success_elements": self.config.success_elements,
            "status_element": self.config.status_element,
            "status_actions_count": len(self.config.status_actions),
            "last_check": self._last_check_time.isoformat() if self._last_check_time else None,
            "pending_action": self._pending_action,
        }
