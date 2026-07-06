"""Tests for the reports registry."""

from src.config.software.reports import SupportedReports


def test_bundled_reports_are_registered():
    for name in ("ExampleDashboard", "SampleReport", "Clock", "NotFound"):
        assert name in SupportedReports.ALL_REPORTS


def test_get_report_html_file():
    assert SupportedReports.get_report_html_file("ExampleDashboard") == "example_dashboard.html"
    assert SupportedReports.get_report_html_file("NotFound") == "not_found.html"


def test_unknown_report_has_no_html_file():
    assert SupportedReports.get_report_html_file("DoesNotExist") == ""


def test_default_validation_for_dashboard():
    validation = SupportedReports.get_report_validation("ExampleDashboard")
    assert validation.get("enabled") is True
    assert isinstance(validation.get("success_elements"), list)


def test_not_found_validation_is_disabled():
    validation = SupportedReports.get_report_validation("NotFound")
    assert validation.get("enabled") is False


def test_unknown_report_validation_is_empty():
    assert SupportedReports.get_report_validation("DoesNotExist") == {}


def test_refresh_interval_default():
    assert SupportedReports.get_default_refresh_interval("ExampleDashboard") == 15
    # Unknown report falls back to the generic default of 15
    assert SupportedReports.get_default_refresh_interval("DoesNotExist") == 15
