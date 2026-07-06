"""
SupportedReports - The dashboard/report pages the kiosk can display and how to
validate that they loaded correctly.

Each "report" is simply an HTML page in the reports/ folder that gets opened in a
browser and refreshed on a schedule. Validation is defined per-report (not
per-host) so the same page uses identical checks everywhere. A host config may
override validation via 'report_validation_override' on a monitor entry.

To add your own dashboard:
    1. Drop an HTML file into reports/ (it can contain anything - static markup,
       an <iframe> to a real dashboard, a JS app, etc.).
    2. Add an entry below with its "html_file" and (optionally) "validation".
    3. Reference it from a monitor by "report_name", or skip this file entirely
       and point a monitor straight at any URL using "report_url".
"""

from pathlib import Path
from typing import List, Dict, Any, Optional

from .global_settings import GlobalSettings
from .programs import SupportedPrograms


class SupportedReports:
    """Registry of displayable dashboard pages and their validation rules."""

    # Reports are plain HTML pages; any browser works. Firefox is the default.
    REQUIRED_BROWSER = SupportedPrograms.FIREFOX

    # Folder containing the HTML report pages
    REPORTS_HTML_DIR = GlobalSettings.REPORTS_HTML_DIR

    # ===========================================================================
    # Default validation applied to a report unless it overrides it.
    #
    # How validation works:
    #   enabled                - whether validation runs (bool)
    #   check_interval_seconds - how often to re-check the page
    #   success_elements       - list of CSS selectors; if ANY is found -> OK
    #   status_element         - CSS selector of an element holding status text
    #   status_actions         - map of status text -> action, e.g.
    #                            "No data": {"action": "wait", "recheck_seconds": 300}
    #   default_action         - action when no success element is found and no
    #                            status text matched
    #
    # Available actions: "wait", "refresh_page", "restart_browser", "do_nothing"
    #
    # The bundled example pages expose a ready marker (`[data-report-ready]`) and a
    # `.report-content` container, so the default selectors below work out of the
    # box. Point these at whatever elements your own dashboards render.
    # ===========================================================================
    DEFAULT_VALIDATION: Dict[str, Any] = {
        "enabled": True,
        "check_interval_seconds": 30,
        "success_elements": ["[data-report-ready]", ".report-content"],
        "status_element": None,
        "status_actions": {},
        "default_action": {"action": "refresh_page", "delay_seconds": 60},
    }

    # ===========================================================================
    # Report definitions (name -> configuration)
    # ===========================================================================
    REPORTS: Dict[str, Dict[str, Any]] = {

        # ===== Special: fallback page shown when a report is missing =====
        "NotFound": {
            "html_file": "not_found.html",
            "description": "Fallback page - report not found",
            "default_refresh_interval": 0,
            "validation": {
                "enabled": False,
            },
        },

        # ===== Example dashboard with sample KPI cards and a table =====
        "ExampleDashboard": {
            "html_file": "example_dashboard.html",
            "description": "Sample KPI dashboard (demo data)",
            "default_refresh_interval": 15,
            "validation": {
                "enabled": True,
                "check_interval_seconds": 30,
                "success_elements": ["[data-report-ready]", ".report-content"],
                "status_element": ".report-status",
                "status_actions": {
                    "No data": {"action": "wait", "recheck_seconds": 300},
                    "Loading": {"action": "wait", "recheck_seconds": 30},
                    "Error": {"action": "refresh_page", "delay_seconds": 30},
                },
                "default_action": {"action": "refresh_page", "delay_seconds": 60},
            },
        },

        # ===== Another example report (charts placeholder) =====
        "SampleReport": {
            "html_file": "sample_report.html",
            "description": "Sample report page (demo data)",
            "default_refresh_interval": 10,
            "validation": {
                "enabled": True,
                "check_interval_seconds": 30,
                "success_elements": ["[data-report-ready]", ".report-content"],
                "status_element": None,
                "status_actions": {},
                "default_action": {"action": "refresh_page", "delay_seconds": 60},
            },
        },

        # ===== Fullscreen clock - a simple, self-contained kiosk display =====
        "Clock": {
            "html_file": "clock.html",
            "description": "Fullscreen clock and date",
            "default_refresh_interval": 0,  # No refresh needed; updates itself
            "validation": {
                "enabled": True,
                "check_interval_seconds": 60,
                "success_elements": ["[data-report-ready]", ".report-content"],
                "status_element": None,
                "status_actions": {},
                "default_action": {"action": "refresh_page", "delay_seconds": 120},
            },
        },
    }

    # List of report names
    ALL_REPORTS: List[str] = list(REPORTS.keys())

    @classmethod
    def get_report_html_file(cls, report_name: str) -> str:
        """Return the HTML file name for a report."""
        return cls.REPORTS.get(report_name, {}).get("html_file", "")

    @classmethod
    def get_report_path(cls, report_name: str) -> Optional[Path]:
        """Return the full path to a report's HTML file."""
        html_file = cls.get_report_html_file(report_name)
        if html_file:
            return cls.REPORTS_HTML_DIR / html_file
        return None

    @classmethod
    def get_report_url(cls, report_name: str) -> str:
        """Return the file:/// URL of a report's HTML file."""
        report_path = cls.get_report_path(report_name)
        if report_path and report_path.exists():
            return f"file:///{str(report_path).replace(chr(92), '/')}"
        return ""

    @classmethod
    def get_default_refresh_interval(cls, report_name: str) -> int:
        """Return the default refresh interval for a report (minutes)."""
        return cls.REPORTS.get(report_name, {}).get("default_refresh_interval", 15)

    @classmethod
    def get_report_validation(cls, report_name: str) -> Dict[str, Any]:
        """
        Return the validation configuration for a report.

        Falls back to DEFAULT_VALIDATION when a report defines none. Returns an
        empty dict (validation disabled) for an unknown report.
        """
        report = cls.REPORTS.get(report_name)
        if not report:
            return {}

        validation = report.get("validation")
        if validation is not None:
            # Merge with defaults - a report may set only a subset of keys
            merged = dict(cls.DEFAULT_VALIDATION)
            merged.update(validation)
            return merged

        return dict(cls.DEFAULT_VALIDATION)

    @classmethod
    def get_report_config(cls, report_name: str) -> Dict[str, Any]:
        """Return the full configuration for a report (or an empty dict)."""
        return dict(cls.REPORTS.get(report_name, {}))

    @classmethod
    def get_report_auth(cls, report_name: str) -> Optional[Dict[str, str]]:
        """
        Return optional per-report credentials, if any.

        Most pages need none. If a page you add requires HTTP basic auth you can
        attach an {"username": ..., "password": ...} dict to its definition; do
        NOT hard-code real secrets here - load them from a host config or an
        environment variable instead.
        """
        return cls.REPORTS.get(report_name, {}).get("auth")
