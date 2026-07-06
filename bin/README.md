# bin/

This folder holds browser WebDrivers, an optional portable Chrome build, and an
optional native camera viewer. Its contents are **not** committed to the
repository (they are large, platform-specific binaries) - only this README is.

The system creates and fills this folder automatically where it can.

## WebDrivers (auto-managed)

On startup the app checks the installed browser versions and downloads matching
drivers here automatically (internet required):

| File                | Browser  | Source                                             |
|---------------------|----------|----------------------------------------------------|
| `chromedriver.exe`  | Chrome   | Chrome for Testing                                 |
| `msedgedriver.exe`  | Edge     | Microsoft Edge WebDriver                           |
| `geckodriver.exe`   | Firefox  | https://github.com/mozilla/geckodriver/releases    |

You normally do not need to place these manually.

## Portable Chrome (optional)

If you want a self-contained Chrome that does not depend on a system install,
drop a portable build here as:

```
bin/chrome-win/chrome.exe
```

When present, the app uses it automatically. Otherwise it falls back to a
system-installed Chrome. You can get a portable build from
[Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/).

## Camera viewer (optional)

The `HikViewer` app type launches an external native viewer, expected at:

```
bin/HikvisionViewer.exe
```

That viewer is a separate project:
https://github.com/Marak123/HikVision-KioskMode-Viewer
