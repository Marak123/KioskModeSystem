"""
KioskReportSystem - Configuration Editor
Single-file tkinter application for creating and editing host configurations.
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
from copy import deepcopy


# =============================================================================
# Theme
# =============================================================================

class Theme:
    BG = "#1e1e2e"
    BG_SECONDARY = "#252540"
    BG_CARD = "#2e2e4a"
    BG_INPUT = "#3a3a58"
    BORDER = "#404065"
    TEXT = "#e0e0f0"
    TEXT_DIM = "#8888aa"
    TEXT_MUTED = "#606080"
    ACCENT = "#7c7cf0"
    ACCENT_HOVER = "#9595ff"
    GREEN = "#50c878"
    YELLOW = "#f0c050"
    ORANGE = "#e08040"
    RED = "#e05050"
    BLUE = "#5090e0"


# =============================================================================
# Constants
# =============================================================================

APP_TYPES = ["Firefox", "Chrome", "Edge", "HikViewer", "iVMS-4200"]
BROWSER_TYPES = ["Firefox", "Chrome", "Edge"]
CAMERA_TYPES = ["HikViewer", "iVMS-4200"]
# Keep this list in sync with the reports registered in
# src/config/software/reports.py (this editor is standalone and does not import it).
REPORT_NAMES = [
    "ExampleDashboard", "SampleReport", "Clock", "NotFound",
]
LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]
SUBSTREAM_OPTIONS = ["sub", "main"]
LAYOUT_OPTIONS = ["1x1", "2x2", "3x3", "4x4"]
# IMPORTANT: must match SecuritySettings.PASSWORD_SALT in
# src/config/software/security.py so hashes are compatible with the main app.
PASSWORD_SALT = "kiosk-mode-default-salt-change-me"


def hash_password(password: str) -> str:
    salted = f"{PASSWORD_SALT}{password}"
    return hashlib.sha256(salted.encode("utf-8")).hexdigest()


def find_config_dir() -> Optional[Path]:
    current_dir = Path(__file__).parent
    candidates = [
        current_dir / ".." / "data" / "config",
        current_dir / ".." / ".." / "data" / "config",
        current_dir / "data" / "config",
        Path("data/config"),
    ]
    for c in candidates:
        if c.exists():
            return c.resolve()
    return None


def load_json(path: Path) -> Dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_json(path: Path, data: Dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# =============================================================================
# Main Application
# =============================================================================

class ConfigEditor:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("KioskReportSystem - Config Editor")
        self.root.geometry("1400x900")
        self.root.minsize(1100, 700)
        self.root.configure(bg=Theme.BG)

        self.config_dir: Optional[Path] = find_config_dir()
        self.default_config: Dict = {}
        self.current_file: Optional[Path] = None
        self.current_config: Dict = {}
        self.original_config: Dict = {}
        self._modified = False

        self._configure_styles()
        self._build_ui()
        self.root.bind("<Control-s>", lambda e: self._save())
        self.root.bind("<Control-z>", lambda e: self._revert())

        if self.config_dir:
            self._load_default_config()
            self._refresh_file_list()

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                         fieldbackground=Theme.BG_CARD, font=("Consolas", 10), rowheight=26)
        style.configure("Treeview.Heading", background=Theme.BG_SECONDARY,
                         foreground=Theme.ACCENT, font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", Theme.ACCENT)])
        style.configure("TNotebook", background=Theme.BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=Theme.BG_CARD, foreground=Theme.TEXT,
                         font=("Segoe UI", 10), padding=(12, 6))
        style.map("TNotebook.Tab", background=[("selected", Theme.ACCENT)],
                  foreground=[("selected", "white")])

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=Theme.BG, height=50)
        header.pack(fill="x", padx=16, pady=(12, 0))
        header.pack_propagate(False)
        tk.Label(header, text="Config Editor", bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 16, "bold")).pack(side="left")

        btn_f = tk.Frame(header, bg=Theme.BG)
        btn_f.pack(side="right")
        tk.Button(btn_f, text="Save (Ctrl+S)", bg=Theme.GREEN, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                  command=self._save).pack(side="right", padx=(8, 0))
        tk.Button(btn_f, text="Revert (Ctrl+Z)", bg=Theme.ORANGE, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                  command=self._revert).pack(side="right", padx=(8, 0))
        tk.Button(btn_f, text="New Config", bg=Theme.ACCENT, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                  command=self._new_config).pack(side="right", padx=(8, 0))
        tk.Button(btn_f, text="Delete Config", bg=Theme.RED, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=10, pady=4,
                  command=self._delete_config).pack(side="right")

        # Main paned
        paned = tk.PanedWindow(self.root, orient="horizontal", bg=Theme.BORDER,
                                sashwidth=4, sashrelief="flat")
        paned.pack(fill="both", expand=True, padx=16, pady=12)

        # Left: File list
        left = tk.Frame(paned, bg=Theme.BG, width=280)
        paned.add(left, minsize=220)
        self._build_file_list(left)

        # Right: Editor
        right = tk.Frame(paned, bg=Theme.BG)
        paned.add(right, minsize=700)
        self._build_editor(right)

        # Status bar
        self._status_var = tk.StringVar(value="Ready")
        tk.Label(self.root, textvariable=self._status_var, bg=Theme.BG_SECONDARY,
                 fg=Theme.TEXT_DIM, font=("Consolas", 9), anchor="w", padx=12, pady=4
                 ).pack(fill="x", side="bottom")

    def _build_file_list(self, parent):
        tk.Label(parent, text="Config Files", bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=8, pady=(0, 8))

        container = tk.Frame(parent, bg=Theme.BG)
        container.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(container, orient="vertical")
        scrollbar.pack(side="right", fill="y")

        self._file_listbox = tk.Listbox(
            container, bg=Theme.BG_CARD, fg=Theme.TEXT, font=("Consolas", 10),
            selectbackground=Theme.ACCENT, selectforeground="white",
            highlightthickness=0, borderwidth=0, activestyle="none",
            yscrollcommand=scrollbar.set)
        self._file_listbox.pack(fill="both", expand=True)
        scrollbar.configure(command=self._file_listbox.yview)
        self._file_listbox.bind("<<ListboxSelect>>", self._on_file_selected)

    def _build_editor(self, parent):
        self._editor_frame = parent
        self._notebook = ttk.Notebook(parent)
        self._notebook.pack(fill="both", expand=True)

        # Tabs
        self._tab_monitors = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_schedule = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_network = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_security = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_kiosk = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_status = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_monitoring = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_logging = tk.Frame(self._notebook, bg=Theme.BG)
        self._tab_json = tk.Frame(self._notebook, bg=Theme.BG)

        self._notebook.add(self._tab_monitors, text="Monitors")
        self._notebook.add(self._tab_schedule, text="Schedule")
        self._notebook.add(self._tab_network, text="Network")
        self._notebook.add(self._tab_security, text="Security")
        self._notebook.add(self._tab_kiosk, text="Kiosk")
        self._notebook.add(self._tab_status, text="Status")
        self._notebook.add(self._tab_monitoring, text="Monitoring")
        self._notebook.add(self._tab_logging, text="Logging")
        self._notebook.add(self._tab_json, text="JSON Preview")

    # =========================================================================
    # File Management
    # =========================================================================

    def _load_default_config(self):
        if self.config_dir:
            path = self.config_dir / "default_config.json"
            self.default_config = load_json(path)

    def _refresh_file_list(self):
        self._file_listbox.delete(0, "end")
        if not self.config_dir:
            return
        files = sorted(self.config_dir.glob("*_config.json"))
        for f in files:
            name = f.stem.replace("_config", "")
            if name == "default":
                self._file_listbox.insert("end", "[DEFAULT] default_config.json")
            elif name == "EXAMPLE_HOST":
                self._file_listbox.insert("end", "[EXAMPLE] EXAMPLE_HOST_config.json")
            else:
                self._file_listbox.insert("end", f"{name}")
        self._status_var.set(f"Found {len(files)} config file(s) in {self.config_dir}")

    def _on_file_selected(self, event):
        sel = self._file_listbox.curselection()
        if not sel:
            return
        text = self._file_listbox.get(sel[0])
        if text.startswith("[DEFAULT]"):
            name = "default"
        elif text.startswith("[EXAMPLE]"):
            name = "EXAMPLE_HOST"
        else:
            name = text
        path = self.config_dir / f"{name}_config.json"
        if path.exists():
            self.current_file = path
            self.current_config = load_json(path)
            self.original_config = deepcopy(self.current_config)
            self._modified = False
            self._render_all_tabs()
            self._status_var.set(f"Loaded: {path.name}")

    def _new_config(self):
        hostname = simpledialog.askstring("New Config", "Enter hostname:",
                                           parent=self.root)
        if not hostname or not hostname.strip():
            return
        hostname = hostname.strip()
        path = self.config_dir / f"{hostname}_config.json"
        if path.exists():
            messagebox.showwarning("Exists", f"Config for {hostname} already exists!")
            return
        config = {
            "_comment": f"Host-specific configuration for {hostname}.",
            "_hostname": hostname,
            "_created": datetime.now().isoformat(),
        }
        save_json(path, config)
        self._refresh_file_list()
        self._status_var.set(f"Created: {path.name}")

    def _delete_config(self):
        if not self.current_file:
            return
        if "default_config" in self.current_file.name:
            messagebox.showwarning("Cannot Delete", "Cannot delete default config!")
            return
        if messagebox.askyesno("Delete", f"Delete {self.current_file.name}?"):
            self.current_file.unlink()
            self.current_file = None
            self.current_config = {}
            self._refresh_file_list()

    def _save(self):
        if not self.current_file:
            return
        self._collect_from_tabs()
        save_json(self.current_file, self.current_config)
        self.original_config = deepcopy(self.current_config)
        self._modified = False
        self._render_json_tab()
        self._status_var.set(f"Saved: {self.current_file.name}")
        messagebox.showinfo("Saved", f"Configuration saved to {self.current_file.name}")

    def _revert(self):
        if not self.current_file:
            return
        self.current_config = deepcopy(self.original_config)
        self._modified = False
        self._render_all_tabs()
        self._status_var.set("Reverted to last saved state")

    # =========================================================================
    # Tab Rendering
    # =========================================================================

    def _render_all_tabs(self):
        self._render_monitors_tab()
        self._render_schedule_tab()
        self._render_network_tab()
        self._render_security_tab()
        self._render_kiosk_tab()
        self._render_status_tab()
        self._render_monitoring_tab()
        self._render_logging_tab()
        self._render_json_tab()

    def _clear_tab(self, tab):
        for w in tab.winfo_children():
            w.destroy()

    def _make_scrollable(self, parent):
        canvas = tk.Canvas(parent, bg=Theme.BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        frame = tk.Frame(canvas, bg=Theme.BG)
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        return frame

    def _label(self, parent, text, bold=False):
        font = ("Segoe UI", 10, "bold") if bold else ("Segoe UI", 10)
        return tk.Label(parent, text=text, bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=font, anchor="w")

    def _entry(self, parent, var, width=30):
        e = tk.Entry(parent, textvariable=var, bg=Theme.BG_INPUT, fg=Theme.TEXT,
                     insertbackground=Theme.TEXT, font=("Consolas", 10),
                     relief="flat", width=width)
        e.configure(highlightbackground=Theme.BORDER, highlightthickness=1)
        return e

    def _combo(self, parent, var, values, width=25):
        c = ttk.Combobox(parent, textvariable=var, values=values, width=width, state="readonly")
        return c

    def _check(self, parent, var, text=""):
        return tk.Checkbutton(parent, text=text, variable=var, bg=Theme.BG_CARD,
                               fg=Theme.TEXT, selectcolor=Theme.BG_INPUT,
                               activebackground=Theme.BG_CARD, activeforeground=Theme.TEXT,
                               font=("Segoe UI", 10))

    def _section_frame(self, parent, title):
        tk.Label(parent, text=title, bg=Theme.BG, fg=Theme.ACCENT,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        f = tk.Frame(parent, bg=Theme.BG_CARD, padx=16, pady=12,
                     highlightbackground=Theme.BORDER, highlightthickness=1)
        f.pack(fill="x", padx=12, pady=(0, 8))
        return f

    def _form_row(self, parent, label_text, widget_factory, row_idx):
        self._label(parent, label_text).grid(row=row_idx, column=0, sticky="w", padx=(0, 12), pady=4)
        w = widget_factory()
        w.grid(row=row_idx, column=1, sticky="w", pady=4)
        return w

    # === Monitors Tab ===

    def _render_monitors_tab(self):
        self._clear_tab(self._tab_monitors)
        frame = self._make_scrollable(self._tab_monitors)

        monitors = self.current_config.get("monitors", [])

        # Add/Remove buttons
        btn_f = tk.Frame(frame, bg=Theme.BG)
        btn_f.pack(fill="x", padx=12, pady=8)
        tk.Button(btn_f, text="+ Add Monitor", bg=Theme.GREEN, fg="white",
                  font=("Segoe UI", 10), relief="flat", padx=12, pady=4,
                  command=self._add_monitor).pack(side="left")

        self._monitor_widgets = []
        for i, mon in enumerate(monitors):
            self._render_monitor_card(frame, i, mon)

    def _render_monitor_card(self, parent, idx, mon: Dict):
        section = self._section_frame(parent, f"Monitor {idx}")

        # Delete button
        tk.Button(section, text="X Remove", bg=Theme.RED, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=8, pady=2,
                  command=lambda i=idx: self._remove_monitor(i)).grid(row=0, column=2, sticky="e")

        widgets = {}

        # monitor_index
        var = tk.IntVar(value=mon.get("monitor_index", 0))
        self._label(section, "Monitor Index:").grid(row=0, column=0, sticky="w", padx=(0, 12), pady=4)
        w = tk.Spinbox(section, from_=0, to=3, textvariable=var, width=5,
                        bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10))
        w.grid(row=0, column=1, sticky="w", pady=4)
        widgets["monitor_index"] = var

        # app_type - zmiana powoduje przebudowe karty
        app_type_var = tk.StringVar(value=mon.get("app_type", "Firefox"))
        self._label(section, "App Type:").grid(row=1, column=0, sticky="w", padx=(0, 12), pady=4)
        c = self._combo(section, app_type_var, APP_TYPES, width=20)
        c.grid(row=1, column=1, sticky="w", pady=4)
        widgets["app_type"] = app_type_var

        # Kontener na dynamiczne pola - latwiejsze czyszczenie
        fields_frame = tk.Frame(section, bg=Theme.BG_CARD)
        fields_frame.grid(row=2, column=0, columnspan=3, sticky="ew")

        def _build_fields(atype=None, from_change=False):
            if atype is None:
                atype = app_type_var.get()
            # Wyczysc stare pola
            for child in fields_frame.winfo_children():
                child.destroy()
            # Usun stare klucze widget (zostawiamy monitor_index i app_type)
            for k in list(widgets.keys()):
                if k not in ("monitor_index", "app_type"):
                    del widgets[k]

            # Przy zmianie app_type - zaktualizuj mon i usun klucze starego typu
            if from_change:
                mon["app_type"] = atype
                browser_keys = {"report_name", "report_url", "refresh_interval_minutes",
                                "use_selenium", "private_mode"}
                camera_keys = {"cameras", "substream", "layout", "password"}
                if atype in BROWSER_TYPES:
                    for k in camera_keys:
                        mon.pop(k, None)
                elif atype in CAMERA_TYPES:
                    for k in browser_keys:
                        mon.pop(k, None)

            if atype in BROWSER_TYPES:
                self._build_browser_fields(fields_frame, mon, widgets)
            elif atype in CAMERA_TYPES:
                self._build_camera_fields(fields_frame, mon, widgets)

        c.bind("<<ComboboxSelected>>", lambda e: _build_fields(from_change=True))
        _build_fields(mon.get("app_type", "Firefox"))

        self._monitor_widgets.append(widgets)

    def _build_browser_fields(self, parent, mon: Dict, widgets: Dict):
        """Buduje pola formularza dla przegladarek (Firefox/Chrome/Edge)."""
        # Radio: report_name vs report_url
        has_url = bool(mon.get("report_url", ""))
        report_mode = tk.StringVar(value="url" if has_url else "name")

        r = 0
        self._label(parent, "Report Source:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        radio_frame = tk.Frame(parent, bg=Theme.BG_CARD)
        radio_frame.grid(row=r, column=1, sticky="w", pady=4)
        tk.Radiobutton(radio_frame, text="Report Name", variable=report_mode, value="name",
                       bg=Theme.BG_CARD, fg=Theme.TEXT, selectcolor=Theme.BG_INPUT,
                       activebackground=Theme.BG_CARD, activeforeground=Theme.TEXT,
                       font=("Segoe UI", 10),
                       command=lambda: _toggle_report_mode()
                       ).pack(side="left", padx=(0, 16))
        tk.Radiobutton(radio_frame, text="Report URL", variable=report_mode, value="url",
                       bg=Theme.BG_CARD, fg=Theme.TEXT, selectcolor=Theme.BG_INPUT,
                       activebackground=Theme.BG_CARD, activeforeground=Theme.TEXT,
                       font=("Segoe UI", 10),
                       command=lambda: _toggle_report_mode()
                       ).pack(side="left")
        widgets["_report_mode"] = report_mode

        # Report Name row
        r += 1
        name_label = self._label(parent, "Report Name:")
        name_label.grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        name_var = tk.StringVar(value=mon.get("report_name", ""))
        name_combo = self._combo(parent, name_var, REPORT_NAMES, width=25)
        name_combo.grid(row=r, column=1, sticky="w", pady=4)
        widgets["report_name"] = name_var

        # Report URL row
        r += 1
        url_label = self._label(parent, "Report URL:")
        url_label.grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        url_var = tk.StringVar(value=mon.get("report_url", ""))
        url_entry = self._entry(parent, url_var, width=50)
        url_entry.grid(row=r, column=1, sticky="w", pady=4)
        widgets["report_url"] = url_var

        def _toggle_report_mode():
            if report_mode.get() == "name":
                name_label.grid()
                name_combo.grid()
                url_label.grid_remove()
                url_entry.grid_remove()
            else:
                name_label.grid_remove()
                name_combo.grid_remove()
                url_label.grid()
                url_entry.grid()

        _toggle_report_mode()

        # Remaining browser fields
        r += 1
        var = tk.IntVar(value=mon.get("refresh_interval_minutes", 15))
        self._label(parent, "Refresh (min):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(parent, from_=1, to=1440, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        widgets["refresh_interval_minutes"] = var

        r += 1
        var = tk.BooleanVar(value=mon.get("use_selenium", True))
        self._label(parent, "Selenium:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._check(parent, var, "Use Selenium").grid(row=r, column=1, sticky="w", pady=4)
        widgets["use_selenium"] = var

        r += 1
        var = tk.BooleanVar(value=mon.get("private_mode", True))
        self._label(parent, "Private:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._check(parent, var, "Private Mode").grid(row=r, column=1, sticky="w", pady=4)
        widgets["private_mode"] = var

    def _build_camera_fields(self, parent, mon: Dict, widgets: Dict):
        """Buduje pola formularza dla kamer (HikViewer/iVMS-4200)."""
        r = 0
        cams = mon.get("cameras", [])
        var = tk.StringVar(value=", ".join(cams) if isinstance(cams, list) else str(cams))
        self._label(parent, "Cameras:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._entry(parent, var, width=40).grid(row=r, column=1, sticky="w", pady=4)
        widgets["cameras"] = var

        r += 1
        var = tk.StringVar(value=mon.get("substream", "sub"))
        self._label(parent, "Substream:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._combo(parent, var, SUBSTREAM_OPTIONS, width=10).grid(row=r, column=1, sticky="w", pady=4)
        widgets["substream"] = var

        r += 1
        var = tk.StringVar(value=mon.get("layout", "2x2"))
        self._label(parent, "Layout:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._combo(parent, var, LAYOUT_OPTIONS, width=10).grid(row=r, column=1, sticky="w", pady=4)
        widgets["layout"] = var

        r += 1
        var = tk.StringVar(value=mon.get("password", ""))
        self._label(parent, "Password:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._entry(parent, var, width=25).grid(row=r, column=1, sticky="w", pady=4)
        widgets["password"] = var

    def _add_monitor(self):
        monitors = self.current_config.setdefault("monitors", [])
        monitors.append({"monitor_index": len(monitors), "app_type": "Firefox", "report_name": "ExampleDashboard"})
        self._render_monitors_tab()

    def _remove_monitor(self, idx):
        monitors = self.current_config.get("monitors", [])
        if 0 <= idx < len(monitors):
            monitors.pop(idx)
            self._render_monitors_tab()

    def _collect_monitors(self):
        monitors = self.current_config.get("monitors", [])
        for i, widgets in enumerate(self._monitor_widgets):
            if i >= len(monitors):
                break
            mon = monitors[i]
            # Sprawdz tryb report (name vs url)
            report_mode = widgets.get("_report_mode")
            mode = report_mode.get() if report_mode else "name"

            for key, var in widgets.items():
                if key.startswith("_"):
                    continue
                val = var.get()
                if key == "cameras":
                    val = [c.strip() for c in val.split(",") if c.strip()]
                elif key == "monitor_index":
                    val = int(val)
                elif key == "refresh_interval_minutes":
                    val = int(val)
                elif key == "report_name" and mode == "url":
                    mon.pop("report_name", None)
                    continue
                elif key == "report_url":
                    if mode == "name":
                        mon.pop("report_url", None)
                        continue
                    val = val.strip()
                    if not val:
                        mon.pop("report_url", None)
                        continue
                mon[key] = val

    # === Schedule Tab ===

    def _render_schedule_tab(self):
        self._clear_tab(self._tab_schedule)
        frame = self._make_scrollable(self._tab_schedule)
        sched = self.current_config.get("schedule", {})

        section = self._section_frame(frame, "Restart Schedule")

        self._sched_vars = {}
        r = 0

        var = tk.BooleanVar(value=sched.get("restart_enabled", True))
        self._label(section, "Restart Enabled:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._check(section, var).grid(row=r, column=1, sticky="w", pady=4)
        self._sched_vars["restart_enabled"] = var

        r += 1
        var = tk.IntVar(value=sched.get("restart_hour", 2))
        self._label(section, "Restart Hour:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=0, to=23, textvariable=var, width=5,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sched_vars["restart_hour"] = var

        r += 1
        var = tk.IntVar(value=sched.get("restart_minute", 0))
        self._label(section, "Restart Minute:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=0, to=59, textvariable=var, width=5,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sched_vars["restart_minute"] = var

        r += 1
        var = tk.IntVar(value=sched.get("restart_warning_seconds", 300))
        self._label(section, "Warning (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=0, to=600, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sched_vars["restart_warning_seconds"] = var

        r += 1
        var = tk.IntVar(value=sched.get("restart_countdown_seconds", 60))
        self._label(section, "Countdown (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=0, to=300, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sched_vars["restart_countdown_seconds"] = var

    def _collect_schedule(self):
        if not hasattr(self, '_sched_vars'):
            return
        sched = self.current_config.setdefault("schedule", {})
        for key, var in self._sched_vars.items():
            sched[key] = var.get()

    # === Network Tab ===

    def _render_network_tab(self):
        self._clear_tab(self._tab_network)
        frame = self._make_scrollable(self._tab_network)
        net = self.current_config.get("network", {})

        section = self._section_frame(frame, "Network Settings")
        self._net_vars = {}
        r = 0

        for key, label, default in [
            ("internet_check_enabled", "Internet Check:", True),
            ("server_check_enabled", "Server Check:", True),
            ("wifi_fallback_enabled", "WiFi Fallback:", False),
        ]:
            var = tk.BooleanVar(value=net.get(key, default))
            self._label(section, label).grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
            self._check(section, var).grid(row=r, column=1, sticky="w", pady=4)
            self._net_vars[key] = var
            r += 1

        var = tk.IntVar(value=net.get("internet_check_interval_seconds", 30))
        self._label(section, "Check Interval (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=5, to=300, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._net_vars["internet_check_interval_seconds"] = var
        r += 1

        var = tk.StringVar(value=net.get("wifi_ssid", "") or "")
        self._label(section, "WiFi SSID:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._entry(section, var, width=25).grid(row=r, column=1, sticky="w", pady=4)
        self._net_vars["wifi_ssid"] = var
        r += 1

        # Server checks
        section2 = self._section_frame(frame, "Server Checks")
        self._server_checks_frame = section2
        self._server_checks = net.get("server_checks", [])
        self._render_server_checks()

        tk.Button(section2, text="+ Add Server Check", bg=Theme.GREEN, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=8, pady=2,
                  command=self._add_server_check).pack(anchor="w", pady=(8, 0))

    def _render_server_checks(self):
        # Clear existing check widgets
        for w in self._server_checks_frame.winfo_children():
            if isinstance(w, tk.Frame):
                w.destroy()

        self._sc_widgets = []
        for i, sc in enumerate(self._server_checks):
            row = tk.Frame(self._server_checks_frame, bg=Theme.BG_CARD)
            row.pack(fill="x", pady=2)

            host_var = tk.StringVar(value=sc.get("host", ""))
            port_var = tk.StringVar(value=str(sc.get("port", 80)))
            name_var = tk.StringVar(value=sc.get("name", ""))

            tk.Label(row, text="Host:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Segoe UI", 9)).pack(side="left")
            self._entry(row, host_var, width=15).pack(side="left", padx=4)
            tk.Label(row, text="Port:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Segoe UI", 9)).pack(side="left")
            self._entry(row, port_var, width=6).pack(side="left", padx=4)
            tk.Label(row, text="Name:", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Segoe UI", 9)).pack(side="left")
            self._entry(row, name_var, width=15).pack(side="left", padx=4)
            tk.Button(row, text="X", bg=Theme.RED, fg="white", relief="flat",
                      command=lambda idx=i: self._remove_server_check(idx)).pack(side="right")

            self._sc_widgets.append({"host": host_var, "port": port_var, "name": name_var})

    def _add_server_check(self):
        self._server_checks.append({"host": "", "port": 80, "name": ""})
        self._render_server_checks()

    def _remove_server_check(self, idx):
        if 0 <= idx < len(self._server_checks):
            self._server_checks.pop(idx)
            self._render_server_checks()

    def _collect_network(self):
        if not hasattr(self, '_net_vars'):
            return
        net = self.current_config.setdefault("network", {})
        for key, var in self._net_vars.items():
            val = var.get()
            if key == "wifi_ssid" and not val:
                val = None
            net[key] = val

        # Collect server checks
        checks = []
        for w in getattr(self, '_sc_widgets', []):
            host = w["host"].get().strip()
            if host:
                checks.append({
                    "host": host,
                    "port": int(w["port"].get() or 80),
                    "name": w["name"].get().strip(),
                })
        net["server_checks"] = checks

    # === Security Tab ===

    def _render_security_tab(self):
        self._clear_tab(self._tab_security)
        frame = self._make_scrollable(self._tab_security)
        sec = self.current_config.get("security", {})

        section = self._section_frame(frame, "Security Settings")
        self._sec_vars = {}
        r = 0

        current_hash = sec.get("admin_password_hash", "")
        tk.Label(section, text=f"Current hash: {current_hash[:20]}..." if current_hash else "No password set",
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, font=("Consolas", 9)
                 ).grid(row=r, column=0, columnspan=2, sticky="w", pady=4)
        r += 1

        var = tk.StringVar()
        self._label(section, "New Password:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        e = tk.Entry(section, textvariable=var, show="*", bg=Theme.BG_INPUT, fg=Theme.TEXT,
                     insertbackground=Theme.TEXT, font=("Consolas", 10), relief="flat", width=25)
        e.grid(row=r, column=1, sticky="w", pady=4)
        self._sec_vars["new_password"] = var
        r += 1

        tk.Button(section, text="Set Password", bg=Theme.ACCENT, fg="white",
                  font=("Segoe UI", 9), relief="flat", padx=8, pady=4,
                  command=self._set_password).grid(row=r, column=1, sticky="w", pady=4)
        r += 1

        var = tk.IntVar(value=sec.get("max_login_attempts", 3))
        self._label(section, "Max Attempts:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=1, to=10, textvariable=var, width=5,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sec_vars["max_login_attempts"] = var
        r += 1

        var = tk.IntVar(value=sec.get("lockout_time_seconds", 300))
        self._label(section, "Lockout (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=30, to=3600, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._sec_vars["lockout_time_seconds"] = var

    def _set_password(self):
        pwd = self._sec_vars.get("new_password", tk.StringVar()).get()
        if not pwd:
            messagebox.showwarning("Password", "Enter a password first!")
            return
        h = hash_password(pwd)
        sec = self.current_config.setdefault("security", {})
        sec["admin_password_hash"] = h
        self._render_security_tab()
        messagebox.showinfo("Password", "Password hash updated! Remember to Save.")

    def _collect_security(self):
        if not hasattr(self, '_sec_vars'):
            return
        sec = self.current_config.setdefault("security", {})
        for key in ["max_login_attempts", "lockout_time_seconds"]:
            if key in self._sec_vars:
                sec[key] = self._sec_vars[key].get()

    # === Simple Toggle Tabs ===

    def _render_toggle_tab(self, tab, section_name, config_key, fields):
        self._clear_tab(tab)
        frame = self._make_scrollable(tab)
        data = self.current_config.get(config_key, {})
        section = self._section_frame(frame, section_name)
        tab._section_frame_ref = section
        vars_dict = {}
        for r, (key, label, default) in enumerate(fields):
            var = tk.BooleanVar(value=data.get(key, default))
            self._label(section, label).grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
            self._check(section, var).grid(row=r, column=1, sticky="w", pady=4)
            vars_dict[key] = var
        return vars_dict

    def _render_kiosk_tab(self):
        self._kiosk_vars = self._render_toggle_tab(
            self._tab_kiosk, "Kiosk Mode", "kiosk", [
                ("kill_explorer", "Kill Explorer:", True),
                ("block_system_keys", "Block System Keys:", True),
            ])
        # Mouse hold duration
        kiosk = self.current_config.get("kiosk", {})
        section = self._tab_kiosk._section_frame_ref
        r = len(self._kiosk_vars)
        var = tk.IntVar(value=kiosk.get("mouse_hold_duration_seconds", 3))
        self._label(section, "Mouse Hold (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=1, to=10, textvariable=var, width=5,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._kiosk_vars["mouse_hold_duration_seconds"] = var

    def _render_status_tab(self):
        self._clear_tab(self._tab_status)
        frame = self._make_scrollable(self._tab_status)
        status = self.current_config.get("status", {})
        section = self._section_frame(frame, "Status Reporter")
        self._status_cfg_vars = {}
        r = 0

        var = tk.StringVar(value=status.get("server_url", "") or "")
        self._label(section, "Server URL:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._entry(section, var, width=35).grid(row=r, column=1, sticky="w", pady=4)
        self._status_cfg_vars["server_url"] = var
        r += 1

        var = tk.IntVar(value=status.get("report_interval_seconds", 60))
        self._label(section, "Interval (sec):").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        tk.Spinbox(section, from_=10, to=600, textvariable=var, width=8,
                    bg=Theme.BG_INPUT, fg=Theme.TEXT, font=("Consolas", 10)
                    ).grid(row=r, column=1, sticky="w", pady=4)
        self._status_cfg_vars["report_interval_seconds"] = var

    def _render_monitoring_tab(self):
        self._monitoring_vars = self._render_toggle_tab(
            self._tab_monitoring, "Monitoring", "monitoring", [
                ("enable_resource_monitoring", "Resource Monitoring:", True),
                ("enable_process_monitoring", "Process Monitoring:", True),
                ("enable_screenshot_on_error", "Screenshot on Error:", False),
                ("enable_health_check", "Health Check:", True),
            ])

    def _render_logging_tab(self):
        self._clear_tab(self._tab_logging)
        frame = self._make_scrollable(self._tab_logging)
        log = self.current_config.get("logging", {})
        section = self._section_frame(frame, "Logging")
        self._log_vars = {}
        r = 0

        var = tk.StringVar(value=log.get("log_level", "INFO"))
        self._label(section, "Log Level:").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        self._combo(section, var, LOG_LEVELS, width=15).grid(row=r, column=1, sticky="w", pady=4)
        self._log_vars["log_level"] = var
        r += 1

        for key, label, default in [
            ("enable_file_logging", "File Logging:", True),
            ("enable_console_logging", "Console Logging:", True),
        ]:
            var = tk.BooleanVar(value=log.get(key, default))
            self._label(section, label).grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
            self._check(section, var).grid(row=r, column=1, sticky="w", pady=4)
            self._log_vars[key] = var
            r += 1

    # === JSON Preview Tab ===

    def _render_json_tab(self):
        self._clear_tab(self._tab_json)
        text = tk.Text(self._tab_json, bg=Theme.BG_CARD, fg=Theme.TEXT,
                        font=("Consolas", 10), insertbackground=Theme.TEXT,
                        wrap="word", padx=12, pady=12)
        text.pack(fill="both", expand=True, padx=12, pady=12)

        # Show current config as JSON
        self._collect_from_tabs()
        json_str = json.dumps(self.current_config, indent=4, ensure_ascii=False, default=str)
        text.insert("1.0", json_str)
        text.configure(state="disabled")

    # =========================================================================
    # Collect from all tabs
    # =========================================================================

    def _collect_from_tabs(self):
        self._collect_monitors()
        self._collect_schedule()
        self._collect_network()
        self._collect_security()

        # Kiosk
        if hasattr(self, '_kiosk_vars'):
            kiosk = self.current_config.setdefault("kiosk", {})
            for key, var in self._kiosk_vars.items():
                kiosk[key] = var.get()

        # Status
        if hasattr(self, '_status_cfg_vars'):
            status = self.current_config.setdefault("status", {})
            for key, var in self._status_cfg_vars.items():
                val = var.get()
                if key == "server_url" and not val:
                    val = None
                status[key] = val

        # Monitoring
        if hasattr(self, '_monitoring_vars'):
            mon = self.current_config.setdefault("monitoring", {})
            for key, var in self._monitoring_vars.items():
                mon[key] = var.get()

        # Logging
        if hasattr(self, '_log_vars'):
            log = self.current_config.setdefault("logging", {})
            for key, var in self._log_vars.items():
                log[key] = var.get()


def main():
    root = tk.Tk()
    app = ConfigEditor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
