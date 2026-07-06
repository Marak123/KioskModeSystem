# KioskMode System

Turn any Windows PC into an unattended, self-healing **information kiosk** that
displays dashboards, reports, or web pages full-screen on TVs and monitors - and
keeps them running without anyone touching the machine.

Built for warehouses, production halls, offices, and lobbies, but generic enough
for any "put a dashboard on a screen and forget about it" use case.

[![CI](https://github.com/Marak123/KioskModeSystem/actions/workflows/ci.yml/badge.svg)](https://github.com/Marak123/KioskModeSystem/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6.svg)](#)

In kiosk mode the system kills `explorer.exe`, blocks system keys (Alt+Tab, Win,
Ctrl+Alt+Del, Alt+F4), and requires a password to exit. Each PC has its own
configuration of monitors, dashboards, and optional cameras.

---

## Table of contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Portable vs. system runtime](#portable-vs-system-runtime)
- [Run modes](#run-modes)
- [Configuration](#configuration)
  - [How configuration works](#how-configuration-works)
  - [Monitors](#monitors)
  - [Application types](#application-types)
  - [report_name vs. report_url](#report_name-vs-report_url)
  - [Available reports](#available-reports)
  - [Network](#network)
  - [Scheduled restart](#scheduled-restart)
  - [Security](#security)
  - [Monitoring &amp; status](#monitoring--status)
  - [Logging](#logging)
  - [Kiosk mode](#kiosk-mode)
- [Hotkeys](#hotkeys)
- [Automatic driver download](#automatic-driver-download)
- [Camera viewer (optional)](#camera-viewer-optional)
- [Monitoring server](#monitoring-server)
- [Helper tools](#helper-tools)
- [Project structure](#project-structure)
- [Architecture](#architecture)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgments](#acknowledgments)

---

## Features

- **Kiosk lockdown** - kills the desktop shell, blocks system keys, password to exit.
- **Multi-monitor** - a different application per monitor (dashboard on one, cameras on another).
- **Browser display** via Selenium (Firefox, Chrome, Edge) with **automatic driver management**.
- **Portable or system** - uses a bundled portable Python/Chrome if present, otherwise the system install.
- **Any dashboard** - reference a bundled HTML page or point straight at any URL (Grafana, Power BI, an internal app...).
- **Self-healing** - a watchdog restarts crashed apps and refreshes/reloads pages that fail to load.
- **Scheduled restart** with an on-screen warning and countdown.
- **Network monitoring** with optional WiFi fallback.
- **Central monitoring server** (FastAPI) with a live dashboard of every host.
- **GUI tools** for editing config, viewing logs, and inspecting system metrics.
- **SQLite logging & metrics**, designed to be cloud-sync friendly.

---

## Requirements

- **Windows 10 or 11**
- **Python 3.9+** (3.11+ recommended) - either installed system-wide or bundled as a portable build in `./python`
- At least one browser: **Firefox**, **Chrome**, or **Edge**
- Browser WebDrivers - **downloaded automatically** into `bin/` on first run (internet required)

Python dependencies (installed from `requirements.txt`):

| Package             | Purpose                              |
|---------------------|--------------------------------------|
| `selenium`          | Browser automation                   |
| `psutil`            | System/resource monitoring           |
| `keyboard`          | Global hotkeys & system-key blocking |
| `pynput`            | Mouse button detection               |
| `pywin32`           | Windows API (windows, processes, focus) |
| `webdriver-manager` | Automatic WebDriver downloads        |

---

## Quick start

```bash
# 1. Clone
git clone https://github.com/Marak123/KioskModeSystem.git
cd KioskModeSystem

# 2. Install dependencies (system Python)
python -m pip install -r requirements.txt
#    ...or, if you use the bundled portable Python:
#    setup\pip-install-requirements.bat

# 3. Configure this PC (optional - sensible defaults are created automatically)
copy data\config\example_config.json data\config\%COMPUTERNAME%_config.json
notepad data\config\%COMPUTERNAME%_config.json
#    ...or use the graphical editor:
#    tools\ConfigEditor.bat

# 4. Test first (does NOT kill explorer)
python main.py --no-kiosk

# 5. Run for real (kiosk mode)
python main.py
```

> The system automatically loads `data/config/<HOSTNAME>_config.json`, where
> `<HOSTNAME>` is the result of the `hostname` command. If that file does not
> exist, it is created for you and the shared `default_config.json` is used.

> **Default exit password is `admin`.** Change it before deploying - see
> [Security](#security).

---

## Portable vs. system runtime

This project is designed to be **fully portable** - copied onto a USB stick or a
cloud-synced folder and run on many machines without installation. It also works
fine on a machine with a normal system-wide install. Detection is automatic:

| Component | If bundled in the folder...        | Otherwise...                          |
|-----------|-------------------------------------|---------------------------------------|
| Python    | `./python/python.exe` is used       | the system `python` / `py` is used    |
| Chrome    | `./bin/chrome-win/chrome.exe` is used | a system-installed Chrome is used   |

Neither the portable Python nor the portable Chrome is shipped in this
repository (they are large and platform-specific). To bundle them, drop a
[WinPython](https://winpython.github.io/) build into `./python` and a
[Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/)
build into `./bin/chrome-win`. See [`bin/README.md`](bin/README.md).

---

## Run modes

```bash
python main.py                 # Full kiosk (kills explorer, blocks keys)
python main.py --no-kiosk      # Development mode (does NOT kill explorer)
python main.py --debug         # Verbose logging
python main.py --validate      # Validate the configuration and exit (code 0/1)
```

| Flag         | Description                                             |
|--------------|---------------------------------------------------------|
| `--no-kiosk` | Do not kill `explorer.exe`, do not block system keys    |
| `--debug`    | Enable verbose (DEBUG-level) logging                    |
| `--validate` | Only validate the configuration, then exit             |

You can also launch via `run.bat` (or `run.ps1`), which activates the Python
environment and forwards any arguments.

---

## Configuration

### How configuration works

Configuration is JSON, layered per host:

1. **`data/config/default_config.json`** - shared defaults for every host.
2. **`data/config/<HOSTNAME>_config.json`** - per-PC overrides, deep-merged on top.

You only need to specify the fields you want to change; everything else falls
back to the default.

```
default = { "network": { "internet_check_enabled": true, "wifi_fallback_enabled": false } }
host    = { "network": { "wifi_fallback_enabled": true } }
result  = { "network": { "internet_check_enabled": true, "wifi_fallback_enabled": true } }
```

### Monitors

Each PC can show a different application on each monitor:

```json
{
  "monitors": [
    {
      "monitor_index": 0,
      "app_type": "Firefox",
      "report_name": "ExampleDashboard",
      "refresh_interval_minutes": 15,
      "use_selenium": true,
      "private_mode": true
    },
    {
      "monitor_index": 1,
      "app_type": "HikViewer",
      "cameras": ["NVR1:3", "NVR2:20"],
      "substream": "sub",
      "layout": "2x1"
    }
  ]
}
```

**Common fields:** `monitor_index` (0 = primary), `app_type` (see below).

**Browser fields (Firefox, Chrome, Edge):**

| Field                      | Default | Description                                  |
|----------------------------|---------|----------------------------------------------|
| `report_name`              | -       | A report registered in `reports.py`          |
| `report_url`               | -       | A direct URL (alternative to `report_name`)  |
| `refresh_interval_minutes` | 15      | Page refresh interval                        |
| `use_selenium`             | true    | Drive the browser with Selenium              |
| `private_mode`             | true    | Private/incognito mode                       |

**Camera fields (HikViewer, iVMS-4200):**

| Field       | Default | Description                                  |
|-------------|---------|----------------------------------------------|
| `cameras`   | -       | List of cameras as `"RECORDER:CHANNEL"`      |
| `substream` | "sub"   | Stream type: `"main"` or `"sub"`             |
| `layout`    | "2x2"   | Grid layout: `"1x1"`, `"2x2"`, `"3x3"`, ...  |
| `password`  | -       | Recorder password                            |

### Application types

| Type        | Description                                       | Private mode |
|-------------|---------------------------------------------------|:------------:|
| `Firefox`   | Default browser for local HTML dashboards         | On           |
| `Chrome`    | Portable or system Chrome                         | On           |
| `Edge`      | Good for SSO dashboards (e.g. Power BI)            | **Off** (SSO needs cookies) |
| `HikViewer` | External native camera viewer (see [below](#camera-viewer-optional)) | - |
| `iVMS-4200` | Hikvision iVMS-4200 desktop client                | - |

### report_name vs. report_url

A browser monitor can display a page in two ways:

- **`report_name`** - a page registered in `src/config/software/reports.py`. The
  system builds a `file:///` URL to the matching HTML file in `reports/` and can
  validate that it loaded correctly.
- **`report_url`** - any URL, opened directly (a Power BI dashboard, Grafana, an
  internal web app, anything). If both are set, `report_url` wins.

```json
{
  "monitors": [
    { "monitor_index": 0, "app_type": "Edge", "report_url": "https://app.example.com/dashboard" },
    { "monitor_index": 1, "app_type": "Firefox", "report_name": "ExampleDashboard" }
  ]
}
```

### Available reports

Bundled example pages (in `reports/`, registered in `reports.py`):

| Report name        | File                     | Description                     |
|--------------------|--------------------------|---------------------------------|
| `ExampleDashboard` | `example_dashboard.html` | Sample KPI dashboard (demo data)|
| `SampleReport`     | `sample_report.html`     | Sample list/status report       |
| `Clock`            | `clock.html`             | Fullscreen clock and date       |
| `NotFound`         | `not_found.html`         | Fallback when a report is missing |

These contain only fake demo data - replace them with your own. See
[`reports/README.md`](reports/README.md) for how to add a dashboard page and how
the validation markers work.

### Network

```json
{
  "network": {
    "internet_check_enabled": true,
    "internet_check_interval_seconds": 30,
    "server_check_enabled": true,
    "wifi_fallback_enabled": true,
    "wifi_ssid": "YourWiFiNetwork",
    "server_checks": [
      { "host": "192.168.1.50", "port": 8080, "name": "Monitoring Server" }
    ]
  }
}
```

| Field                    | Description                                            |
|--------------------------|--------------------------------------------------------|
| `internet_check_enabled` | Periodically check connectivity (ping)                 |
| `wifi_fallback_enabled`  | Switch to WiFi automatically when Ethernet is down     |
| `wifi_ssid`              | WiFi network to connect to for the fallback            |
| `server_checks`          | Servers to monitor (host + port + name)                |

### Scheduled restart

```json
{
  "schedule": {
    "restart_enabled": true,
    "restart_hour": 2,
    "restart_minute": 0,
    "restart_days": null,
    "restart_warning_seconds": 300,
    "restart_countdown_seconds": 60
  }
}
```

`restart_days`: `null` = every day, or a list like `[0, 2, 4]` (Mon/Wed/Fri).

### Security

```json
{
  "security": {
    "admin_password_hash": "",
    "max_login_attempts": 3,
    "lockout_time_seconds": 300
  }
}
```

The admin password protects exiting the kiosk and restarting the PC. It is
stored as a salted SHA-256 hash - never in plain text.

- **Default password:** `admin` (used while `admin_password_hash` is empty).
  **Change it before deploying.**
- Set a new password with the [ConfigEditor](#helper-tools) (Security tab), or
  generate a hash manually:

  ```bash
  python -c "from src.config.software.security import SecuritySettings; print(SecuritySettings.hash_password('your-password'))"
  ```

  then put the result into `admin_password_hash`.

> Also change `PASSWORD_SALT` in `src/config/software/security.py` (and the
> matching copy in `tools/src/ConfigEditor.py`) for a real deployment.

### Monitoring &amp; status

```json
{
  "status": {
    "status_dir": null,
    "server_url": "http://192.168.1.50:8080",
    "report_interval_seconds": 60
  },
  "monitoring": {
    "enable_resource_monitoring": true,
    "enable_process_monitoring": true,
    "enable_screenshot_on_error": false,
    "enable_health_check": true
  }
}
```

| Field         | Description                                                  |
|---------------|--------------------------------------------------------------|
| `status_dir`  | Shared/synced folder to write a JSON status file (optional)  |
| `server_url`  | URL of the [monitoring server](#monitoring-server) (optional)|
| `report_interval_seconds` | How often to report status                       |

Resource metrics are stored in SQLite at `data/monitoring/<HOSTNAME>_monit.db`.

### Logging

```json
{
  "logging": {
    "log_level": "INFO",
    "enable_file_logging": true,
    "enable_console_logging": true
  }
}
```

Logs are written to SQLite at `data/logs/<HOSTNAME>.db` and can be browsed with
the [LogViewer](#helper-tools) tool. Levels: `DEBUG`, `INFO`, `WARNING`,
`ERROR`, `CRITICAL`.

### Kiosk mode

```json
{
  "kiosk": {
    "kill_explorer": true,
    "block_system_keys": true,
    "mouse_hold_duration_seconds": 3
  }
}
```

---

## Hotkeys

| Shortcut                      | Action                              | Password |
|-------------------------------|-------------------------------------|:--------:|
| `Ctrl+Alt+H`                  | Exit kiosk mode (shut down)         | Yes      |
| `Ctrl+Alt+R`                  | Restart all applications            | No       |
| `Ctrl+Alt+P`                  | Restart the computer                | Yes      |
| `Ctrl+Alt+O`                  | Switch between applications         | No       |
| Right mouse button (hold 3s)  | Switch between applications         | No       |

In kiosk mode all other system keys are blocked; the shortcuts above are the
only ones that work.

---

## Automatic driver download

On every startup the system compares the installed browser versions with the
WebDrivers in `bin/` and downloads the correct version automatically if they do
not match - so a browser auto-update never breaks the kiosk.

| Browser | Driver source                                              |
|---------|------------------------------------------------------------|
| Chrome  | Chrome for Testing API (`googlechromelabs.github.io`)      |
| Edge    | Microsoft Edge WebDriver                                   |
| Firefox | GitHub Releases (`mozilla/geckodriver`)                    |

---

## Camera viewer (optional)

The `HikViewer` application type launches an **external** native camera viewer.
That viewer is a separate project - it is not bundled here:

**https://github.com/Marak123/HikVision-KioskMode-Viewer**

Build it, place `HikvisionViewer.exe` in `bin/` (or point `executable_path` at
it in your monitor config), and configure cameras as shown in
[Monitors](#monitors). The `iVMS-4200` type launches Hikvision's own desktop
client if you have it installed.

---

## Monitoring server

A central FastAPI server for monitoring every KioskMode host, with a live
dashboard (Server-Sent Events).

**With Docker (recommended):**

```bash
cd server
docker-compose up -d
```

**Without Docker:**

```bash
cd server
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8080
```

The dashboard is then at `http://<server-ip>:8080`. Point each kiosk at it by
setting `status.server_url` in its configuration.

| Endpoint             | Method | Description                          |
|----------------------|--------|--------------------------------------|
| `/api/status`        | POST   | Receive a host status                |
| `/api/error`         | POST   | Receive an error report              |
| `/api/hosts`         | GET    | All hosts + statuses                 |
| `/api/host/{name}`   | GET    | One host's details                   |
| `/api/errors`        | GET    | Recent errors (filterable)           |
| `/api/metrics/{name}`| GET    | Host metric history                  |
| `/api/stats`         | GET    | Overall statistics                   |
| `/api/stream`        | GET    | SSE live updates                     |

A host is shown offline after 120 seconds without a status.

---

## Helper tools

Standalone GUI tools in `tools/`:

| Tool                          | Description                                        |
|-------------------------------|----------------------------------------------------|
| `ConfigEditor.bat`            | Graphical editor for per-host configuration        |
| `LogViewer.bat`               | Browse/filter/export the SQLite logs               |
| `MonitoringDashboard.bat`     | Interactive charts of CPU/RAM/disk/network/processes |
| `StatusViewer.bat`            | View JSON status files from a shared folder        |

---

## Project structure

```
KioskModeSystem/
  main.py                     # Entry point
  SoftwareConfiguration.py    # Facade re-exporting the config classes
  requirements.txt            # Runtime dependencies
  requirements-dev.txt        # + test dependencies
  run.bat / run.ps1           # Launchers (activate env + run main.py)

  bin/                        # Drivers + optional portable Chrome (not committed)
  data/
    config/                   # JSON configs (default + per-host + example)
    logs/ monitoring/ status/ # Generated at runtime

  reports/                    # HTML dashboard pages (+ example pages)

  src/
    config/                   # Config loading, validation, and definitions
    core/                     # App base classes, browsers, factory, orchestrator
    controllers/              # Selenium + window management
    handlers/                 # Keyboard, mouse, monitors, kiosk mode, security
    services/                 # Network, scheduler, status, monitoring, validation
    ui/                       # On-screen notification overlay
    utils/                    # Logger, driver manager, dialogs, connectivity

  server/                     # FastAPI monitoring server (+ Docker)
  setup/                      # Environment activation + Windows kiosk provisioning
  tools/                      # GUI helper tools
  tests/                      # Pytest test suite
```

---

## Architecture

**Application lifecycle:**

```
main.py
  -> KioskOrchestrator.run()
    -> load & validate configuration
    -> detect monitors
    -> launch applications (AppFactory -> Firefox/Chrome/Edge/HikViewer/...)
    -> enter kiosk mode (kill explorer, block keys, register hotkeys)
    -> start background services (network, scheduler, status, monitoring)
    -> watchdog loop (Tkinter event loop)
  -> graceful shutdown (Ctrl+Alt+H) -> stop services -> restore explorer.exe
```

**Watchdog** (runs on background threads):

| Check            | Interval | What it does                                   |
|------------------|:--------:|------------------------------------------------|
| Alive check      | 3s       | Is the process/window still there? (fast)      |
| Health check     | 60s      | Full Selenium check (page loaded, data fresh)  |
| Resolution check | 120s     | Reposition windows if a monitor's resolution changed |

New application types are added by subclassing `BaseApp` (or `BrowserApp` /
`NativeApp`) and registering them with `AppFactory.register(...)`.

---

## Testing

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers configuration loading/validation, password hashing, camera
identifier parsing, the reports registry, and the application factory. Tests run
on Windows in CI (see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

---

## Troubleshooting

**The system won't start**
- Validate the config: `python main.py --validate`
- Check the logs: `data/logs/<HOSTNAME>.db` (open with `tools/LogViewer.bat`)
- Run in debug mode: `python main.py --no-kiosk --debug`

**A browser doesn't show the report**
- The system validates the page and auto-refreshes/restarts on failure.
- Check that the report's HTML file exists in `reports/`.
- For `report_url`, confirm the URL is reachable from the kiosk PC.

**Driver incompatible with the browser**
- Drivers are downloaded automatically; a failure usually means no internet.
- Manual download: [Chrome](https://googlechromelabs.github.io/chrome-for-testing/),
  [Edge](https://developer.microsoft.com/microsoft-edge/tools/webdriver/),
  [Firefox](https://github.com/mozilla/geckodriver/releases) - place the `.exe` in `bin/`.

**`explorer.exe` didn't come back after a crash**
- The system restores it on exit. If not, press `Ctrl+Shift+Esc` (Task Manager)
  > File > Run new task > `explorer.exe`.

---

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md).

---

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Marak123.

---

## Acknowledgments

Created by **Marak123**. Built with the assistance of ChatGPT.
