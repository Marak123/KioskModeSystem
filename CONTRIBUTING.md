# Contributing

Thanks for your interest in improving KioskMode System! Contributions of all
kinds are welcome - bug reports, fixes, features, and documentation.

## Getting started

1. Fork the repository and clone your fork.
2. Create a branch for your change:
   ```bash
   git checkout -b my-change
   ```
3. Install the development dependencies:
   ```bash
   pip install -r requirements-dev.txt
   ```
4. Make your change and add tests where it makes sense.
5. Run the test suite:
   ```bash
   pytest
   ```
6. Commit, push, and open a pull request.

## Guidelines

- **Language:** all code, comments, and documentation are in English.
- **Style:** follow the conventions already used in the surrounding code (PEP 8
  for Python). Keep comment density and naming consistent with the file you edit.
- **Scope:** keep pull requests focused. Small, self-contained changes are easier
  to review and merge.
- **No secrets:** never commit passwords, private hostnames, internal IP
  addresses, or any environment-specific data. Use the example/placeholder values
  as a guide.
- **Windows:** the project targets Windows 10/11. Tests run on Windows in CI.

## Reporting bugs

Open an issue and include:
- what you expected to happen and what actually happened,
- steps to reproduce,
- your Windows and Python versions,
- relevant log output (`data/logs/<HOSTNAME>.db`, viewable with the LogViewer tool).

## Adding a dashboard or application type

- New dashboards: drop an HTML file in `reports/` and register it in
  `src/config/software/reports.py`. See [`reports/README.md`](reports/README.md).
- New application types: subclass `BaseApp` (or `BrowserApp` / `NativeApp`) and
  register it with `AppFactory.register(...)`. See `src/core/AppFactory.py`.
