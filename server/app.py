"""
KioskMode Status Server - FastAPI

Central server for monitoring KioskMode hosts.
An SPA dashboard with tabs, SSE live updates, and automatic refresh.

Endpoints:
    POST /api/status       - Receive a host status (JSON)
    POST /api/error        - Receive an error report
    GET  /api/hosts        - List of hosts + statuses
    GET  /api/host/{name}  - Host details
    GET  /api/errors       - Recent errors
    GET  /api/metrics/{name} - Host metric history
    GET  /api/stats        - Overall statistics
    GET  /api/stream       - SSE stream, real-time updates
    GET  /                 - Dashboard HTML (SPA)
"""

import os
import json
import sqlite3
import asyncio
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(title="KioskMode Status Server", version="1.0.0")

# Paths
BASE_DIR = Path(__file__).parent
DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "data" / "status.db")))
TEMPLATES_DIR = BASE_DIR / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Static files
STATIC_DIR = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def no_cache_middleware(request: Request, call_next):
    """Force no-cache for JS/CSS/HTML (prevents serving stale code from cache)."""
    response = await call_next(request)
    path = request.url.path

    # Static JS/CSS - always no-cache
    is_static = path.startswith("/static/") and (path.endswith(".js") or path.endswith(".css"))
    # HTML pages (not API) - also no-cache
    is_page = not path.startswith("/api/") and not path.startswith("/static/")

    if is_static or is_page:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

# SQLite lock
db_lock = threading.Lock()

# SSE subscribers - asyncio.Queue for non-blocking async support
_sse_subscribers: list = []

# Archival: data older than 120 days (4 months) is deleted
DATA_RETENTION_DAYS = 120

# Host online threshold: a host is considered offline after 120s (2 min) without a status
ONLINE_THRESHOLD_SECONDS = 120


# ============================================================================
# Database
# ============================================================================

def init_db():
    """Initialize the SQLite database + migrate old schemas."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS host_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hostname TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status_json TEXT NOT NULL,
                system_state TEXT DEFAULT 'unknown',
                app_count INTEGER DEFAULT 0,
                uptime_seconds INTEGER DEFAULT 0,
                cpu_percent REAL DEFAULT 0,
                memory_percent REAL DEFAULT 0,
                disk_percent REAL DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS host_errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hostname TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                source TEXT NOT NULL,
                message TEXT NOT NULL,
                severity TEXT DEFAULT 'error',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS hosts (
                hostname TEXT PRIMARY KEY,
                last_seen TEXT NOT NULL,
                last_status_json TEXT,
                system_state TEXT DEFAULT 'unknown',
                first_seen TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_status_host ON host_status(hostname)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_status_ts ON host_status(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_errors_host ON host_errors(hostname)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_errors_ts ON host_errors(timestamp)")

        # Migration: add missing columns to existing tables
        _migrate_add_columns(conn)

        conn.commit()


def _migrate_add_columns(conn):
    """Add missing columns to existing tables (migrating older databases)."""
    # Check existing columns in host_status
    existing = {row[1] for row in conn.execute("PRAGMA table_info(host_status)").fetchall()}

    migrations = {
        "disk_percent": "ALTER TABLE host_status ADD COLUMN disk_percent REAL DEFAULT 0",
        "cpu_percent": "ALTER TABLE host_status ADD COLUMN cpu_percent REAL DEFAULT 0",
        "memory_percent": "ALTER TABLE host_status ADD COLUMN memory_percent REAL DEFAULT 0",
        "uptime_seconds": "ALTER TABLE host_status ADD COLUMN uptime_seconds INTEGER DEFAULT 0",
        "app_count": "ALTER TABLE host_status ADD COLUMN app_count INTEGER DEFAULT 0",
        "system_state": "ALTER TABLE host_status ADD COLUMN system_state TEXT DEFAULT 'unknown'",
    }

    for col_name, alter_sql in migrations.items():
        if col_name not in existing:
            try:
                conn.execute(alter_sql)
            except sqlite3.OperationalError:
                pass  # Column already exists (race condition)


@contextmanager
def get_db():
    """Context manager for database connection."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _notify_sse(event_type: str, data: dict):
    """Notify all SSE subscribers (non-blocking with asyncio.Queue)."""
    message = f"event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n"
    dead = []
    for q in _sse_subscribers:
        try:
            q.put_nowait(message)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        _sse_subscribers.remove(q)


# ============================================================================
# Lifecycle
# ============================================================================

@app.on_event("startup")
async def startup():
    init_db()
    cleanup_old_data()
    # Start the periodic cleanup (every 24h)
    asyncio.create_task(_periodic_cleanup())


async def _periodic_cleanup():
    """Periodically clean up old data (every 24h)."""
    while True:
        await asyncio.sleep(86400)  # 24 hours
        try:
            cleanup_old_data()
        except Exception:
            pass


# ============================================================================
# API Endpoints
# ============================================================================

@app.post("/api/status")
async def receive_status(request: Request):
    """Receive a status from a KioskMode host."""
    data = await request.json()
    hostname = data.get("hostname", "unknown")
    client_timestamp = data.get("timestamp", datetime.now().isoformat())
    system_state = data.get("system_state", "unknown")

    # KEY POINT: last_seen = the SERVER time (not the client's!)
    # Protects against clock skew (a client 5 min ahead would look "online" forever)
    server_now = datetime.now().isoformat()

    apps = data.get("applications", [])
    app_count = len(apps)

    metrics = data.get("system_metrics", {})
    cpu = metrics.get("cpu_percent", 0)
    memory = metrics.get("memory_percent", 0)
    disk = metrics.get("disk_c_percent", 0)
    uptime = data.get("uptime_seconds", 0)

    status_json = json.dumps(data, ensure_ascii=False, default=str)

    with db_lock:
        with get_db() as conn:
            # Status history - keep the client timestamp (for history/debugging)
            conn.execute(
                """INSERT INTO host_status
                   (hostname, timestamp, status_json, system_state,
                    app_count, uptime_seconds, cpu_percent, memory_percent, disk_percent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (hostname, client_timestamp, status_json, system_state,
                 app_count, uptime, cpu, memory, disk)
            )

            # hosts table - last_seen = SERVER time (guarantees a correct age_seconds)
            conn.execute(
                """INSERT INTO hosts (hostname, last_seen, last_status_json, system_state, first_seen)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(hostname) DO UPDATE SET
                       last_seen = excluded.last_seen,
                       last_status_json = excluded.last_status_json,
                       system_state = excluded.system_state""",
                (hostname, server_now, status_json, system_state, server_now)
            )
            conn.commit()

    _notify_sse("status_update", {
        "hostname": hostname,
        "system_state": system_state,
        "cpu": cpu,
        "memory": memory,
        "disk": disk,
        "uptime": uptime,
        "app_count": app_count,
        "timestamp": server_now,
        "full_status": data,
    })

    return {"status": "ok", "hostname": hostname}


@app.post("/api/error")
async def receive_error(request: Request):
    """Receive an error report from a host."""
    data = await request.json()
    hostname = data.get("hostname", "unknown")
    source = data.get("source", "unknown")
    message = data.get("message", "")
    severity = data.get("severity", "error")
    timestamp = data.get("timestamp", datetime.now().isoformat())

    with db_lock:
        with get_db() as conn:
            conn.execute(
                """INSERT INTO host_errors
                   (hostname, timestamp, source, message, severity)
                   VALUES (?, ?, ?, ?, ?)""",
                (hostname, timestamp, source, message, severity)
            )
            conn.commit()

    _notify_sse("new_error", {
        "hostname": hostname,
        "source": source,
        "message": message,
        "severity": severity,
        "timestamp": timestamp,
    })

    return {"status": "ok", "hostname": hostname}


@app.get("/api/hosts")
async def list_hosts():
    """List of all hosts with their latest status."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM hosts ORDER BY last_seen DESC"
        ).fetchall()

    now = datetime.now()
    hosts = []
    for row in rows:
        try:
            last_seen = datetime.fromisoformat(row["last_seen"])
            age_seconds = (now - last_seen).total_seconds()
        except (ValueError, TypeError):
            age_seconds = 99999  # Invalid timestamp = treat as offline

        # Safety: a negative age means the client clock is ahead; treat as 0
        # (should not happen now that last_seen = server time)
        if age_seconds < 0:
            age_seconds = 0

        is_online = (
            age_seconds < ONLINE_THRESHOLD_SECONDS
            and row["system_state"] != "shutting_down"
        )

        status_data = {}
        if row["last_status_json"]:
            try:
                status_data = json.loads(row["last_status_json"])
            except json.JSONDecodeError:
                pass

        hosts.append({
            "hostname": row["hostname"],
            "last_seen": row["last_seen"],
            "system_state": row["system_state"],
            "is_online": is_online,
            "age_seconds": int(age_seconds),
            "age_human": _format_age(age_seconds),
            "first_seen": row["first_seen"],
            "full_status": status_data,
        })

    online_count = sum(1 for h in hosts if h["is_online"])
    return {
        "server_time": now.isoformat(),
        "threshold_seconds": ONLINE_THRESHOLD_SECONDS,
        "total": len(hosts),
        "online": online_count,
        "offline": len(hosts) - online_count,
        "hosts": hosts,
    }


@app.get("/api/host/{hostname}")
async def get_host_detail(hostname: str, limit: int = 100):
    """Host details - status history and errors."""
    with get_db() as conn:
        host = conn.execute(
            "SELECT * FROM hosts WHERE hostname = ?", (hostname,)
        ).fetchone()

        statuses = conn.execute(
            """SELECT timestamp, system_state, app_count, uptime_seconds,
                      cpu_percent, memory_percent, disk_percent
               FROM host_status WHERE hostname = ?
               ORDER BY timestamp DESC LIMIT ?""",
            (hostname, limit)
        ).fetchall()

        errors = conn.execute(
            """SELECT timestamp, source, message, severity
               FROM host_errors WHERE hostname = ?
               ORDER BY timestamp DESC LIMIT 50""",
            (hostname,)
        ).fetchall()

    if not host:
        return {"error": "Host not found"}

    last_status = {}
    if host["last_status_json"]:
        try:
            last_status = json.loads(host["last_status_json"])
        except json.JSONDecodeError:
            pass

    return {
        "hostname": hostname,
        "last_seen": host["last_seen"],
        "system_state": host["system_state"],
        "first_seen": host["first_seen"],
        "last_status": last_status,
        "status_history": [dict(s) for s in statuses],
        "recent_errors": [dict(e) for e in errors],
    }


@app.get("/api/metrics/{hostname}")
async def get_host_metrics(hostname: str, hours: int = 1, limit: int = 200):
    """Host metric history (CPU, RAM, disk) for the charts."""
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()

    with get_db() as conn:
        rows = conn.execute(
            """SELECT timestamp, cpu_percent, memory_percent, disk_percent
               FROM host_status
               WHERE hostname = ? AND timestamp > ?
               ORDER BY timestamp ASC
               LIMIT ?""",
            (hostname, cutoff, limit)
        ).fetchall()

    return {
        "hostname": hostname,
        "hours": hours,
        "metrics": [dict(r) for r in rows],
    }


@app.get("/api/errors")
async def list_errors(limit: int = 200, hostname: Optional[str] = None,
                      severity: Optional[str] = None):
    """Recent errors from all hosts (with filtering)."""
    with get_db() as conn:
        query = "SELECT * FROM host_errors WHERE 1=1"
        params = []

        if hostname:
            query += " AND hostname = ?"
            params.append(hostname)

        if severity:
            query += " AND severity = ?"
            params.append(severity)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()

    return {"errors": [dict(r) for r in rows]}


@app.get("/api/stats")
async def get_stats():
    """Overall system statistics."""
    now = datetime.now()
    cutoff_online = (now - timedelta(seconds=ONLINE_THRESHOLD_SECONDS)).isoformat()
    cutoff_24h = (now - timedelta(hours=24)).isoformat()

    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM hosts").fetchone()[0]
        online = conn.execute(
            "SELECT COUNT(*) FROM hosts WHERE last_seen > ? AND system_state != 'shutting_down'",
            (cutoff_online,)
        ).fetchone()[0]
        errors_24h = conn.execute(
            "SELECT COUNT(*) FROM host_errors WHERE timestamp > ?",
            (cutoff_24h,)
        ).fetchone()[0]
        critical_24h = conn.execute(
            "SELECT COUNT(*) FROM host_errors WHERE timestamp > ? AND severity = 'critical'",
            (cutoff_24h,)
        ).fetchone()[0]

    return {
        "total_hosts": total,
        "online_hosts": online,
        "offline_hosts": total - online,
        "errors_24h": errors_24h,
        "critical_24h": critical_24h,
        "timestamp": now.isoformat(),
    }


@app.get("/api/stream")
async def sse_stream():
    """Server-Sent Events stream (non-blocking async)."""
    q = asyncio.Queue(maxsize=100)
    _sse_subscribers.append(q)

    async def event_generator():
        try:
            yield "event: ping\ndata: connected\n\n"
            while True:
                try:
                    message = await asyncio.wait_for(q.get(), timeout=30)
                    yield message
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: keepalive\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            if q in _sse_subscribers:
                _sse_subscribers.remove(q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


# ============================================================================
# Dashboard Pages (split layout)
# ============================================================================

@app.get("/", response_class=HTMLResponse)
async def page_overview(request: Request):
    """Home page - host overview."""
    return templates.TemplateResponse(request, "pages/overview.html", context={"request": request, "active": "overview"})


@app.get("/errors", response_class=HTMLResponse)
async def page_errors(request: Request):
    """Errors page - list with filters."""
    return templates.TemplateResponse(request, "pages/errors.html", context={"request": request, "active": "errors"})


@app.get("/host/{hostname}", response_class=HTMLResponse)
async def page_host_detail(request: Request, hostname: str):
    """Host details - metrics, applications, errors."""
    return templates.TemplateResponse(request, "pages/host_detail.html", context={"request": request, "active": "overview", "hostname": hostname})


@app.get("/monitoring", response_class=HTMLResponse)
async def page_monitoring(request: Request):
    """Monitoring - comparison of host resources."""
    return templates.TemplateResponse(request, "pages/monitoring.html", context={"request": request, "active": "monitoring"})


# ============================================================================
# Helpers
# ============================================================================

def cleanup_old_data():
    """Delete data older than DATA_RETENTION_DAYS (default 120 days / 4 months)."""
    cutoff = (datetime.now() - timedelta(days=DATA_RETENTION_DAYS)).isoformat()
    try:
        with db_lock:
            with get_db() as conn:
                deleted_status = conn.execute(
                    "DELETE FROM host_status WHERE timestamp < ?", (cutoff,)
                ).rowcount
                deleted_errors = conn.execute(
                    "DELETE FROM host_errors WHERE timestamp < ?", (cutoff,)
                ).rowcount
                conn.commit()
                if deleted_status or deleted_errors:
                    conn.execute("VACUUM")
    except Exception:
        pass


def _format_age(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s ago"
    elif seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    elif seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    else:
        return f"{int(seconds // 86400)}d ago"
