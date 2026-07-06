# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-07-06

First public release.

### Features
- Kiosk mode for Windows: kills `explorer.exe`, blocks system keys
  (Alt+Tab, Win, Ctrl+Esc, Alt+F4) and requires a password to exit.
- Multi-monitor support: display a different application on each monitor.
- Browser display via Selenium WebDriver (Firefox, Chrome, Edge) with automatic
  driver download/update.
- Portable-or-system runtime detection for Python and Chrome (uses a bundled
  copy if present, otherwise the system install).
- Configurable HTML dashboards/reports, plus direct URL display (`report_url`).
- Bundled self-contained example dashboards (KPI dashboard, sample report,
  fullscreen clock, and a "not found" fallback page).
- Optional native camera viewer integration (`HikViewer` / `iVMS-4200`).
- Per-host JSON configuration with deep-merge over shared defaults.
- Report validation: detects load failures and auto-refreshes or restarts the
  browser.
- Scheduled daily restart with on-screen warning and countdown.
- Network monitoring with optional WiFi fallback.
- SQLite logging and system-resource monitoring.
- FastAPI monitoring server with a live SSE dashboard.
- GUI helper tools: config editor, log viewer, monitoring dashboard, status viewer.
- Hotkeys: exit kiosk, restart apps, restart PC, switch applications.
