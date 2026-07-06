"""
KioskReportSystem - Status Viewer
Single-file tkinter application for viewing host status JSON files.
Reads from data/status/<hostname>.status.json files.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
import threading


# =============================================================================
# Theme
# =============================================================================

class Theme:
    BG = "#1a1a2e"
    BG_SECONDARY = "#252540"
    BG_CARD = "#2e2e4a"
    BG_INPUT = "#3a3a58"
    BORDER = "#404065"
    TEXT = "#e0e0f0"
    TEXT_DIM = "#8888aa"
    TEXT_MUTED = "#606080"
    ACCENT = "#6c6cf0"
    GREEN = "#50c878"
    YELLOW = "#f0c050"
    ORANGE = "#e08040"
    RED = "#e05050"
    BLUE = "#5090e0"
    CYAN = "#50c8c8"


# =============================================================================
# Status Data
# =============================================================================

def find_status_files() -> Dict[str, str]:
    """Find all status JSON files."""
    files = {}
    current_dir = Path(__file__).parent
    search_paths = [
        current_dir / ".." / "data" / "status",
        current_dir / ".." / ".." / "data" / "status",
        current_dir / "data" / "status",
        Path("data/status"),
    ]
    for sp in search_paths:
        if sp.exists():
            for f in sp.glob("*.status.json"):
                hostname = f.stem.replace(".status", "")
                files[hostname] = str(f.resolve())
            if files:
                break
    return files


def load_status(filepath: str) -> Optional[Dict]:
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def file_age_seconds(filepath: str) -> float:
    try:
        mtime = Path(filepath).stat().st_mtime
        return (datetime.now() - datetime.fromtimestamp(mtime)).total_seconds()
    except Exception:
        return 99999


def format_age(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s ago"
    elif seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    elif seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    else:
        return f"{int(seconds // 86400)}d ago"


def format_uptime(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    else:
        h = seconds // 3600
        m = (seconds % 3600) // 60
        return f"{h}h {m}m"


# =============================================================================
# Widgets
# =============================================================================

class MetricBar(tk.Frame):
    def __init__(self, parent, width=250, height=22, **kwargs):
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
        self._canvas.create_rectangle(0, 0, self._bar_w, self._bar_h, fill=Theme.BG_INPUT, outline="")
        bar_w = int(self._bar_w * percent / 100)
        if percent < 60:
            color = Theme.GREEN
        elif percent < 80:
            color = Theme.YELLOW
        elif percent < 90:
            color = Theme.ORANGE
        else:
            color = Theme.RED
        if bar_w > 0:
            self._canvas.create_rectangle(0, 0, bar_w, self._bar_h, fill=color, outline="")
        text = label or f"{percent:.1f}%"
        self._canvas.create_text(self._bar_w // 2, self._bar_h // 2, text=text,
                                 fill="white", font=("Consolas", 9, "bold"))


# =============================================================================
# Main Application
# =============================================================================

class StatusViewer:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("KioskReportSystem - Status Viewer")
        self.root.geometry("1400x900")
        self.root.minsize(1000, 600)
        self.root.configure(bg=Theme.BG)

        self.status_files: Dict[str, str] = {}
        self.status_data: Dict[str, Dict] = {}
        self.selected_host: Optional[str] = None
        self._auto_refresh = False
        self._refresh_job = None

        self._configure_styles()
        self._build_ui()
        self.root.bind("<F5>", lambda e: self._load_all_statuses())
        self._load_all_statuses()

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                         fieldbackground=Theme.BG_CARD, font=("Consolas", 10), rowheight=26)
        style.configure("Treeview.Heading", background=Theme.BG_SECONDARY,
                         foreground=Theme.ACCENT, font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", Theme.ACCENT)])

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=Theme.BG, height=50)
        header.pack(fill="x", padx=16, pady=(12, 0))
        header.pack_propagate(False)

        tk.Label(header, text="Status Viewer", bg=Theme.BG,
                 fg=Theme.ACCENT, font=("Segoe UI", 16, "bold")).pack(side="left")

        btn_frame = tk.Frame(header, bg=Theme.BG)
        btn_frame.pack(side="right")

        self._refresh_btn = tk.Button(btn_frame, text="Auto-Refresh: OFF",
                                       bg=Theme.BG_CARD, fg=Theme.TEXT,
                                       font=("Segoe UI", 9), relief="flat",
                                       padx=10, pady=4, command=self._toggle_auto_refresh)
        self._refresh_btn.pack(side="right", padx=(8, 0))

        tk.Button(btn_frame, text="Refresh (F5)", bg=Theme.ACCENT, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                  command=self._load_all_statuses).pack(side="right")

        # Main paned
        paned = tk.PanedWindow(self.root, orient="horizontal", bg=Theme.BORDER,
                                sashwidth=4, sashrelief="flat")
        paned.pack(fill="both", expand=True, padx=16, pady=12)

        left = tk.Frame(paned, bg=Theme.BG, width=300)
        paned.add(left, minsize=250)
        self._build_host_list(left)

        right = tk.Frame(paned, bg=Theme.BG)
        paned.add(right, minsize=600)
        self._build_detail_panel(right)

        # Status bar
        self._status_var = tk.StringVar(value="Ready")
        tk.Label(self.root, textvariable=self._status_var,
                 bg=Theme.BG_SECONDARY, fg=Theme.TEXT_DIM,
                 font=("Consolas", 9), anchor="w", padx=12, pady=4).pack(fill="x", side="bottom")

    def _build_host_list(self, parent):
        tk.Label(parent, text="Hosts", bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=8, pady=(0, 8))

        container = tk.Frame(parent, bg=Theme.BG)
        container.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(container, orient="vertical")
        scrollbar.pack(side="right", fill="y")

        self._host_canvas = tk.Canvas(container, bg=Theme.BG, highlightthickness=0,
                                       yscrollcommand=scrollbar.set)
        self._host_canvas.pack(fill="both", expand=True)
        scrollbar.configure(command=self._host_canvas.yview)

        self._host_frame = tk.Frame(self._host_canvas, bg=Theme.BG)
        self._host_canvas.create_window((0, 0), window=self._host_frame, anchor="nw")
        self._host_frame.bind("<Configure>",
                               lambda e: self._host_canvas.configure(
                                   scrollregion=self._host_canvas.bbox("all")))
        self._host_cards: Dict[str, tk.Frame] = {}

    def _build_detail_panel(self, parent):
        self._detail_frame = tk.Frame(parent, bg=Theme.BG)
        self._detail_frame.pack(fill="both", expand=True)
        tk.Label(self._detail_frame, text="Select a host to view status",
                 bg=Theme.BG, fg=Theme.TEXT_DIM, font=("Segoe UI", 14)).pack(expand=True)

    def _load_all_statuses(self):
        """Load all status files in background thread, then update UI."""
        self._status_var.set("Refreshing...")

        def _fetch():
            files = find_status_files()
            data = {}
            for hostname, filepath in files.items():
                d = load_status(filepath)
                if d:
                    data[hostname] = d
            return files, data

        def _apply(files, data):
            self.status_files = files
            self.status_data = data
            self._render_host_list()
            if self.selected_host and self.selected_host in self.status_data:
                self._render_detail(self.selected_host)
            self._status_var.set(
                f"Found {len(self.status_files)} host(s) | "
                f"Last refresh: {datetime.now().strftime('%H:%M:%S')}")

        def _worker():
            files, data = _fetch()
            self.root.after(0, lambda: _apply(files, data))

        threading.Thread(target=_worker, daemon=True).start()

    def _render_host_list(self):
        for w in self._host_frame.winfo_children():
            w.destroy()
        self._host_cards.clear()

        for hostname in sorted(self.status_files.keys()):
            data = self.status_data.get(hostname, {})
            filepath = self.status_files[hostname]
            age = file_age_seconds(filepath)

            card = tk.Frame(self._host_frame, bg=Theme.BG_CARD, padx=12, pady=10,
                            highlightbackground=Theme.BORDER, highlightthickness=1)
            card.pack(fill="x", padx=4, pady=3)
            card.bind("<Button-1>", lambda e, h=hostname: self._select_host(h))

            top = tk.Frame(card, bg=Theme.BG_CARD)
            top.pack(fill="x")
            top.bind("<Button-1>", lambda e, h=hostname: self._select_host(h))

            state = data.get("system_state", "unknown")
            if age > 120:
                color = Theme.TEXT_MUTED
            elif state == "running":
                color = Theme.GREEN
            elif state in ("starting", "initializing"):
                color = Theme.YELLOW
            elif state == "shutting_down":
                color = Theme.RED
            else:
                color = Theme.ORANGE

            tk.Label(top, text="\u25cf", bg=Theme.BG_CARD, fg=color,
                     font=("Segoe UI", 14)).pack(side="left")
            tk.Label(top, text=hostname, bg=Theme.BG_CARD, fg=Theme.TEXT,
                     font=("Segoe UI", 11, "bold")).pack(side="left", padx=(4, 0))
            tk.Label(top, text=format_age(age), bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                     font=("Segoe UI", 9)).pack(side="right")

            metrics = data.get("system_metrics", {})
            if metrics:
                info = tk.Frame(card, bg=Theme.BG_CARD)
                info.pack(fill="x", pady=(4, 0))
                info.bind("<Button-1>", lambda e, h=hostname: self._select_host(h))
                cpu = metrics.get("cpu_percent", 0) or 0
                mem = metrics.get("memory_percent", 0) or 0
                tk.Label(info, text=f"CPU: {cpu:.0f}%  MEM: {mem:.0f}%  State: {state}",
                         bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                         font=("Consolas", 9)).pack(anchor="w")

            self._host_cards[hostname] = card

    def _select_host(self, hostname: str):
        self.selected_host = hostname
        for h, card in self._host_cards.items():
            if h == hostname:
                card.configure(highlightbackground=Theme.ACCENT, highlightthickness=2)
            else:
                card.configure(highlightbackground=Theme.BORDER, highlightthickness=1)
        self._render_detail(hostname)

    def _render_detail(self, hostname: str):
        """Render host detail — data is already in memory (loaded async), so
        we just build the UI widgets here. Cleared synchronously so it feels instant."""
        for w in self._detail_frame.winfo_children():
            w.destroy()

        data = self.status_data.get(hostname, {})
        filepath = self.status_files.get(hostname, "")
        age = file_age_seconds(filepath)

        canvas = tk.Canvas(self._detail_frame, bg=Theme.BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self._detail_frame, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=Theme.BG)
        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        # Header
        hdr = tk.Frame(scroll_frame, bg=Theme.BG)
        hdr.pack(fill="x", padx=12, pady=(0, 12))
        tk.Label(hdr, text=hostname, bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 18, "bold")).pack(side="left")
        if age > 120:
            tk.Label(hdr, text=f"  FILE STALE ({format_age(age)})",
                     bg=Theme.BG, fg=Theme.RED, font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Button(hdr, text="Copy hostname", bg=Theme.BG_CARD, fg=Theme.TEXT,
                  font=("Segoe UI", 9), relief="flat", padx=8, pady=2,
                  command=lambda: self._copy(hostname)).pack(side="right")

        # General Info
        self._section(scroll_frame, "General Info")
        f = self._card(scroll_frame)
        state = data.get("system_state", "unknown")
        for lbl, val in [
            ("System State", state),
            ("Kiosk Version", data.get("kiosk_version", "N/A")),
            ("Uptime", format_uptime(data.get("uptime_seconds", 0))),
            ("Last Report", data.get("timestamp", "N/A")),
            ("File Age", format_age(age)),
        ]:
            self._row(f, lbl, val)

        # System Metrics
        m = data.get("system_metrics", {})
        if m:
            self._section(scroll_frame, "System Metrics")
            f = self._card(scroll_frame)
            cpu = m.get("cpu_percent", 0) or 0
            mem = m.get("memory_percent", 0) or 0
            mem_used = m.get("memory_used_mb", 0) or 0
            mem_total = m.get("memory_total_mb", 0) or 0
            disk = m.get("disk_c_percent", 0) or 0
            disk_free = m.get("disk_c_free_gb", 0) or 0

            for lbl, val, extra in [
                ("CPU", cpu, ""),
                ("Memory", mem, f"  ({mem_used:.0f}/{mem_total:.0f} MB)"),
                ("Disk C:", disk, f"  ({disk_free:.1f} GB free)"),
            ]:
                row = tk.Frame(f, bg=Theme.BG_CARD)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=f"{lbl}:", bg=Theme.BG_CARD, fg=Theme.TEXT,
                         font=("Segoe UI", 10), width=10, anchor="w").pack(side="left")
                pb = MetricBar(row, width=300, height=22)
                pb.pack(side="left", padx=(8, 8))
                pb.set_value(val, f"{val:.1f}%{extra}")

        # Applications
        apps = data.get("applications", [])
        if apps:
            self._section(scroll_frame, f"Applications ({len(apps)})")
            for app in apps:
                f = self._card(scroll_frame)
                cfg = app.get("config", {})
                st = app.get("state", {})
                health = st.get("health_status", "unknown")
                hc = Theme.GREEN if health == "healthy" else Theme.RED if health == "failed" else Theme.YELLOW

                hdr_f = tk.Frame(f, bg=Theme.BG_CARD)
                hdr_f.pack(fill="x", pady=(0, 6))
                tk.Label(hdr_f, text="\u25cf", bg=Theme.BG_CARD, fg=hc,
                         font=("Segoe UI", 12)).pack(side="left")
                tk.Label(hdr_f, text=app.get("app_type", "?"), bg=Theme.BG_CARD, fg=Theme.TEXT,
                         font=("Segoe UI", 11, "bold")).pack(side="left", padx=(4, 0))
                tk.Label(hdr_f, text=f"Monitor {cfg.get('monitor_index', '?')}",
                         bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Segoe UI", 9)).pack(side="right")

                for lbl, val in [
                    ("Report", cfg.get("report_name", "N/A")),
                    ("Health", health), ("Running", str(st.get("is_running", "?"))),
                    ("PID", str(st.get("process_id", "N/A"))),
                    ("Restarts", str(st.get("restart_count", 0))),
                    ("Last Check", str(st.get("last_health_check", "N/A"))[:19]),
                    ("Error", st.get("error_message") or "None"),
                ]:
                    self._row(f, lbl, val)

        # Network
        net = data.get("network", {})
        if net:
            self._section(scroll_frame, "Network")
            f = self._card(scroll_frame)
            inet = net.get("internet_connected", False)
            row = tk.Frame(f, bg=Theme.BG_CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text="Internet:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                     font=("Segoe UI", 10), width=15, anchor="w").pack(side="left")
            tk.Label(row, text="\u25cf Connected" if inet else "\u25cf Disconnected",
                     bg=Theme.BG_CARD, fg=Theme.GREEN if inet else Theme.RED,
                     font=("Segoe UI", 10)).pack(side="left")
            for srv, ok in net.get("servers", {}).items():
                row = tk.Frame(f, bg=Theme.BG_CARD)
                row.pack(fill="x", pady=2)
                tk.Label(row, text=f"  {srv}:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                         font=("Segoe UI", 10), width=15, anchor="w").pack(side="left")
                tk.Label(row, text="\u25cf OK" if ok else "\u25cf FAIL",
                         bg=Theme.BG_CARD, fg=Theme.GREEN if ok else Theme.RED,
                         font=("Segoe UI", 10)).pack(side="left")

        # Scheduler
        sched = data.get("scheduler", {})
        if sched:
            self._section(scroll_frame, "Scheduler")
            f = self._card(scroll_frame)
            for lbl, val in [
                ("Restart Enabled", str(sched.get("restart_enabled", "?"))),
                ("Restart Time", sched.get("restart_time", "N/A")),
                ("Next Restart", str(sched.get("next_restart", "N/A"))[:19]),
                ("Win Update", str(sched.get("windows_update_pending", "?"))),
            ]:
                self._row(f, lbl, val)

        # Monitors
        mons = data.get("monitors", [])
        if mons:
            self._section(scroll_frame, f"Display Monitors ({len(mons)})")
            f = self._card(scroll_frame)
            for mon in mons:
                p = " [PRIMARY]" if mon.get("primary") else ""
                tk.Label(f, text=f"Monitor {mon.get('index','?')}: {mon.get('resolution','?')} ({mon.get('name','?')}){p}",
                         bg=Theme.BG_CARD, fg=Theme.TEXT, font=("Consolas", 10)).pack(anchor="w", pady=1)

        # Reporter
        rep = data.get("reporter", {})
        if rep:
            self._section(scroll_frame, "Status Reporter")
            f = self._card(scroll_frame)
            for lbl, val in [
                ("Last Write", str(rep.get("last_successful_write", "N/A"))[:19]),
                ("Failures", str(rep.get("write_failures", 0))),
                ("Server", rep.get("server_url", "N/A")),
            ]:
                self._row(f, lbl, val)

        # Errors
        errs = data.get("recent_errors", [])
        if errs:
            self._section(scroll_frame, f"Recent Errors ({len(errs)})")
            f = self._card(scroll_frame)
            for err in errs[:10]:
                txt = f"[{err.get('timestamp','')}] {err.get('source','')}: {err.get('message','')}" if isinstance(err, dict) else str(err)
                tk.Label(f, text=txt, bg=Theme.BG_CARD, fg=Theme.RED,
                         font=("Consolas", 9), wraplength=700, anchor="w", justify="left").pack(anchor="w", pady=1)

        # Raw JSON
        btn_f = tk.Frame(scroll_frame, bg=Theme.BG)
        btn_f.pack(fill="x", padx=12, pady=12)
        tk.Button(btn_f, text="View Raw JSON", bg=Theme.BG_CARD, fg=Theme.TEXT,
                  font=("Segoe UI", 10), relief="flat", padx=12, pady=6,
                  command=lambda: self._show_json(hostname, data)).pack(side="left")

    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=(10, 4))

    def _card(self, parent):
        f = tk.Frame(parent, bg=Theme.BG_CARD, padx=16, pady=10,
                     highlightbackground=Theme.BORDER, highlightthickness=1)
        f.pack(fill="x", padx=12, pady=(0, 4))
        return f

    def _row(self, parent, label, value):
        r = tk.Frame(parent, bg=Theme.BG_CARD)
        r.pack(fill="x", pady=1)
        tk.Label(r, text=f"{label}:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 10), width=18, anchor="w").pack(side="left")
        tk.Label(r, text=str(value), bg=Theme.BG_CARD, fg=Theme.TEXT,
                 font=("Consolas", 10), anchor="w").pack(side="left", fill="x")

    def _copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._status_var.set(f"Copied: {text}")

    def _show_json(self, hostname, data):
        win = tk.Toplevel(self.root)
        win.title(f"Raw JSON - {hostname}")
        win.geometry("800x600")
        win.configure(bg=Theme.BG)
        t = tk.Text(win, bg=Theme.BG_CARD, fg=Theme.TEXT, font=("Consolas", 10),
                    insertbackground=Theme.TEXT, wrap="word", padx=12, pady=12)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", json.dumps(data, indent=2, ensure_ascii=False, default=str))
        t.configure(state="disabled")

    def _toggle_auto_refresh(self):
        self._auto_refresh = not self._auto_refresh
        if self._auto_refresh:
            self._refresh_btn.configure(text="Auto-Refresh: ON", bg=Theme.GREEN)
            self._do_auto_refresh()
        else:
            self._refresh_btn.configure(text="Auto-Refresh: OFF", bg=Theme.BG_CARD)
            if self._refresh_job:
                self.root.after_cancel(self._refresh_job)

    def _do_auto_refresh(self):
        if not self._auto_refresh:
            return
        self._load_all_statuses()
        self._refresh_job = self.root.after(5000, self._do_auto_refresh)


def main():
    root = tk.Tk()
    app = StatusViewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()