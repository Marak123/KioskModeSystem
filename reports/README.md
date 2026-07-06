# Reports

This folder holds the HTML pages the kiosk displays. Everything here is a plain,
self-contained web page &mdash; there is no special templating engine or backend.

## Bundled example pages

| File                     | Report name        | Description                          |
|--------------------------|--------------------|--------------------------------------|
| `example_dashboard.html` | `ExampleDashboard` | Sample KPI dashboard (demo data)     |
| `sample_report.html`     | `SampleReport`     | Sample list/status report (demo data)|
| `clock.html`             | `Clock`            | Fullscreen clock and date            |
| `not_found.html`         | `NotFound`         | Fallback shown when a report is missing |

The example pages are styled by `css/report.css`. They contain **only fake demo
data** and are safe to delete once you have added your own.

## Two ways to show something

1. **`report_name`** &mdash; reference a page registered in
   [`src/config/software/reports.py`](../src/config/software/reports.py). The
   system builds a `file:///` URL to the matching HTML file and can validate that
   it loaded correctly.
2. **`report_url`** &mdash; point a monitor straight at any URL (a Grafana board,
   a Power BI report, an internal web app, anything). No file in this folder is
   needed.

Example monitor entries:

```json
{ "monitor_index": 0, "app_type": "Firefox", "report_name": "ExampleDashboard" }
{ "monitor_index": 1, "app_type": "Edge",    "report_url": "https://example.com/dashboard" }
```

## Adding your own dashboard page

1. Drop an HTML file into this folder (it can contain anything).
2. Register it in `src/config/software/reports.py`:

   ```python
   "MyDashboard": {
       "html_file": "my_dashboard.html",
       "description": "My custom dashboard",
       "default_refresh_interval": 15,
   },
   ```
3. Reference it from a monitor with `"report_name": "MyDashboard"`.

### Validation markers (optional)

The health checker and report validator can confirm a page loaded by looking for
CSS selectors. The bundled pages expose these conventions &mdash; reuse them so the
default validation works, or configure your own selectors per report:

| Marker                 | Purpose                                             |
|------------------------|-----------------------------------------------------|
| `data-report-ready`    | Set on `<body>` once the page has rendered          |
| `.report-content`      | The main content container                          |
| `.report-status`       | Holds a status word the validator can read          |
| `[data-last-update]`   | An ISO timestamp used for the data-freshness check  |
| `.no-data`             | Shown when there is nothing to display              |

See [`example_dashboard.html`](example_dashboard.html) for a working reference.
