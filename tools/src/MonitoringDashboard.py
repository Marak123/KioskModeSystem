"""
KioskReportSystem - Monitoring Dashboard
Comprehensive tkinter dashboard with interactive charts, process viewer,
disk I/O, network traffic, keyboard inputs, and zoomable time axis.
Reads from data/monitoring/<hostname>_monit.db SQLite databases.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
import csv
import json
import math
import threading
import os


# =============================================================================
# Theme
# =============================================================================

class Theme:
    BG = "#1a1b2e"
    BG_SECONDARY = "#22243a"
    BG_CARD = "#2a2d45"
    BG_INPUT = "#353855"
    BORDER = "#3d4060"
    TEXT = "#e0e2f0"
    TEXT_DIM = "#8888aa"
    TEXT_MUTED = "#555577"
    ACCENT = "#7c7cf0"
    ACCENT_HOVER = "#9595ff"
    GREEN = "#4ade80"
    YELLOW = "#facc15"
    ORANGE = "#fb923c"
    RED = "#f87171"
    BLUE = "#60a5fa"
    CYAN = "#22d3ee"
    PINK = "#f472b6"
    PURPLE = "#a78bfa"
    TEAL = "#2dd4bf"
    CHART_BG = "#1e2035"
    CHART_GRID = "#2a2d48"


# =============================================================================
# Database
# =============================================================================

class MonitoringDB:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _connect(self):
        """Copy the DB to a temp file first so the original (e.g. on OneDrive) is never locked."""
        import shutil, tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        shutil.copy2(self.db_path, tmp.name)
        # Also copy WAL/SHM side-files if present (needed for live databases)
        for ext in ("-wal", "-shm"):
            src = self.db_path + ext
            if os.path.exists(src):
                shutil.copy2(src, tmp.name + ext)
        conn = sqlite3.connect(tmp.name)
        conn.row_factory = sqlite3.Row
        # Delete temp file once SQLite has it open (works on Windows too via this trick)
        try:
            os.unlink(tmp.name)
        except OSError:
            pass  # Windows: file stays until connection closes — that's fine
        return conn

    def _table_exists(self, conn, name: str) -> bool:
        return conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None

    def _safe_query(self, query, params=(), fallback=None):
        try:
            with self._connect() as conn:
                rows = conn.execute(query, params).fetchall()
                return [dict(r) for r in rows]
        except Exception:
            return fallback if fallback is not None else []

    # --- system_metrics ---
    def get_latest_metrics(self) -> Optional[Dict]:
        rows = self._safe_query(
            "SELECT * FROM system_metrics ORDER BY timestamp DESC LIMIT 1")
        return rows[0] if rows else None

    def get_metrics_history(self, hours: int = 0) -> List[Dict]:
        if hours > 0:
            cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
            return self._safe_query(
                """SELECT timestamp, cpu_percent, memory_percent, gpu_percent,
                          gpu_memory_percent, memory_used_mb, memory_total_mb,
                          network_sent_bytes, network_recv_bytes,
                          disk_read_bytes, disk_write_bytes
                   FROM system_metrics WHERE timestamp > ? ORDER BY timestamp""", (cutoff,))
        return self._safe_query(
            """SELECT timestamp, cpu_percent, memory_percent, gpu_percent,
                      gpu_memory_percent, memory_used_mb, memory_total_mb,
                      network_sent_bytes, network_recv_bytes,
                      disk_read_bytes, disk_write_bytes
               FROM system_metrics ORDER BY timestamp""")

    def get_metrics_time_range(self) -> Tuple[Optional[str], Optional[str]]:
        rows = self._safe_query(
            "SELECT MIN(timestamp) as mn, MAX(timestamp) as mx FROM system_metrics")
        if rows and rows[0].get("mn"):
            return rows[0]["mn"], rows[0]["mx"]
        return None, None

    # --- disk_usage ---
    def get_disk_usage(self) -> List[Dict]:
        return self._safe_query(
            """SELECT drive_letter, total_gb, used_gb, free_gb, percent
               FROM disk_usage WHERE timestamp=(SELECT MAX(timestamp) FROM disk_usage)""")

    def get_disk_history(self, hours: int = 0) -> List[Dict]:
        if hours > 0:
            cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
            return self._safe_query(
                """SELECT timestamp, drive_letter, used_gb, total_gb, percent
                   FROM disk_usage WHERE timestamp > ? ORDER BY timestamp""", (cutoff,))
        return self._safe_query(
            "SELECT timestamp, drive_letter, used_gb, total_gb, percent FROM disk_usage ORDER BY timestamp")

    # --- processes ---
    def get_process_count(self) -> int:
        rows = self._safe_query(
            "SELECT process_count FROM process_snapshots ORDER BY timestamp DESC LIMIT 1")
        return rows[0]["process_count"] if rows else 0

    def get_top_processes(self, hours: int = 0, limit: int = 25) -> List[Dict]:
        if hours > 0:
            cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
            return self._safe_query(
                """SELECT name,
                          COUNT(DISTINCT pid) as instances,
                          AVG(cpu_percent) as avg_cpu, MAX(cpu_percent) as max_cpu,
                          AVG(memory_mb) as avg_mem, MAX(memory_mb) as max_mem,
                          SUM(disk_read_bytes) as total_read, SUM(disk_write_bytes) as total_write,
                          AVG(network_connections) as avg_conns,
                          COUNT(*) as samples
                   FROM processes WHERE timestamp > ? AND name != ''
                   GROUP BY name ORDER BY avg_cpu DESC LIMIT ?""", (cutoff, limit))
        return self._safe_query(
            """SELECT name,
                      COUNT(DISTINCT pid) as instances,
                      AVG(cpu_percent) as avg_cpu, MAX(cpu_percent) as max_cpu,
                      AVG(memory_mb) as avg_mem, MAX(memory_mb) as max_mem,
                      SUM(disk_read_bytes) as total_read, SUM(disk_write_bytes) as total_write,
                      AVG(network_connections) as avg_conns,
                      COUNT(*) as samples
               FROM processes WHERE name != ''
               GROUP BY name ORDER BY avg_cpu DESC LIMIT ?""", (limit,))

    def get_process_history(self, process_name: str, hours: int = 0) -> List[Dict]:
        if hours > 0:
            cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
            return self._safe_query(
                """SELECT timestamp, AVG(cpu_percent) as cpu, AVG(memory_mb) as mem,
                          COUNT(*) as instances
                   FROM processes WHERE name=? AND timestamp > ?
                   GROUP BY timestamp ORDER BY timestamp""", (process_name, cutoff))
        return self._safe_query(
            """SELECT timestamp, AVG(cpu_percent) as cpu, AVG(memory_mb) as mem,
                      COUNT(*) as instances
               FROM processes WHERE name=?
               GROUP BY timestamp ORDER BY timestamp""", (process_name,))

    def get_process_snapshots(self, limit: int = 50) -> List[Dict]:
        return self._safe_query(
            """SELECT timestamp, process_count, process_list
               FROM process_snapshots ORDER BY timestamp DESC LIMIT ?""", (limit,))

    def get_process_latest_details(self) -> List[Dict]:
        return self._safe_query(
            """SELECT pid, name, cpu_percent, memory_mb, memory_percent,
                      disk_read_bytes, disk_write_bytes, network_connections, status
               FROM processes WHERE timestamp=(SELECT MAX(timestamp) FROM processes)
               ORDER BY cpu_percent DESC""")

    # --- keyboard_inputs ---
    def get_keyboard_stats(self, hours: int = 24) -> Dict:
        cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
        rows = self._safe_query(
            """SELECT input_type, COUNT(*) as cnt, AVG(duration_ms) as avg_dur,
                      MIN(duration_ms) as min_dur, MAX(duration_ms) as max_dur
               FROM keyboard_inputs WHERE timestamp > ?
               GROUP BY input_type""", (cutoff,))
        return {r["input_type"]: r for r in rows if r.get("input_type")}

    def get_keyboard_recent(self, limit: int = 100) -> List[Dict]:
        return self._safe_query(
            """SELECT timestamp, input_text, duration_ms, input_type
               FROM keyboard_inputs ORDER BY timestamp DESC LIMIT ?""", (limit,))

    def get_keyboard_timeline(self, hours: int = 24) -> List[Dict]:
        cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
        return self._safe_query(
            """SELECT strftime('%Y-%m-%d %H:00', timestamp) as hour_bucket,
                      input_type, COUNT(*) as cnt
               FROM keyboard_inputs WHERE timestamp > ?
               GROUP BY hour_bucket, input_type ORDER BY hour_bucket""", (cutoff,))

    # --- network/disk I/O deltas ---
    def get_network_speed(self, hours: int = 0) -> List[Dict]:
        history = self.get_metrics_history(hours)
        return self._calc_deltas(history, "network_sent_bytes", "network_recv_bytes",
                                 "sent_kbps", "recv_kbps", 1024)

    def get_disk_io_speed(self, hours: int = 0) -> List[Dict]:
        history = self.get_metrics_history(hours)
        return self._calc_deltas(history, "disk_read_bytes", "disk_write_bytes",
                                 "read_kbps", "write_kbps", 1024)

    def _calc_deltas(self, history, field_a, field_b, out_a, out_b, divisor) -> List[Dict]:
        results = []
        for i in range(1, len(history)):
            prev, curr = history[i - 1], history[i]
            try:
                t1 = datetime.strptime(str(prev["timestamp"])[:19], "%Y-%m-%d %H:%M:%S")
                t2 = datetime.strptime(str(curr["timestamp"])[:19], "%Y-%m-%d %H:%M:%S")
                dt = (t2 - t1).total_seconds()
                if dt <= 0:
                    continue
                da = max(0, (curr.get(field_a) or 0) - (prev.get(field_a) or 0))
                db = max(0, (curr.get(field_b) or 0) - (prev.get(field_b) or 0))
                results.append({
                    "timestamp": curr["timestamp"],
                    out_a: (da / dt) / divisor,
                    out_b: (db / dt) / divisor,
                })
            except (ValueError, TypeError):
                continue
        return results

    # --- totals ---
    def get_total_records(self) -> Dict[str, int]:
        counts = {}
        try:
            with self._connect() as conn:
                for t in ["system_metrics", "disk_usage", "processes",
                           "keyboard_inputs", "process_snapshots"]:
                    if self._table_exists(conn, t):
                        counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except Exception:
            pass
        return counts


# =============================================================================
# Find databases
# =============================================================================

def find_monitoring_dbs() -> Dict[str, str]:
    dbs = {}
    base = Path(__file__).parent
    for sp in [base / ".." / ".." / "data" / "monitoring", base / "data" / "monitoring",
               Path("data/monitoring")]:
        if sp.exists():
            for f in sp.glob("*_monit.db"):
                dbs[f.stem.replace("_monit", "")] = str(f.resolve())
            for f in sp.glob("*_monitoring.db"):
                dbs[f.stem.replace("_monitoring", "")] = str(f.resolve())
            if dbs:
                break
    return dbs


# =============================================================================
# Interactive Chart - zoomable, with crosshair tooltip
# =============================================================================

class InteractiveChart(tk.Frame):
    """Line/area chart with zoom, pan, crosshair, and value tooltip."""

    def __init__(self, parent, width=900, height=250, title="", **kwargs):
        super().__init__(parent, bg=Theme.BG_CARD, **kwargs)
        self._title = title
        self._chart_w = width
        self._chart_h = height
        self._pad = {"left": 62, "right": 24, "top": 10, "bottom": 32}
        self._series: List[Tuple[str, List[float], str]] = []
        self._x_labels: List[str] = []
        self._y_suffix = ""
        self._filled = True
        self._zoom_start = 0
        self._zoom_end = 1.0  # fraction 0-1
        self._dragging = False
        self._drag_start_x = 0

        top_bar = tk.Frame(self, bg=Theme.BG_CARD)
        top_bar.pack(fill="x", padx=8, pady=(6, 0))

        if title:
            tk.Label(top_bar, text=title, bg=Theme.BG_CARD, fg=Theme.TEXT,
                     font=("Segoe UI", 10, "bold")).pack(side="left")

        # Zoom controls
        zf = tk.Frame(top_bar, bg=Theme.BG_CARD)
        zf.pack(side="right")
        for txt, cmd in [("Reset", self._zoom_reset), ("+", self._zoom_in), ("-", self._zoom_out)]:
            tk.Button(zf, text=txt, bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM,
                      font=("Consolas", 8), relief="flat", padx=5, pady=0,
                      command=cmd).pack(side="left", padx=1)

        self._tooltip_var = tk.StringVar()
        self._tooltip_label = tk.Label(top_bar, textvariable=self._tooltip_var,
                                        bg=Theme.BG_CARD, fg=Theme.CYAN,
                                        font=("Consolas", 8))
        self._tooltip_label.pack(side="right", padx=12)

        self._canvas = tk.Canvas(self, width=width, height=height,
                                 bg=Theme.CHART_BG, highlightthickness=0)
        self._canvas.pack(padx=8, pady=(2, 2))
        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self._canvas.bind("<B1-Motion>", self._on_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_drag_end)
        self._canvas.bind("<MouseWheel>", self._on_scroll_zoom)

        self._legend_frame = tk.Frame(self, bg=Theme.BG_CARD)
        self._legend_frame.pack(anchor="w", padx=12, pady=(0, 4))

    def configure_chart(self, y_suffix: str = "%", filled: bool = True):
        self._y_suffix = y_suffix
        self._filled = filled

    def set_data(self, series: List[Tuple[str, List[float], str]], x_labels: List[str]):
        self._series = series
        self._x_labels = x_labels
        self._zoom_start = 0
        self._zoom_end = 1.0
        self._draw()

    def _get_visible_range(self):
        n = max((len(data) for _, data, _ in self._series), default=0)
        if n == 0:
            return 0, 0
        start_i = int(self._zoom_start * n)
        end_i = int(self._zoom_end * n)
        return max(0, start_i), min(n, max(end_i, start_i + 2))

    def _zoom_in(self):
        center = (self._zoom_start + self._zoom_end) / 2
        span = (self._zoom_end - self._zoom_start) * 0.5
        self._zoom_start = max(0, center - span / 2)
        self._zoom_end = min(1.0, center + span / 2)
        self._draw()

    def _zoom_out(self):
        center = (self._zoom_start + self._zoom_end) / 2
        span = (self._zoom_end - self._zoom_start) * 2
        self._zoom_start = max(0, center - span / 2)
        self._zoom_end = min(1.0, center + span / 2)
        self._draw()

    def _zoom_reset(self):
        self._zoom_start = 0
        self._zoom_end = 1.0
        self._draw()

    def _on_scroll_zoom(self, event):
        p = self._pad
        plot_w = self._chart_w - p["left"] - p["right"]
        if plot_w <= 0:
            return "break"
        frac = (event.x - p["left"]) / plot_w
        frac = max(0, min(1, frac))
        center = self._zoom_start + frac * (self._zoom_end - self._zoom_start)
        span = self._zoom_end - self._zoom_start
        if event.delta > 0:
            span *= 0.75
        else:
            span *= 1.33
        span = max(0.02, min(1.0, span))
        self._zoom_start = max(0, center - span * frac)
        self._zoom_end = min(1.0, self._zoom_start + span)
        if self._zoom_end > 1.0:
            self._zoom_end = 1.0
            self._zoom_start = max(0, 1.0 - span)
        self._draw()
        return "break"

    def _on_drag_start(self, event):
        self._dragging = True
        self._drag_start_x = event.x

    def _on_drag(self, event):
        if not self._dragging:
            return
        p = self._pad
        plot_w = self._chart_w - p["left"] - p["right"]
        if plot_w <= 0:
            return
        dx_frac = (self._drag_start_x - event.x) / plot_w
        span = self._zoom_end - self._zoom_start
        shift = dx_frac * span
        new_start = self._zoom_start + shift
        new_end = self._zoom_end + shift
        if new_start >= 0 and new_end <= 1.0:
            self._zoom_start = new_start
            self._zoom_end = new_end
            self._draw()
        self._drag_start_x = event.x

    def _on_drag_end(self, event):
        self._dragging = False

    def _on_motion(self, event):
        if not self._series or self._dragging:
            return
        p = self._pad
        plot_w = self._chart_w - p["left"] - p["right"]
        si, ei = self._get_visible_range()
        n_vis = ei - si
        if n_vis < 1 or plot_w <= 0:
            return
        frac = (event.x - p["left"]) / plot_w
        idx = si + int(frac * n_vis)
        idx = max(si, min(ei - 1, idx))

        parts = []
        if idx < len(self._x_labels):
            parts.append(self._x_labels[idx])
        for name, data, color in self._series:
            if idx < len(data) and data[idx] is not None:
                parts.append(f"{name}: {data[idx]:.1f}{self._y_suffix}")
        self._tooltip_var.set("  |  ".join(parts))

    def _draw(self):
        c = self._canvas
        c.delete("all")
        w, h = self._chart_w, self._chart_h
        p = self._pad
        plot_w = w - p["left"] - p["right"]
        plot_h = h - p["top"] - p["bottom"]

        if not self._series or not any(len(data) > 0 for _, data, _ in self._series):
            c.create_text(w // 2, h // 2, text="No data", fill=Theme.TEXT_DIM,
                          font=("Segoe UI", 11))
            return

        si, ei = self._get_visible_range()
        n_vis = ei - si
        if n_vis < 1:
            return

        # Y range from visible data
        all_vis = []
        for _, data, _ in self._series:
            all_vis.extend(v for v in data[si:ei] if v is not None)
        if not all_vis:
            return
        y_min = min(0, min(all_vis))
        y_max = max(all_vis) * 1.15
        if y_max <= y_min:
            y_max = y_min + 10

        # Y grid + labels
        num_grid = 5
        for i in range(num_grid + 1):
            y_val = y_min + (y_max - y_min) * i / num_grid
            y_px = p["top"] + plot_h - (plot_h * (y_val - y_min) / (y_max - y_min))
            c.create_line(p["left"], y_px, w - p["right"], y_px,
                          fill=Theme.CHART_GRID, dash=(2, 4))
            if abs(y_val) >= 1000:
                txt = f"{y_val / 1000:.0f}k{self._y_suffix}"
            elif y_val == int(y_val):
                txt = f"{int(y_val)}{self._y_suffix}"
            else:
                txt = f"{y_val:.1f}{self._y_suffix}"
            c.create_text(p["left"] - 6, y_px, text=txt, anchor="e",
                          fill=Theme.TEXT_DIM, font=("Consolas", 8))

        # X labels
        if self._x_labels:
            step = max(1, n_vis // 10)
            for i in range(0, n_vis, step):
                gi = si + i
                if gi < len(self._x_labels):
                    x_px = p["left"] + (plot_w * i / max(1, n_vis - 1))
                    c.create_text(x_px, h - p["bottom"] + 12, text=self._x_labels[gi],
                                  fill=Theme.TEXT_DIM, font=("Consolas", 7), anchor="n")

        # Draw each series
        for name, data, color in self._series:
            vis_data = data[si:ei]
            if len(vis_data) < 2:
                continue
            points = []
            for i, val in enumerate(vis_data):
                if val is None:
                    continue
                x_px = p["left"] + (plot_w * i / max(1, len(vis_data) - 1))
                y_px = p["top"] + plot_h - (plot_h * (max(y_min, val) - y_min) / (y_max - y_min))
                points.append((x_px, y_px))
            if len(points) < 2:
                continue

            # Area fill
            if self._filled:
                baseline = p["top"] + plot_h
                fp = [(points[0][0], baseline)] + list(points) + [(points[-1][0], baseline)]
                c.create_polygon([c for pt in fp for c in pt],
                                 fill=color, outline="", stipple="gray25")

            # Line
            c.create_line([c for pt in points for c in pt],
                          fill=color, width=2, smooth=True)

            # End dot
            lx, ly = points[-1]
            c.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, fill=color, outline="white")

        # Zoom indicator bar
        zbar_y = h - 4
        c.create_rectangle(p["left"], zbar_y, w - p["right"], zbar_y + 3,
                            fill=Theme.BG_INPUT, outline="")
        zx1 = p["left"] + plot_w * self._zoom_start
        zx2 = p["left"] + plot_w * self._zoom_end
        c.create_rectangle(zx1, zbar_y, zx2, zbar_y + 3, fill=Theme.ACCENT, outline="")

        # Legend
        for w2 in self._legend_frame.winfo_children():
            w2.destroy()
        for name, data, color in self._series:
            vis = data[si:ei]
            cur_val = vis[-1] if vis else 0
            avg_val = sum(v for v in vis if v is not None) / max(1, len([v for v in vis if v is not None]))
            f = tk.Frame(self._legend_frame, bg=Theme.BG_CARD)
            f.pack(side="left", padx=(0, 18))
            dot = tk.Canvas(f, width=10, height=10, bg=Theme.BG_CARD, highlightthickness=0)
            dot.pack(side="left", padx=(0, 4))
            dot.create_oval(1, 1, 9, 9, fill=color, outline="")
            tk.Label(f, text=f"{name}  cur:{cur_val:.1f}  avg:{avg_val:.1f}",
                     bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                     font=("Consolas", 8)).pack(side="left")


# =============================================================================
# Gauge Widget
# =============================================================================

class Gauge(tk.Frame):
    def __init__(self, parent, size=120, label="", **kwargs):
        super().__init__(parent, bg=Theme.BG_CARD, **kwargs)
        self._size = size
        self._canvas = tk.Canvas(self, width=size, height=size + 20,
                                 bg=Theme.BG_CARD, highlightthickness=0)
        self._canvas.pack()
        self._label = label

    def set_value(self, percent: float, subtitle: str = ""):
        c = self._canvas
        c.delete("all")
        s = self._size
        pad = 10
        percent = max(0, min(100, percent))
        c.create_arc(pad, pad, s - pad, s - pad, start=225, extent=-270,
                      style="arc", outline=Theme.BG_INPUT, width=8)
        if percent > 0:
            color = Theme.GREEN if percent < 60 else Theme.YELLOW if percent < 80 \
                else Theme.ORANGE if percent < 90 else Theme.RED
            c.create_arc(pad, pad, s - pad, s - pad, start=225,
                          extent=-270 * percent / 100, style="arc", outline=color, width=8)
        cx, cy = s // 2, s // 2
        c.create_text(cx, cy - 6, text=f"{percent:.1f}%", fill=Theme.TEXT,
                      font=("Consolas", 14, "bold"))
        c.create_text(cx, cy + 14, text=self._label, fill=Theme.TEXT_DIM,
                      font=("Segoe UI", 9))
        if subtitle:
            c.create_text(cx, s + 8, text=subtitle, fill=Theme.TEXT_MUTED,
                          font=("Segoe UI", 8))


# =============================================================================
# ProgressBar
# =============================================================================

class ProgressBar(tk.Frame):
    def __init__(self, parent, width=200, height=20, **kwargs):
        super().__init__(parent, width=width, height=height, bg=Theme.BG_CARD, **kwargs)
        self.pack_propagate(False)
        self._canvas = tk.Canvas(self, width=width, height=height,
                                 bg=Theme.BG_CARD, highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)
        self._bar_w = width
        self._bar_h = height

    def set_value(self, percent: float, label: str = ""):
        self._canvas.delete("all")
        percent = max(0, min(100, percent))
        self._canvas.create_rectangle(0, 0, self._bar_w, self._bar_h,
                                      fill=Theme.BG_INPUT, outline="")
        bw = int(self._bar_w * percent / 100)
        color = Theme.GREEN if percent < 60 else Theme.YELLOW if percent < 80 \
            else Theme.ORANGE if percent < 90 else Theme.RED
        if bw > 0:
            self._canvas.create_rectangle(0, 0, bw, self._bar_h, fill=color, outline="")
        self._canvas.create_text(self._bar_w // 2, self._bar_h // 2,
                                 text=label or f"{percent:.1f}%",
                                 fill="white", font=("Consolas", 9, "bold"))

    def bind(self, sequence=None, func=None, add=None):
        super().bind(sequence, func, add)
        self._canvas.bind(sequence, func, add)


# =============================================================================
# SparkLine
# =============================================================================

class SparkLine(tk.Frame):
    def __init__(self, parent, width=80, height=22, color=Theme.ACCENT, **kwargs):
        super().__init__(parent, bg=Theme.BG_CARD, **kwargs)
        self._canvas = tk.Canvas(self, width=width, height=height,
                                 bg=Theme.BG_CARD, highlightthickness=0)
        self._canvas.pack()
        self._spark_w = width
        self._spark_h = height
        self._color = color

    def set_data(self, values: List[float]):
        c = self._canvas
        c.delete("all")
        if len(values) < 2:
            return
        mn, mx = min(values), max(values)
        rng = mx - mn if mx > mn else 1
        w, h = self._spark_w, self._spark_h
        pad = 2
        pts = []
        for i, v in enumerate(values):
            x = pad + (w - 2 * pad) * i / (len(values) - 1)
            y = h - pad - (h - 2 * pad) * (v - mn) / rng
            pts.append((x, y))
        c.create_line([c for pt in pts for c in pt], fill=self._color, width=1, smooth=True)


# =============================================================================
# Main Application
# =============================================================================

class MonitoringDashboard:
    RANGE_OPTIONS = [("1h", 1), ("6h", 6), ("24h", 24), ("7d", 168), ("All", 0)]

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("KioskReportSystem - Monitoring Dashboard")
        self.root.geometry("1550x960")
        self.root.minsize(1100, 700)
        self.root.configure(bg=Theme.BG)

        self.databases: Dict[str, str] = {}
        self.selected_host: Optional[str] = None
        self._auto_refresh = False
        self._refresh_job = None
        self._history_hours = 0  # 0 = all
        self._current_tab = "overview"

        self._configure_styles()
        self._build_ui()
        self._bind_shortcuts()
        self._scan_databases()

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                         fieldbackground=Theme.BG_CARD, font=("Consolas", 9), rowheight=24)
        style.configure("Treeview.Heading", background=Theme.BG_SECONDARY,
                         foreground=Theme.ACCENT, font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", Theme.ACCENT)])

    def _bind_shortcuts(self):
        self.root.bind("<F5>", lambda e: self._refresh_all())
        self.root.bind("<Control-f>", lambda e: self._search_entry.focus())

    # =========================================================================
    # UI Build
    # =========================================================================

    def _build_ui(self):
        # Header bar
        header = tk.Frame(self.root, bg=Theme.BG_SECONDARY, height=48)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(header, text="\u2588\u2588 Monitoring Dashboard", bg=Theme.BG_SECONDARY,
                 fg=Theme.ACCENT, font=("Segoe UI", 14, "bold")).pack(side="left", padx=16)

        ctrl = tk.Frame(header, bg=Theme.BG_SECONDARY)
        ctrl.pack(side="right", padx=12)

        # Range buttons
        tk.Label(ctrl, text="Range:", bg=Theme.BG_SECONDARY, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self._range_buttons = {}
        for label, hours in self.RANGE_OPTIONS:
            btn = tk.Button(ctrl, text=label,
                            bg=Theme.ACCENT if hours == 0 else Theme.BG_INPUT,
                            fg=Theme.TEXT, font=("Segoe UI", 9, "bold"), relief="flat",
                            padx=6, pady=1, command=lambda h=hours: self._set_range(h))
            btn.pack(side="left", padx=1)
            self._range_buttons[hours] = btn

        tk.Frame(ctrl, bg=Theme.BORDER, width=1, height=28).pack(side="left", padx=8)

        self._refresh_btn = tk.Button(ctrl, text="\u25cb Auto", bg=Theme.BG_INPUT,
                                       fg=Theme.TEXT, font=("Segoe UI", 9), relief="flat",
                                       padx=6, pady=1, command=self._toggle_auto_refresh)
        self._refresh_btn.pack(side="left", padx=2)
        tk.Button(ctrl, text="\u21bb", bg=Theme.ACCENT, fg="white",
                  font=("Segoe UI", 10, "bold"), relief="flat", padx=8, pady=1,
                  command=self._refresh_all).pack(side="left", padx=2)

        self._search_var = tk.StringVar()
        self._search_var.trace("w", lambda *a: self._filter_hosts())
        self._search_entry = tk.Entry(ctrl, textvariable=self._search_var,
                                       bg=Theme.BG_INPUT, fg=Theme.TEXT,
                                       insertbackground=Theme.TEXT,
                                       font=("Segoe UI", 9), width=16, relief="flat")
        self._search_entry.pack(side="left", padx=(8, 0), ipady=2)

        # Main split
        paned = tk.PanedWindow(self.root, orient="horizontal", bg=Theme.BORDER,
                                sashwidth=3, sashrelief="flat")
        paned.pack(fill="both", expand=True)

        left = tk.Frame(paned, bg=Theme.BG, width=270)
        paned.add(left, minsize=220)
        self._build_host_list(left)

        right = tk.Frame(paned, bg=Theme.BG)
        paned.add(right, minsize=700)
        self._build_detail_panel(right)

        # Status bar
        self._status_var = tk.StringVar(value="Ready")
        tk.Label(self.root, textvariable=self._status_var, bg=Theme.BG_SECONDARY,
                 fg=Theme.TEXT_DIM, font=("Consolas", 9), anchor="w",
                 padx=12, pady=2).pack(fill="x", side="bottom")

    def _build_host_list(self, parent):
        tf = tk.Frame(parent, bg=Theme.BG)
        tf.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(tf, text="HOSTS", bg=Theme.BG, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        self._host_count_lbl = tk.Label(tf, text="0", bg=Theme.BG,
                                         fg=Theme.ACCENT, font=("Segoe UI", 9, "bold"))
        self._host_count_lbl.pack(side="right")

        container = tk.Frame(parent, bg=Theme.BG)
        container.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(container, orient="vertical")
        sb.pack(side="right", fill="y")
        self._host_canvas = tk.Canvas(container, bg=Theme.BG, highlightthickness=0,
                                       yscrollcommand=sb.set)
        self._host_canvas.pack(fill="both", expand=True)
        sb.configure(command=self._host_canvas.yview)
        self._host_frame = tk.Frame(self._host_canvas, bg=Theme.BG)
        self._host_canvas.create_window((0, 0), window=self._host_frame, anchor="nw")
        self._host_frame.bind("<Configure>",
                               lambda e: self._host_canvas.configure(
                                   scrollregion=self._host_canvas.bbox("all")))
        self._host_cards: Dict[str, tk.Frame] = {}

    def _build_detail_panel(self, parent):
        # Tab bar
        self._tab_bar = tk.Frame(parent, bg=Theme.BG_SECONDARY)
        self._tab_bar.pack(fill="x")

        self._tab_buttons: Dict[str, tk.Button] = {}
        tabs = [("overview", "Overview"), ("processes", "Processes"),
                ("network", "Network / Disk I/O"), ("keyboard", "Keyboard"),
                ("snapshots", "Snapshots"), ("database", "Database")]
        for tab_id, label in tabs:
            btn = tk.Button(self._tab_bar, text=label,
                            bg=Theme.ACCENT if tab_id == "overview" else Theme.BG_SECONDARY,
                            fg=Theme.TEXT, font=("Segoe UI", 9, "bold" if tab_id == "overview" else ""),
                            relief="flat", padx=12, pady=4,
                            command=lambda t=tab_id: self._switch_tab(t))
            btn.pack(side="left", padx=1)
            self._tab_buttons[tab_id] = btn

        # Export button
        tk.Button(self._tab_bar, text="\u2913 CSV", bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM,
                  font=("Segoe UI", 8), relief="flat", padx=8, pady=2,
                  command=self._export_csv).pack(side="right", padx=8)

        self._detail_frame = tk.Frame(parent, bg=Theme.BG)
        self._detail_frame.pack(fill="both", expand=True)

        self._show_placeholder()

    def _show_placeholder(self):
        for w in self._detail_frame.winfo_children():
            w.destroy()
        tk.Label(self._detail_frame,
                 text="Select a host to view monitoring data\n\nF5 = Refresh  |  Ctrl+F = Search\nScroll on charts to zoom  |  Drag to pan",
                 bg=Theme.BG, fg=Theme.TEXT_DIM, font=("Segoe UI", 13),
                 justify="center").pack(expand=True)

    # =========================================================================
    # State management
    # =========================================================================

    def _set_range(self, hours: int):
        self._history_hours = hours
        for h, btn in self._range_buttons.items():
            btn.configure(bg=Theme.ACCENT if h == hours else Theme.BG_INPUT)
        if self.selected_host:
            self._render_current_tab()

    def _switch_tab(self, tab_id: str):
        self._current_tab = tab_id
        for tid, btn in self._tab_buttons.items():
            btn.configure(bg=Theme.ACCENT if tid == tab_id else Theme.BG_SECONDARY,
                          font=("Segoe UI", 9, "bold" if tid == tab_id else ""))
        if self.selected_host:
            self._render_current_tab()

    def _scan_databases(self):
        self.databases = find_monitoring_dbs()
        self._host_count_lbl.configure(text=str(len(self.databases)))
        self._status_var.set(
            f"{len(self.databases)} host(s)  |  {datetime.now().strftime('%H:%M:%S')}")
        self._render_host_list()

    def _filter_hosts(self):
        self._render_host_list()

    def _refresh_all(self):
        self._status_var.set("Refreshing...")
        self._scan_databases()
        if self.selected_host and self.selected_host in self.databases:
            self._render_current_tab_async()

    def _toggle_auto_refresh(self):
        self._auto_refresh = not self._auto_refresh
        if self._auto_refresh:
            self._refresh_btn.configure(text="\u25cf Auto", bg=Theme.GREEN, fg="#000")
            self._do_auto_refresh()
        else:
            self._refresh_btn.configure(text="\u25cb Auto", bg=Theme.BG_INPUT, fg=Theme.TEXT)
            if self._refresh_job:
                self.root.after_cancel(self._refresh_job)

    def _do_auto_refresh(self):
        if not self._auto_refresh:
            return
        self._refresh_all()
        self._refresh_job = self.root.after(10000, self._do_auto_refresh)

    # =========================================================================
    # Host list
    # =========================================================================

    def _render_host_list(self):
        """Build host cards — skeleton first, then fill data from background thread."""
        for w in self._host_frame.winfo_children():
            w.destroy()
        self._host_cards.clear()
        search = self._search_var.get().lower()
        hosts = sorted(self.databases.keys())
        if search:
            hosts = [h for h in hosts if search in h.lower()]

        if not hosts:
            return

        # Build skeleton cards immediately so UI feels responsive
        skeleton: Dict[str, Dict] = {}
        for hostname in hosts:
            card = tk.Frame(self._host_frame, bg=Theme.BG_CARD, padx=10, pady=6,
                            highlightbackground=Theme.BORDER, highlightthickness=1)
            card.pack(fill="x", padx=4, pady=2)

            def _bind_all(widget, h=hostname):
                widget.bind("<Button-1>", lambda e, host=h: self._select_host(host))
                for child in widget.winfo_children():
                    _bind_all(child, h)

            top = tk.Frame(card, bg=Theme.BG_CARD)
            top.pack(fill="x")

            dot_lbl = tk.Label(top, text="\u25cf", bg=Theme.BG_CARD,
                               fg=Theme.TEXT_MUTED, font=("Segoe UI", 11))
            dot_lbl.pack(side="left")
            tk.Label(top, text=hostname, bg=Theme.BG_CARD, fg=Theme.TEXT,
                     font=("Segoe UI", 10, "bold")).pack(side="left", padx=(3, 0))
            age_lbl = tk.Label(top, text="...", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                               font=("Consolas", 8))
            age_lbl.pack(side="right")

            metrics_frame = tk.Frame(card, bg=Theme.BG_CARD)
            metrics_frame.pack(fill="x", pady=(3, 0))

            _bind_all(card, hostname)
            self._host_cards[hostname] = card
            skeleton[hostname] = {
                "card": card,
                "dot_lbl": dot_lbl,
                "age_lbl": age_lbl,
                "metrics_frame": metrics_frame,
                "bind_all": _bind_all,
            }

        # Load actual data in background thread
        db_snapshot = dict(self.databases)

        def _load_host_data():
            results = {}
            for hostname in hosts:
                if hostname not in db_snapshot:
                    continue
                try:
                    db = MonitoringDB(db_snapshot[hostname])
                    metrics = db.get_latest_metrics()
                    hist = db.get_metrics_history(hours=1) if metrics else []
                    results[hostname] = {"metrics": metrics, "hist": hist}
                except Exception:
                    results[hostname] = {"metrics": None, "hist": []}
            return results

        def _apply_host_data(results):
            for hostname, data in results.items():
                if hostname not in skeleton:
                    continue
                s = skeleton[hostname]
                # Guard against card being destroyed during refresh
                try:
                    s["card"].winfo_exists()
                except Exception:
                    continue

                metrics = data["metrics"]
                hist = data["hist"]

                is_online = False
                age_str = ""
                if metrics and metrics.get("timestamp"):
                    try:
                        ts = datetime.strptime(str(metrics["timestamp"])[:19], "%Y-%m-%d %H:%M:%S")
                        age = (datetime.now() - ts).total_seconds()
                        is_online = age < 300
                        age_str = (f"{int(age)}s" if age < 60
                                   else f"{int(age // 60)}m" if age < 3600
                                   else f"{int(age // 3600)}h" if age < 86400
                                   else f"{int(age // 86400)}d")
                    except (ValueError, TypeError):
                        pass

                try:
                    s["dot_lbl"].configure(fg=Theme.GREEN if is_online else Theme.RED)
                    s["age_lbl"].configure(text=age_str)

                    if metrics:
                        cpu = metrics.get("cpu_percent", 0) or 0
                        mem = metrics.get("memory_percent", 0) or 0
                        cpu_h = [h.get("cpu_percent", 0) or 0 for h in hist[-20:]]
                        if len(cpu_h) > 2:
                            spark = SparkLine(s["metrics_frame"], width=60, height=18, color=Theme.BLUE)
                            spark.pack(side="left", padx=(0, 4))
                            spark.set_data(cpu_h)
                            spark.bind("<Button-1>", lambda e, h=hostname: self._select_host(h))
                        for lbl, val, clr in [("C", cpu, Theme.BLUE), ("M", mem, Theme.GREEN)]:
                            lbl_w = tk.Label(s["metrics_frame"], text=f"{lbl}:{val:.0f}%",
                                             bg=Theme.BG_CARD, fg=clr, font=("Consolas", 8, "bold"))
                            lbl_w.pack(side="left", padx=2)
                            lbl_w.bind("<Button-1>", lambda e, h=hostname: self._select_host(h))
                except Exception:
                    pass

        def _worker():
            results = _load_host_data()
            self.root.after(0, lambda: _apply_host_data(results))

        threading.Thread(target=_worker, daemon=True).start()

    def _select_host(self, hostname: str):
        self.selected_host = hostname
        for h, card in self._host_cards.items():
            card.configure(highlightbackground=Theme.ACCENT if h == hostname else Theme.BORDER,
                           highlightthickness=2 if h == hostname else 1)
        self._render_current_tab()

    # =========================================================================
    # Tab router
    # =========================================================================

    def _render_current_tab(self):
        self._render_current_tab_async()

    def _render_current_tab_async(self):
        """Fetch all DB data in a background thread, then build UI on the main thread."""
        if not self.selected_host:
            return
        tab = self._current_tab
        db_path = self.databases.get(self.selected_host)
        if not db_path:
            return

        # Show a non-blocking loading indicator immediately
        for w in self._detail_frame.winfo_children():
            w.destroy()
        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        loading = tk.Label(self._detail_frame, text="Loading...", bg=Theme.BG,
                           fg=Theme.TEXT_DIM, font=("Segoe UI", 13))
        loading.pack(expand=True)
        self._status_var.set(f"Loading {tab}...")

        hours = self._history_hours

        def _fetch():
            try:
                db = MonitoringDB(db_path)
                if tab == "overview":
                    return {
                        "metrics": db.get_latest_metrics(),
                        "disks": db.get_disk_usage(),
                        "proc_count": db.get_process_count(),
                        "history": db.get_metrics_history(hours),
                        "time_range": db.get_metrics_time_range(),
                    }
                elif tab == "processes":
                    return {
                        "top_procs": db.get_top_processes(hours, 30),
                        "latest": db.get_process_latest_details(),
                    }
                elif tab == "network":
                    return {
                        "net_speed": db.get_network_speed(hours),
                        "disk_io": db.get_disk_io_speed(hours),
                        "disk_hist": db.get_disk_history(hours),
                    }
                elif tab == "keyboard":
                    return {
                        "kb_stats": db.get_keyboard_stats(hours if hours else 24),
                        "kb_recent": db.get_keyboard_recent(200),
                        "kb_timeline": db.get_keyboard_timeline(hours if hours else 24),
                    }
                elif tab == "snapshots":
                    return {
                        "snapshots": db.get_process_snapshots(50),
                    }
                elif tab == "database":
                    return {
                        "records": db.get_total_records(),
                        "time_range": db.get_metrics_time_range(),
                        "db_path": db_path,
                    }
            except Exception as e:
                return {"_error": str(e)}
            return {}

        def _on_done(data):
            # Check the tab hasn't changed while we were loading
            if self._current_tab != tab or self.selected_host not in self.databases:
                return
            if data.get("_error"):
                for w in self._detail_frame.winfo_children():
                    w.destroy()
                tk.Label(self._detail_frame, text=f"Error: {data['_error']}",
                         bg=Theme.BG, fg=Theme.RED, font=("Segoe UI", 11)).pack(expand=True)
                self._status_var.set("Error loading data")
                return
            # Build the UI now that data is ready
            if tab == "overview":
                self._build_overview(data)
            elif tab == "processes":
                self._build_processes(data)
            elif tab == "network":
                self._build_network(data)
            elif tab == "keyboard":
                self._build_keyboard(data)
            elif tab == "snapshots":
                self._build_snapshots(data)
            elif tab == "database":
                self._build_database(data)
            self._status_var.set(
                f"{self.selected_host}  |  {datetime.now().strftime('%H:%M:%S')}")

        def _worker():
            result = _fetch()
            self.root.after(0, lambda: _on_done(result))

        threading.Thread(target=_worker, daemon=True).start()

    def _clear_tab(self) -> tk.Frame:
        """Clear detail frame and return a plain frame (no page scroll)."""
        for w in self._detail_frame.winfo_children():
            w.destroy()
        # Unbind any leftover global mousewheel from previous scroll frames
        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        sf = tk.Frame(self._detail_frame, bg=Theme.BG)
        sf.pack(fill="both", expand=True)
        return sf

    def _section(self, parent, title: str):
        f = tk.Frame(parent, bg=Theme.BG)
        f.pack(fill="x", padx=16, pady=(8, 2))
        tk.Label(f, text=title, bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Frame(f, bg=Theme.BORDER, height=1).pack(
            side="left", fill="x", expand=True, padx=(12, 0), pady=1)

    def _card(self, parent, **kw) -> tk.Frame:
        f = tk.Frame(parent, bg=Theme.BG_CARD, padx=kw.get("padx", 14),
                     pady=kw.get("pady", 8))
        f.pack(fill="x", padx=16, pady=(0, 4))
        return f

    def _scrollable_tree(self, parent, columns, widths, data, height=None,
                         expand=False, on_select=None) -> ttk.Treeview:
        """Create a Treeview inside its own scrollbar container.
        If expand=True, the container fills remaining space."""
        container = tk.Frame(parent, bg=Theme.BG_CARD)
        if expand:
            container.pack(fill="both", expand=True, padx=16, pady=(0, 4))
        else:
            container.pack(fill="x", padx=16, pady=(0, 4))

        tree_h = height or min(20, max(5, len(data)))
        tree = ttk.Treeview(container, columns=columns, show="headings", height=tree_h)
        sb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        for col, w in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor="center" if col not in ("Name", "Process", "Input Text") else "w")

        for row in data:
            tree.insert("", "end", values=row)

        if on_select:
            tree.bind("<<TreeviewSelect>>", on_select)

        # Scroll only this tree when mouse is over it
        def _on_tree_scroll(event):
            tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
            return "break"
        tree.bind("<MouseWheel>", _on_tree_scroll)

        return tree

    @staticmethod
    def _fmt_bytes(b: float) -> str:
        if not b:
            return "0 B"
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if abs(b) < 1024:
                return f"{b:.1f} {unit}"
            b /= 1024
        return f"{b:.1f} PB"

    def _ts_label(self, ts_str: str) -> str:
        """Shorten timestamp for axis labels depending on range."""
        ts = str(ts_str)
        if self._history_hours == 0 or self._history_hours >= 168:
            return ts[5:16] if len(ts) > 16 else ts  # MM-DD HH:MM
        elif self._history_hours >= 24:
            return ts[5:16] if len(ts) > 16 else ts  # MM-DD HH:MM
        return ts[11:16] if len(ts) > 16 else ts  # HH:MM

    # =========================================================================
    # TAB: Overview
    # =========================================================================

    def _build_overview(self, data: dict):
        sf = self._clear_tab()
        metrics = data.get("metrics")
        disks = data.get("disks", [])
        proc_count = data.get("proc_count", 0)
        history = data.get("history", [])
        time_range = data.get("time_range", (None, None))

        # Header
        hdr = tk.Frame(sf, bg=Theme.BG)
        hdr.pack(fill="x", padx=16, pady=(6, 2))
        tk.Label(hdr, text=self.selected_host, bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        if time_range[0]:
            tk.Label(hdr, text=f"Data: {str(time_range[0])[:16]} \u2192 {str(time_range[1])[:16]}",
                     bg=Theme.BG, fg=Theme.TEXT_DIM, font=("Consolas", 8)).pack(side="right")

        card = self._card(sf)
        if metrics:
            cpu = metrics.get("cpu_percent", 0) or 0
            mem = metrics.get("memory_percent", 0) or 0
            gpu = metrics.get("gpu_percent", 0) or 0
            gpu_mem = metrics.get("gpu_memory_percent", 0) or 0
            mem_used = metrics.get("memory_used_mb", 0) or 0
            mem_total = metrics.get("memory_total_mb", 0) or 0

            grow = tk.Frame(card, bg=Theme.BG_CARD)
            grow.pack(fill="x")

            for lbl, val, sub in [("CPU", cpu, ""),
                                   ("Memory", mem, f"{mem_used / 1024:.1f}/{mem_total / 1024:.1f}GB" if mem_total else ""),
                                   ("GPU", gpu, f"VRAM:{gpu_mem:.0f}%" if gpu_mem else "")]:
                if lbl == "GPU" and val == 0 and not sub:
                    continue
                g = Gauge(grow, size=110, label=lbl)
                g.pack(side="left", padx=8)
                g.set_value(val, sub)

            info = tk.Frame(grow, bg=Theme.BG_CARD, padx=12)
            info.pack(side="left", fill="both", expand=True)
            pairs = [("Processes", str(proc_count)),
                     ("Last Update", str(metrics.get("timestamp", ""))[:19])]
            net_s = metrics.get("network_sent_bytes", 0) or 0
            net_r = metrics.get("network_recv_bytes", 0) or 0
            if net_s or net_r:
                pairs += [("Net \u2191", self._fmt_bytes(net_s)),
                          ("Net \u2193", self._fmt_bytes(net_r))]
            disk_r = metrics.get("disk_read_bytes", 0) or 0
            disk_w = metrics.get("disk_write_bytes", 0) or 0
            if disk_r or disk_w:
                pairs += [("Disk R", self._fmt_bytes(disk_r)),
                          ("Disk W", self._fmt_bytes(disk_w))]
            for lbl, val in pairs:
                r = tk.Frame(info, bg=Theme.BG_CARD)
                r.pack(fill="x", pady=0)
                tk.Label(r, text=f"{lbl}:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                         font=("Segoe UI", 8), width=12, anchor="w").pack(side="left")
                tk.Label(r, text=val, bg=Theme.BG_CARD, fg=Theme.TEXT,
                         font=("Consolas", 9, "bold")).pack(side="left")

            if disks:
                tk.Frame(card, bg=Theme.BORDER, height=1).pack(fill="x", pady=(4, 4))
                dr = tk.Frame(card, bg=Theme.BG_CARD)
                dr.pack(fill="x")
                for d in disks:
                    pb = ProgressBar(dr, width=180, height=16)
                    pb.pack(side="left", padx=(0, 8))
                    pct = d.get("percent", 0) or 0
                    pb.set_value(pct, f"{d.get('drive_letter', '?')} {pct:.0f}% "
                                      f"({d.get('used_gb', 0):.0f}/{d.get('total_gb', 0):.0f}GB)")
        else:
            tk.Label(card, text="No metrics data", bg=Theme.BG_CARD,
                     fg=Theme.TEXT_DIM).pack(pady=6)

        if history and len(history) > 1:
            hrs_label = f"{self._history_hours}h" if self._history_hours else "All"
            self._section(sf, f"Performance ({hrs_label}, {len(history)} pts)  "
                              f"\u2014  scroll=zoom  drag=pan")

            chart = InteractiveChart(sf, width=900, height=280, title="CPU / Memory / GPU")
            chart.pack(fill="both", expand=True, padx=16, pady=(0, 4))
            chart.configure_chart(y_suffix="%", filled=True)

            cpu_d = [h.get("cpu_percent") or 0 for h in history]
            mem_d = [h.get("memory_percent") or 0 for h in history]
            gpu_d = [h.get("gpu_percent") or 0 for h in history]
            ts_labels = [self._ts_label(h["timestamp"]) for h in history]

            series = [("CPU", cpu_d, Theme.BLUE), ("Memory", mem_d, Theme.GREEN)]
            if any(v > 0 for v in gpu_d):
                series.append(("GPU", gpu_d, Theme.PURPLE))
            chart.set_data(series, ts_labels)

    # =========================================================================
    # TAB: Processes
    # =========================================================================

    def _build_processes(self, data: dict):
        sf = self._clear_tab()
        top_procs = data.get("top_procs", [])
        latest = data.get("latest", [])

        hrs_label = f"{self._history_hours}h" if self._history_hours else "All"

        tables_pane = tk.PanedWindow(sf, orient="horizontal", bg=Theme.BORDER,
                                      sashwidth=3, sashrelief="flat")
        tables_pane.pack(fill="both", expand=True, padx=8, pady=(4, 0))

        left_frame = tk.Frame(tables_pane, bg=Theme.BG)
        tables_pane.add(left_frame, minsize=300)

        self._section(left_frame, f"Running ({len(latest)} procs, latest)")
        if latest:
            cols = ("PID", "Name", "CPU%", "Mem MB", "Status")
            widths = [55, 170, 60, 75, 65]
            rows = [(p.get("pid", ""), p.get("name", ""),
                     f"{p.get('cpu_percent', 0):.1f}", f"{p.get('memory_mb', 0):.1f}",
                     p.get("status", "")) for p in latest]
            self._scrollable_tree(left_frame, cols, widths, rows, expand=True)

        right_frame = tk.Frame(tables_pane, bg=Theme.BG)
        tables_pane.add(right_frame, minsize=400)

        self._section(right_frame, f"Top by CPU ({hrs_label})  \u2014  click row for chart")
        if top_procs:
            cols = ("Process", "Inst", "Avg CPU%", "Max CPU%", "Avg Mem MB", "Max Mem MB", "Samples")
            widths = [160, 45, 70, 70, 80, 80, 55]
            rows = [(p.get("name", ""), p.get("instances", 0),
                     f"{p.get('avg_cpu', 0):.2f}", f"{p.get('max_cpu', 0):.2f}",
                     f"{p.get('avg_mem', 0):.1f}", f"{p.get('max_mem', 0):.1f}",
                     p.get("samples", 0)) for p in top_procs]

            def on_proc_click(event, tree=None):
                if tree is None:
                    return
                item = tree.selection()
                if item:
                    name = tree.item(item[0])["values"][0]
                    self._show_process_detail(name)

            tree = self._scrollable_tree(right_frame, cols, widths, rows, expand=True)
            tree.bind("<<TreeviewSelect>>", lambda e, t=tree: on_proc_click(e, tree=t))

        self._proc_chart_frame = tk.Frame(sf, bg=Theme.BG)
        self._proc_chart_frame.pack(fill="x")

    def _show_process_detail(self, process_name: str):
        """Load process history in background then render chart."""
        for w in self._proc_chart_frame.winfo_children():
            w.destroy()
        tk.Label(self._proc_chart_frame, text=f"Loading {process_name}...",
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(padx=16, pady=8)

        db_path = self.databases.get(self.selected_host)
        hours = self._history_hours

        def _fetch():
            try:
                return MonitoringDB(db_path).get_process_history(process_name, hours)
            except Exception:
                return []

        def _render(hist):
            for w in self._proc_chart_frame.winfo_children():
                w.destroy()
            if not hist or len(hist) < 2:
                tk.Label(self._proc_chart_frame,
                         text=f"Not enough data points for {process_name}",
                         bg=Theme.BG, fg=Theme.TEXT_DIM).pack(padx=16, pady=8)
                return
            self._section(self._proc_chart_frame,
                          f"Process: {process_name} ({len(hist)} snapshots)")
            chart = InteractiveChart(self._proc_chart_frame, width=900, height=220,
                                      title=f"{process_name} - CPU & Memory over time")
            chart.pack(fill="x", padx=16, pady=(0, 6))
            chart.configure_chart(y_suffix="", filled=True)
            cpu_d = [h.get("cpu") or 0 for h in hist]
            mem_d = [h.get("mem") or 0 for h in hist]
            inst_d = [h.get("instances") or 0 for h in hist]
            ts = [self._ts_label(h["timestamp"]) for h in hist]
            chart.set_data([("CPU %", cpu_d, Theme.BLUE), ("Memory MB", mem_d, Theme.GREEN)], ts)
            if any(v > 1 for v in inst_d):
                ch2 = InteractiveChart(self._proc_chart_frame, width=900, height=120,
                                        title=f"{process_name} - Instance count")
                ch2.pack(fill="x", padx=16, pady=(0, 6))
                ch2.configure_chart(y_suffix="", filled=False)
                ch2.set_data([("Instances", inst_d, Theme.ORANGE)], ts)

        threading.Thread(target=lambda: self.root.after(0, lambda: _render(_fetch())),
                         daemon=True).start()

    # =========================================================================
    # TAB: Network / Disk I/O
    # =========================================================================

    def _build_network(self, data: dict):
        sf = self._clear_tab()
        net_speed = data.get("net_speed", [])
        disk_speed = data.get("disk_io", [])
        hrs = f"{self._history_hours}h" if self._history_hours else "All"

        if net_speed and len(net_speed) > 1:
            self._section(sf, f"Network Speed ({hrs}, {len(net_speed)} pts)  \u2014  scroll=zoom  drag=pan")
            ch = InteractiveChart(sf, width=900, height=240, title="Upload / Download")
            ch.pack(fill="both", expand=True, padx=16, pady=(0, 2))
            ch.configure_chart(y_suffix=" KB/s", filled=True)
            ch.set_data([
                ("Upload", [h["sent_kbps"] for h in net_speed], Theme.ORANGE),
                ("Download", [h["recv_kbps"] for h in net_speed], Theme.CYAN),
            ], [self._ts_label(h["timestamp"]) for h in net_speed])
        else:
            self._section(sf, "Network Speed")
            tk.Label(sf, text="Not enough data for network chart",
                     bg=Theme.BG, fg=Theme.TEXT_DIM).pack(padx=16, anchor="w")

        if disk_speed and len(disk_speed) > 1:
            self._section(sf, f"Disk I/O Speed ({hrs}, {len(disk_speed)} pts)")
            ch2 = InteractiveChart(sf, width=900, height=240, title="Read / Write")
            ch2.pack(fill="both", expand=True, padx=16, pady=(0, 4))
            ch2.configure_chart(y_suffix=" KB/s", filled=True)
            ch2.set_data([
                ("Read", [h["read_kbps"] for h in disk_speed], Theme.GREEN),
                ("Write", [h["write_kbps"] for h in disk_speed], Theme.PINK),
            ], [self._ts_label(h["timestamp"]) for h in disk_speed])
        else:
            self._section(sf, "Disk I/O Speed")
            tk.Label(sf, text="Not enough data for disk I/O chart",
                     bg=Theme.BG, fg=Theme.TEXT_DIM).pack(padx=16, anchor="w")

    # =========================================================================
    # TAB: Keyboard
    # =========================================================================

    def _build_keyboard(self, data: dict):
        sf = self._clear_tab()
        stats = data.get("kb_stats", {})
        recent = data.get("kb_recent", [])
        timeline = data.get("kb_timeline", [])

        card = self._card(sf)
        if stats:
            row = tk.Frame(card, bg=Theme.BG_CARD)
            row.pack(fill="x")
            for itype, info in stats.items():
                f = tk.Frame(row, bg=Theme.BG_INPUT, padx=16, pady=6)
                f.pack(side="left", padx=(0, 10))
                tk.Label(f, text=(itype or "unknown").upper(), bg=Theme.BG_INPUT,
                         fg=Theme.ACCENT, font=("Segoe UI", 9, "bold")).pack()
                tk.Label(f, text=str(info.get("cnt", 0)), bg=Theme.BG_INPUT,
                         fg=Theme.TEXT, font=("Consolas", 18, "bold")).pack()
                avg = info.get("avg_dur") or 0
                tk.Label(f, text=f"avg:{avg:.0f}ms", bg=Theme.BG_INPUT,
                         fg=Theme.TEXT_DIM, font=("Consolas", 8)).pack()
        else:
            tk.Label(card, text="No keyboard/scanner input data recorded",
                     bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(pady=4)

        if timeline and len(timeline) > 1:
            self._section(sf, "Activity by Hour")
            ch = InteractiveChart(sf, width=900, height=150, title="Inputs per hour")
            ch.pack(fill="x", padx=16, pady=(0, 2))
            ch.configure_chart(y_suffix="", filled=True)
            hours_data: Dict[str, int] = {}
            for row in timeline:
                h = row.get("hour_bucket", "")
                hours_data[h] = hours_data.get(h, 0) + (row.get("cnt") or 0)
            sorted_hours = sorted(hours_data.keys())
            ch.set_data([("Inputs", [hours_data[h] for h in sorted_hours], Theme.CYAN)],
                        [h[11:16] if len(h) > 16 else h for h in sorted_hours])

        if recent:
            self._section(sf, f"Recent Inputs ({len(recent)})")
            cols = ("Timestamp", "Type", "Input Text", "Duration ms")
            widths = [160, 80, 400, 90]
            rows = [(r.get("timestamp", ""), r.get("input_type", ""),
                     (r.get("input_text") or "")[:80], r.get("duration_ms", ""))
                    for r in recent]
            self._scrollable_tree(sf, cols, widths, rows, expand=True)

    # =========================================================================
    # TAB: Snapshots
    # =========================================================================

    def _build_snapshots(self, data: dict):
        sf = self._clear_tab()
        snapshots = data.get("snapshots", [])

        if not snapshots:
            self._section(sf, "Process Snapshots")
            tk.Label(sf, text="No snapshot data", bg=Theme.BG, fg=Theme.TEXT_DIM).pack(padx=16)
            return

        ordered = list(reversed(snapshots))
        if len(ordered) > 1:
            self._section(sf, f"Process Count ({len(ordered)} snapshots)")
            ch = InteractiveChart(sf, width=900, height=180, title="Running Process Count")
            ch.pack(fill="x", padx=16, pady=(0, 2))
            ch.configure_chart(y_suffix="", filled=True)
            ch.set_data(
                [("Processes", [s.get("process_count") or 0 for s in ordered], Theme.PINK)],
                [self._ts_label(s["timestamp"]) for s in ordered])

        self._section(sf, "Snapshots  \u2014  select to view process list")

        split = tk.PanedWindow(sf, orient="horizontal", bg=Theme.BORDER,
                                sashwidth=3, sashrelief="flat")
        split.pack(fill="both", expand=True, padx=16, pady=(0, 4))

        left = tk.Frame(split, bg=Theme.BG)
        split.add(left, minsize=250)

        cols = ("Timestamp", "Processes")
        widths = [180, 80]
        rows = [(str(s.get("timestamp", ""))[:19], s.get("process_count", 0))
                for s in snapshots[:30]]
        snap_tree = self._scrollable_tree(left, cols, widths, rows, expand=True)

        right = tk.Frame(split, bg=Theme.BG_CARD, padx=8, pady=8)
        split.add(right, minsize=400)

        detail_label = tk.Label(right, text="Select a snapshot to see processes",
                                bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Segoe UI", 10))
        detail_label.pack(anchor="w")

        detail_text = tk.Text(right, bg=Theme.BG_INPUT, fg=Theme.TEXT,
                              font=("Consolas", 9), wrap="word", relief="flat", state="disabled")
        detail_sb = ttk.Scrollbar(right, orient="vertical", command=detail_text.yview)
        detail_text.configure(yscrollcommand=detail_sb.set)
        detail_text.pack(side="left", fill="both", expand=True, pady=(4, 0))
        detail_sb.pack(side="right", fill="y", pady=(4, 0))

        def _on_snap_select(event):
            sel = snap_tree.selection()
            if not sel:
                return
            idx = snap_tree.index(sel[0])
            if idx >= len(snapshots):
                return
            snap = snapshots[idx]
            plist_raw = snap.get("process_list", "[]")
            try:
                procs = json.loads(plist_raw)
                counts: Dict[str, int] = {}
                for p in procs:
                    if p:
                        counts[p] = counts.get(p, 0) + 1
                sorted_procs = sorted(counts.items(), key=lambda x: -x[1])
                detail_label.configure(
                    text=f"{snap.get('timestamp', '')} - {snap.get('process_count', 0)} processes")
                detail_text.configure(state="normal")
                detail_text.delete("1.0", "end")
                for name, count in sorted_procs:
                    suffix = f"  x{count}" if count > 1 else ""
                    detail_text.insert("end", f"{name}{suffix}\n")
                detail_text.configure(state="disabled")
            except (json.JSONDecodeError, TypeError):
                pass

        snap_tree.bind("<<TreeviewSelect>>", _on_snap_select)

    # =========================================================================
    # TAB: Database
    # =========================================================================

    def _build_database(self, data: dict):
        sf = self._clear_tab()
        records = data.get("records", {})
        time_range = data.get("time_range", (None, None))
        db_path = data.get("db_path", "")
        db_size = Path(db_path).stat().st_size if db_path and Path(db_path).exists() else 0

        self._section(sf, "Database Information")
        card = self._card(sf)

        pairs = [
            ("File", db_path),
            ("Size", self._fmt_bytes(db_size)),
        ]
        if time_range[0]:
            pairs += [
                ("First Record", str(time_range[0])[:19]),
                ("Last Record", str(time_range[1])[:19]),
            ]
        for lbl, val in pairs:
            r = tk.Frame(card, bg=Theme.BG_CARD)
            r.pack(fill="x", pady=2)
            tk.Label(r, text=f"{lbl}:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                     font=("Segoe UI", 9), width=14, anchor="w").pack(side="left")
            tk.Label(r, text=val, bg=Theme.BG_CARD, fg=Theme.TEXT,
                     font=("Consolas", 9)).pack(side="left")

        self._section(sf, "Table Record Counts")
        card2 = self._card(sf)
        row = tk.Frame(card2, bg=Theme.BG_CARD)
        row.pack(fill="x")

        for table, count in sorted(records.items()):
            f = tk.Frame(row, bg=Theme.BG_INPUT, padx=14, pady=8)
            f.pack(side="left", padx=(0, 8), pady=2)
            tk.Label(f, text=table, bg=Theme.BG_INPUT,
                     fg=Theme.TEXT_DIM, font=("Segoe UI", 8)).pack()
            tk.Label(f, text=f"{count:,}", bg=Theme.BG_INPUT,
                     fg=Theme.TEXT, font=("Consolas", 14, "bold")).pack()

        self._section(sf, "Database Schema")
        schema_card = self._card(sf)

        tables_schema = {
            "system_metrics": [
                "id, timestamp, cpu_percent, memory_percent, memory_used_mb, memory_total_mb",
                "disk_read_bytes, disk_write_bytes, network_sent_bytes, network_recv_bytes",
                "gpu_percent, gpu_memory_percent, gpu_memory_used_mb, created_at"
            ],
            "processes": [
                "id, timestamp, pid, name, cpu_percent, memory_percent, memory_mb",
                "disk_read_bytes, disk_write_bytes, network_connections, status, create_time"
            ],
            "keyboard_inputs": ["id, timestamp, input_text, duration_ms, input_type, created_at"],
            "disk_usage": ["id, timestamp, drive_letter, total_gb, used_gb, free_gb, percent"],
            "process_snapshots": ["id, timestamp, process_list (JSON), process_count, created_at"]
        }
        for tbl, cols in tables_schema.items():
            tf = tk.Frame(schema_card, bg=Theme.BG_CARD)
            tf.pack(fill="x", pady=3)
            tk.Label(tf, text=f"\u25b8 {tbl}", bg=Theme.BG_CARD, fg=Theme.ACCENT,
                     font=("Consolas", 9, "bold")).pack(anchor="w")
            for line in cols:
                tk.Label(tf, text=f"    {line}", bg=Theme.BG_CARD, fg=Theme.TEXT_MUTED,
                         font=("Consolas", 8)).pack(anchor="w")

        tk.Frame(sf, bg=Theme.BG, height=16).pack()

    # =========================================================================
    # Export CSV
    # =========================================================================

    def _export_csv(self):
        if not self.selected_host:
            messagebox.showinfo("Export", "Select a host first")
            return
        filename = filedialog.asksaveasfilename(
            title="Export Metrics", defaultextension=".csv",
            initialfile=f"{self.selected_host}_metrics.csv",
            filetypes=[("CSV files", "*.csv")])
        if not filename:
            return

        db_path = self.databases[self.selected_host]
        hours = self._history_hours
        self._status_var.set("Exporting...")

        def _do_export():
            try:
                history = MonitoringDB(db_path).get_metrics_history(hours)
                if not history:
                    self.root.after(0, lambda: messagebox.showinfo("Export", "No data to export"))
                    return
                with open(filename, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Timestamp", "CPU%", "Memory%", "GPU%", "GPU Mem%",
                                     "Mem Used MB", "Mem Total MB",
                                     "Net Sent B", "Net Recv B", "Disk Read B", "Disk Write B"])
                    for r in history:
                        writer.writerow([r.get(k, 0) for k in [
                            "timestamp", "cpu_percent", "memory_percent", "gpu_percent",
                            "gpu_memory_percent", "memory_used_mb", "memory_total_mb",
                            "network_sent_bytes", "network_recv_bytes",
                            "disk_read_bytes", "disk_write_bytes"]])
                n = len(history)
                self.root.after(0, lambda: (
                    messagebox.showinfo("Export", f"Exported {n} records\n{filename}"),
                    self._status_var.set(f"Exported {n} records")
                ))
            except Exception as e:
                err = str(e)
                self.root.after(0, lambda: messagebox.showerror("Error", err))

        threading.Thread(target=_do_export, daemon=True).start()


def main():
    root = tk.Tk()
    MonitoringDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()