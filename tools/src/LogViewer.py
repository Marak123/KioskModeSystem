"""
LogViewer GUI - Modern log viewing application for SQLite-based logs
Provides advanced filtering, searching, and database selection capabilities.
Enhanced with modern design and improved readability.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font
import sqlite3
import zipfile
import tempfile
import os
import configparser
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import threading


class ConfigManager:
    """Handles configuration file management."""

    def __init__(self):
        self.config_file = Path(__file__).parent / "viewer.conf"
        self.config = configparser.ConfigParser()
        self.load_config()

    def load_config(self):
        """Load configuration from file or create default."""
        if self.config_file.exists():
            self.config.read(self.config_file)
        else:
            self.create_default_config()

    def create_default_config(self):
        """Create default configuration."""
        self.config["PATHS"] = {
            "default_logs_directory": "../../data/logs",
            "auto_scan_subdirectories": "true",
            "max_recent_databases": "10",
        }

        self.config["APPEARANCE"] = {
            "theme": "bright",
            "font_family": "Consolas",
            "font_size": "10",
            "window_width": "1600",
            "window_height": "900",
            "table_row_height": "28",
        }

        self.config["FILTERS"] = {
            "default_limit": "1000",
            "auto_refresh_interval": "0",
            "remember_last_filters": "true",
        }

        self.save_config()

    def save_config(self):
        """Save configuration to file."""
        with open(self.config_file, "w") as f:
            self.config.write(f)

    def get(self, section, key, fallback=None):
        """Get configuration value."""
        return self.config.get(section, key, fallback=fallback)

    def set(self, section, key, value):
        """Set configuration value."""
        if section not in self.config:
            self.config[section] = {}
        self.config[section][key] = str(value)
        self.save_config()


class LogDatabase:
    """Handles database operations for log viewing.

    Always copies the source file to a temp directory before opening,
    so the original (e.g. on OneDrive) is never locked by SQLite.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._temp_dir = None

    def __enter__(self):
        import shutil

        self._temp_dir = tempfile.mkdtemp()

        if self.db_path.endswith(".zip"):
            # Extract ZIP to temp, then copy the .db out
            extract_dir = os.path.join(self._temp_dir, "extracted")
            os.makedirs(extract_dir)
            with zipfile.ZipFile(self.db_path, "r") as zip_ref:
                zip_ref.extractall(extract_dir)
            db_files = list(Path(extract_dir).glob("*.db"))
            if not db_files:
                raise ValueError("No database file found in ZIP archive")
            src_db = str(db_files[0])
        else:
            src_db = self.db_path

        # Copy the database file to temp — original is released immediately
        self.actual_path = os.path.join(self._temp_dir, "snapshot.db")
        shutil.copy2(src_db, self.actual_path)

        # Also copy WAL/SHM files if they exist (important for live databases)
        for ext in ("-wal", "-shm"):
            side_file = src_db + ext
            if os.path.exists(side_file):
                shutil.copy2(side_file, self.actual_path + ext)

        self.conn = sqlite3.connect(self.actual_path)
        self.conn.row_factory = sqlite3.Row
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if hasattr(self, "conn"):
            self.conn.close()
        if self._temp_dir and os.path.exists(self._temp_dir):
            import shutil
            shutil.rmtree(self._temp_dir, ignore_errors=True)


class ModernStyle:
    """Enhanced modern styling configuration for the application."""

    BRIGHT_COLORS = {
        "bg_primary": "#f5f7fa",
        "bg_secondary": "#ffffff",
        "bg_tertiary": "#e8ecf0",
        "bg_quaternary": "#ffffff",
        "border": "#cbd5e0",
        "accent": "#4299e1",
        "accent_hover": "#3182ce",
        "accent_secondary": "#9f7aea",
        "success": "#48bb78",
        "warning": "#ed8936",
        "error": "#e53e3e",
        "info": "#4299e1",
        "text_primary": "#2d3748",
        "text_secondary": "#4a5568",
        "text_muted": "#718096",
        "selection": "#bee3f8",
        "hover": "#f7fafc",
        "debug_bg": "#f0fff4",
        "info_bg": "#ebf8ff",
        "warn_bg": "#fffaf0",
        "error_bg": "#fca5a5",
    }

    @classmethod
    def get_custom_font(cls, config: ConfigManager):
        """Get custom font configuration."""
        family = config.get("APPEARANCE", "font_family", "Consolas")
        size = int(config.get("APPEARANCE", "font_size", "10"))

        try:
            return font.Font(family=family, size=size)
        except:
            fallback_fonts = ["Consolas", "Monaco", "Courier New", "monospace"]
            for fallback in fallback_fonts:
                try:
                    return font.Font(family=fallback, size=size)
                except:
                    continue
            return font.Font(size=size)

    @classmethod
    def configure_ttk(cls, root, config: ConfigManager):
        """Configure ttk styles for bright colorful look."""
        style = ttk.Style()
        style.theme_use("clam")

        colors = cls.BRIGHT_COLORS
        root.configure(bg=colors["bg_primary"])
        custom_font = cls.get_custom_font(config)

        # Treeview
        style.configure(
            "Custom.Treeview",
            background=colors["bg_secondary"],
            foreground=colors["text_primary"],
            fieldbackground=colors["bg_secondary"],
            borderwidth=1,
            relief="solid",
            font=custom_font,
            rowheight=int(config.get("APPEARANCE", "table_row_height", "28")),
        )

        style.configure(
            "Custom.Treeview.Heading",
            background=colors["accent"],
            foreground="white",
            borderwidth=1,
            relief="solid",
            font=(custom_font.cget("family"), custom_font.cget("size"), "bold"),
        )

        style.map(
            "Custom.Treeview",
            background=[("selected", colors["accent"]), ("active", colors["hover"])],
            foreground=[("selected", "white")],
        )

        # Buttons
        style.configure(
            "Custom.TButton",
            background=colors["accent"],
            foreground="white",
            borderwidth=0,
            relief="flat",
            padding=(15, 10),
            font=custom_font,
        )

        style.map("Custom.TButton", background=[("active", colors["accent_hover"])])

        style.configure(
            "Secondary.TButton",
            background=colors["accent_secondary"],
            foreground="white",
            borderwidth=0,
            relief="flat",
            padding=(15, 10),
            font=custom_font,
        )

        style.map("Secondary.TButton", background=[("active", "#805ad5")])

        style.configure(
            "Success.TButton",
            background=colors["success"],
            foreground="white",
            borderwidth=0,
            relief="flat",
            padding=(15, 10),
            font=custom_font,
        )

        # Entry fields
        style.configure(
            "Custom.TEntry",
            fieldbackground=colors["bg_quaternary"],
            foreground=colors["text_primary"],
            borderwidth=2,
            relief="solid",
            insertcolor=colors["text_primary"],
            font=custom_font,
            padding=(8, 6),
        )

        style.map(
            "Custom.TEntry",
            focuscolor=[("focus", colors["accent"])],
            bordercolor=[("focus", colors["accent"])],
        )

        style.configure(
            "Large.TEntry",
            fieldbackground=colors["bg_quaternary"],
            foreground=colors["text_primary"],
            borderwidth=2,
            relief="solid",
            insertcolor=colors["text_primary"],
            font=(custom_font.cget("family"), custom_font.cget("size") + 2),
            padding=(12, 8),
        )

        # Combobox
        style.configure(
            "Custom.TCombobox",
            fieldbackground=colors["bg_quaternary"],
            foreground=colors["text_primary"],
            background=colors["bg_quaternary"],
            selectbackground=colors["accent"],
            selectforeground="white",
            borderwidth=2,
            relief="solid",
            font=custom_font,
            padding=(8, 6),
        )

        style.configure(
            "Large.TCombobox",
            fieldbackground=colors["bg_quaternary"],
            foreground=colors["text_primary"],
            background=colors["bg_quaternary"],
            selectbackground=colors["accent"],
            selectforeground="white",
            borderwidth=2,
            relief="solid",
            font=(custom_font.cget("family"), custom_font.cget("size") + 1),
            padding=(12, 8),
        )

        # Frames
        style.configure("Custom.TFrame", background=colors["bg_primary"], borderwidth=0)
        style.configure(
            "Card.TFrame",
            background=colors["bg_secondary"],
            borderwidth=1,
            relief="solid",
        )

        # LabelFrames
        style.configure(
            "Custom.TLabelframe",
            background=colors["bg_primary"],
            foreground=colors["accent"],
            borderwidth=2,
            relief="solid",
        )

        style.configure(
            "Custom.TLabelframe.Label",
            background=colors["bg_primary"],
            foreground=colors["accent"],
            font=(custom_font.cget("family"), custom_font.cget("size") + 1, "bold"),
        )

        # Scrollbars
        style.configure(
            "Custom.Vertical.TScrollbar",
            background=colors["bg_tertiary"],
            troughcolor=colors["bg_secondary"],
            borderwidth=1,
            arrowcolor=colors["text_secondary"],
        )


class LogViewerApp:
    """Enhanced main application class for the Log Viewer GUI."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.config = ConfigManager()
        self.setup_window()
        ModernStyle.configure_ttk(self.root, self.config)

        self.current_db = None
        self.log_entries = []
        self.filtered_entries = []
        self.databases = {}

        self.setup_gui()
        self.load_databases()

        if self.config.get("FILTERS", "remember_last_filters") == "true":
            self.load_saved_filters()

        self.search_entry.focus()
        self.setup_auto_refresh()
        self._setup_keyboard_shortcuts()
        self._auto_refresh_active = False

    def setup_window(self):
        """Configure main window properties."""
        self.root.title("KioskReportSystem - Log Viewer")

        width = int(self.config.get("APPEARANCE", "window_width", "1600"))
        height = int(self.config.get("APPEARANCE", "window_height", "900"))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(1200, 700)

        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

    def setup_gui(self):
        """Setup the enhanced GUI components."""
        main_frame = ttk.Frame(self.root, style="Custom.TFrame")
        main_frame.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        main_frame.grid_rowconfigure(3, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)

        self.setup_top_section(main_frame)
        self.setup_filter_section(main_frame)
        self.setup_stats_badges(main_frame)
        self.setup_log_display(main_frame)
        self.setup_status_bar(main_frame)

    def setup_top_section(self, parent):
        """Setup enhanced database selection and main controls."""
        top_frame = ttk.LabelFrame(
            parent, text="📁 Database Selection", style="Custom.TLabelframe"
        )
        top_frame.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        top_frame.grid_columnconfigure(1, weight=1)

        db_frame = ttk.Frame(top_frame, style="Custom.TFrame")
        db_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=16)
        db_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(
            db_frame,
            text="Database:",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        self.db_var = tk.StringVar()
        self.db_combo = ttk.Combobox(
            db_frame,
            textvariable=self.db_var,
            style="Large.TCombobox",
            state="readonly",
        )
        self.db_combo.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        self.db_combo.bind("<<ComboboxSelected>>", self.on_database_selected)

        btn_frame = ttk.Frame(db_frame, style="Custom.TFrame")
        btn_frame.grid(row=0, column=2, sticky="e")

        ttk.Button(
            btn_frame,
            text="🔄 Refresh",
            command=self.load_databases,
            style="Secondary.TButton",
        ).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(
            btn_frame,
            text="📁 Browse...",
            command=self.browse_database,
            style="Secondary.TButton",
        ).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(
            btn_frame,
            text="💾 Export",
            command=self.export_logs,
            style="Success.TButton",
        ).grid(row=0, column=2, padx=(0, 8))

        self._auto_refresh_btn = ttk.Button(
            btn_frame,
            text="Auto-Refresh: OFF",
            command=self._toggle_auto_refresh,
            style="Custom.TButton",
        )
        self._auto_refresh_btn.grid(row=0, column=3, padx=(0, 8))

        ttk.Button(
            btn_frame,
            text="Jump to Latest",
            command=self._jump_to_latest,
            style="Custom.TButton",
        ).grid(row=0, column=4)

    def setup_filter_section(self, parent):
        """Setup enhanced filtering controls with better organization."""
        filter_frame = ttk.LabelFrame(
            parent, text="🔍 Filters & Search", style="Custom.TLabelframe"
        )
        filter_frame.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        filter_frame.grid_columnconfigure(0, weight=1)

        container = ttk.Frame(filter_frame, style="Custom.TFrame")
        container.grid(row=0, column=0, sticky="ew", padx=16, pady=16)
        container.grid_columnconfigure(1, weight=1)

        # Search row
        search_frame = ttk.Frame(container, style="Card.TFrame")
        search_frame.grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12), padx=4
        )
        search_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(
            search_frame,
            text="🔍",
            background=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            foreground=ModernStyle.BRIGHT_COLORS["accent"],
        ).grid(row=0, column=0, padx=(12, 8), pady=12)

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(
            search_frame,
            textvariable=self.search_var,
            style="Custom.TEntry",
            font=("", 12),
        )
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=12)
        self.search_entry.insert(0, "Search in messages and modules...")
        self.search_entry.bind("<FocusIn>", self.on_search_focus_in)
        self.search_entry.bind("<FocusOut>", self.on_search_focus_out)
        self.search_var.trace("w", self.on_filter_changed)

        # Filter controls row
        filters_row = ttk.Frame(container, style="Custom.TFrame")
        filters_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        # Level filter
        level_frame = ttk.Frame(filters_row, style="Custom.TFrame")
        level_frame.grid(row=0, column=0, sticky="w", padx=(0, 24))

        ttk.Label(
            level_frame,
            text="Level:",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.level_var = tk.StringVar()
        level_combo = ttk.Combobox(
            level_frame,
            textvariable=self.level_var,
            style="Large.TCombobox",
            values=["All", "DEBUG", "INFO", "WARN", "ERROR"],
            state="readonly",
            width=14,
        )
        level_combo.set("All")
        level_combo.grid(row=1, column=0, sticky="w")
        level_combo.bind("<<ComboboxSelected>>", self.on_filter_changed)

        # Module filter
        module_frame = ttk.Frame(filters_row, style="Custom.TFrame")
        module_frame.grid(row=0, column=1, sticky="w", padx=(0, 24))

        ttk.Label(
            module_frame,
            text="Module:",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.module_var = tk.StringVar()
        self.module_combo = ttk.Combobox(
            module_frame,
            textvariable=self.module_var,
            style="Large.TCombobox",
            state="readonly",
            width=17,
        )
        self.module_combo.grid(row=1, column=0, sticky="w")
        self.module_combo.bind("<<ComboboxSelected>>", self.on_filter_changed)

        # Date filters
        date_frame = ttk.Frame(filters_row, style="Custom.TFrame")
        date_frame.grid(row=0, column=2, sticky="w", padx=(0, 24))

        ttk.Label(
            date_frame,
            text="Date Range:",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        date_inputs = ttk.Frame(date_frame, style="Custom.TFrame")
        date_inputs.grid(row=1, column=0, columnspan=2, sticky="w")

        self.date_from_var = tk.StringVar()
        self.date_from_entry = ttk.Entry(
            date_inputs, textvariable=self.date_from_var, style="Large.TEntry", width=14
        )
        self.date_from_entry.grid(row=0, column=0, padx=(0, 6))
        self.date_from_entry.insert(0, "YYYY-MM-DD")
        self.date_from_entry.bind(
            "<FocusIn>", lambda e: self.clear_placeholder(e, "YYYY-MM-DD")
        )
        self.date_from_var.trace("w", self.on_filter_changed)

        ttk.Label(
            date_inputs,
            text="to",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_muted"],
        ).grid(row=0, column=1, padx=6)

        self.date_to_var = tk.StringVar()
        self.date_to_entry = ttk.Entry(
            date_inputs, textvariable=self.date_to_var, style="Large.TEntry", width=14
        )
        self.date_to_entry.grid(row=0, column=2, padx=(6, 0))
        self.date_to_entry.insert(0, "YYYY-MM-DD")
        self.date_to_entry.bind(
            "<FocusIn>", lambda e: self.clear_placeholder(e, "YYYY-MM-DD")
        )
        self.date_to_var.trace("w", self.on_filter_changed)

        # Quick action buttons
        actions_frame = ttk.Frame(filters_row, style="Custom.TFrame")
        actions_frame.grid(row=0, column=3, sticky="e")

        ttk.Label(
            actions_frame,
            text="Quick Filters:",
            background=ModernStyle.BRIGHT_COLORS["bg_primary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))

        actions_buttons = ttk.Frame(actions_frame, style="Custom.TFrame")
        actions_buttons.grid(row=1, column=0, columnspan=3, sticky="e")

        ttk.Button(
            actions_buttons,
            text="Today",
            command=self.set_today,
            style="Secondary.TButton",
        ).grid(row=0, column=0, padx=(0, 4))
        ttk.Button(
            actions_buttons,
            text="Last 7d",
            command=self.set_last_week,
            style="Secondary.TButton",
        ).grid(row=0, column=1, padx=(0, 4))
        ttk.Button(
            actions_buttons,
            text="🗑️ Clear",
            command=self.clear_filters,
            style="Secondary.TButton",
        ).grid(row=0, column=2)

    def setup_stats_badges(self, parent):
        """Setup level statistics badges."""
        self._stats_frame = ttk.Frame(parent, style="Custom.TFrame")
        self._stats_frame.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        self._badge_labels = {}
        badge_configs = [
            ("DEBUG", "#a0aec0", "#2d3748"),
            ("INFO", "#4299e1", "white"),
            ("WARN", "#ed8936", "white"),
            ("ERROR", "#e53e3e", "white"),
        ]
        for i, (level, bg, fg) in enumerate(badge_configs):
            lbl = tk.Label(
                self._stats_frame,
                text=f" {level}: 0 ",
                bg=bg,
                fg=fg,
                font=("Consolas", 10, "bold"),
                padx=10,
                pady=4,
            )
            lbl.grid(row=0, column=i, padx=(0, 8), pady=4)
            self._badge_labels[level] = lbl

    def _update_stats_badges(self, entries):
        """Update the stats badges with current counts."""
        counts = {"DEBUG": 0, "INFO": 0, "WARN": 0, "ERROR": 0}
        for entry in entries:
            level = entry.get("level", "")
            if level in counts:
                counts[level] += 1
        for level, lbl in self._badge_labels.items():
            lbl.configure(text=f" {level}: {counts[level]} ")

    def setup_log_display(self, parent):
        """Setup the enhanced log display area with better readability."""
        log_frame = ttk.LabelFrame(
            parent, text="Log Entries", style="Custom.TLabelframe"
        )
        log_frame.grid(row=3, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)

        tree_container = ttk.Frame(log_frame, style="Custom.TFrame")
        tree_container.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)

        columns = ("ID", "Timestamp", "Level", "Module", "Message")
        self.log_tree = ttk.Treeview(
            tree_container, columns=columns, show="headings", style="Custom.Treeview"
        )

        self.log_tree.heading("ID", text="ID")
        self.log_tree.heading("Timestamp", text="📅 Timestamp")
        self.log_tree.heading("Level", text="🎯 Level")
        self.log_tree.heading("Module", text="📦 Module")
        self.log_tree.heading("Message", text="💬 Message")

        self.log_tree.column("ID", width=70, minwidth=50, anchor="center")
        self.log_tree.column("Timestamp", width=180, minwidth=150, anchor="w")
        self.log_tree.column("Level", width=80, minwidth=70, anchor="center")
        self.log_tree.column("Module", width=120, minwidth=80, anchor="w")
        self.log_tree.column("Message", width=800, minwidth=400, anchor="w")

        v_scrollbar = ttk.Scrollbar(
            tree_container,
            orient="vertical",
            command=self.log_tree.yview,
            style="Custom.Vertical.TScrollbar",
        )
        h_scrollbar = ttk.Scrollbar(
            tree_container,
            orient="horizontal",
            command=self.log_tree.xview,
            style="Custom.Horizontal.TScrollbar",
        )

        self.log_tree.configure(
            yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set
        )

        self.log_tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")

        self.log_tree.bind("<Double-1>", self.show_log_details)
        self.log_tree.bind("<Button-3>", self.show_context_menu)

        # Configure colors
        colors = ModernStyle.BRIGHT_COLORS
        self.log_tree.tag_configure(
            "DEBUG", foreground=colors["text_muted"], background=colors["debug_bg"]
        )
        self.log_tree.tag_configure(
            "INFO", foreground=colors["text_primary"], background=colors["info_bg"]
        )
        self.log_tree.tag_configure(
            "WARN", foreground=colors["warning"], background=colors["warn_bg"]
        )
        self.log_tree.tag_configure(
            "ERROR", foreground=colors["error"], background=colors["error_bg"]
        )
        self.log_tree.tag_configure("evenrow", background=colors["bg_secondary"])
        self.log_tree.tag_configure("oddrow", background=colors["bg_tertiary"])

    def setup_status_bar(self, parent):
        """Setup enhanced status bar with more information."""
        status_frame = ttk.Frame(parent, style="Card.TFrame")
        status_frame.grid(row=4, column=0, sticky="ew", pady=(16, 0))
        status_frame.grid_columnconfigure(1, weight=1)

        left_frame = ttk.Frame(status_frame, style="Custom.TFrame")
        left_frame.grid(row=0, column=0, sticky="w", padx=12, pady=8)

        self.status_var = tk.StringVar()
        self.status_var.set("🟢 Ready")
        ttk.Label(
            left_frame,
            textvariable=self.status_var,
            background=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_primary"],
        ).pack(side="left")

        right_frame = ttk.Frame(status_frame, style="Custom.TFrame")
        right_frame.grid(row=0, column=2, sticky="e", padx=12, pady=8)

        self.stats_var = tk.StringVar()
        self.stats_var.set("No entries")
        ttk.Label(
            right_frame,
            textvariable=self.stats_var,
            background=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            foreground=ModernStyle.BRIGHT_COLORS["text_secondary"],
        ).pack(side="right")

    def on_search_focus_in(self, event):
        if self.search_entry.get() == "Search in messages and modules...":
            self.search_entry.delete(0, "end")
            self.search_entry.configure(
                foreground=ModernStyle.BRIGHT_COLORS["text_primary"]
            )

    def on_search_focus_out(self, event):
        if not self.search_entry.get():
            self.search_entry.insert(0, "Search in messages and modules...")
            self.search_entry.configure(
                foreground=ModernStyle.BRIGHT_COLORS["text_muted"]
            )

    def clear_placeholder(self, event, placeholder):
        entry = event.widget
        if entry.get() == placeholder:
            entry.delete(0, "end")

    def show_context_menu(self, event):
        selection = self.log_tree.selection()
        if not selection:
            return

        context_menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            fg=ModernStyle.BRIGHT_COLORS["text_primary"],
            activebackground=ModernStyle.BRIGHT_COLORS["accent"],
            activeforeground="white",
            selectcolor=ModernStyle.BRIGHT_COLORS["accent"],
        )

        context_menu.add_command(
            label="Copy Message", command=self.copy_selected_message
        )
        context_menu.add_command(
            label="Copy Full Row", command=self._copy_full_row
        )
        context_menu.add_command(
            label="View Details", command=lambda: self.show_log_details(event)
        )
        context_menu.add_separator()
        context_menu.add_command(
            label="Filter by Level", command=self.filter_by_selected_level
        )
        context_menu.add_command(
            label="Filter by Module", command=self.filter_by_selected_module
        )

        try:
            context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            context_menu.grab_release()

    def copy_selected_message(self):
        selection = self.log_tree.selection()
        if selection:
            item = self.log_tree.item(selection[0])
            if item["values"]:
                message = item["values"][4]
                self.root.clipboard_clear()
                self.root.clipboard_append(message)
                self.status_var.set("📋 Message copied to clipboard")

    def _copy_full_row(self):
        selection = self.log_tree.selection()
        if selection:
            item = self.log_tree.item(selection[0])
            if item["values"]:
                v = item["values"]
                row_text = f"[{v[1]}] [{v[2]}] {v[3]}: {v[4]}"
                self.root.clipboard_clear()
                self.root.clipboard_append(row_text)
                self.status_var.set("Full row copied to clipboard")

    def filter_by_selected_level(self):
        selection = self.log_tree.selection()
        if selection:
            item = self.log_tree.item(selection[0])
            if item["values"]:
                level = item["values"][2]
                self.level_var.set(level)
                self.on_filter_changed()

    def filter_by_selected_module(self):
        selection = self.log_tree.selection()
        if selection:
            item = self.log_tree.item(selection[0])
            if item["values"]:
                module = item["values"][3]
                self.module_var.set(module)
                self.on_filter_changed()

    def _setup_keyboard_shortcuts(self):
        """Setup keyboard shortcuts."""
        self.root.bind("<Control-f>", lambda e: self.search_entry.focus())
        self.root.bind("<F5>", lambda e: self.load_log_entries())
        self.root.bind("<Escape>", lambda e: self.clear_filters())
        self.root.bind("<Control-e>", lambda e: self.export_logs())
        self.root.bind("<End>", lambda e: self._jump_to_latest())

    def _jump_to_latest(self):
        """Scroll to the latest (first) entry in the tree."""
        children = self.log_tree.get_children()
        if children:
            self.log_tree.selection_set(children[0])
            self.log_tree.see(children[0])

    def _toggle_auto_refresh(self):
        """Toggle auto-refresh on/off."""
        self._auto_refresh_active = not self._auto_refresh_active
        if self._auto_refresh_active:
            self._auto_refresh_btn.configure(text="Auto-Refresh: ON")
            self._do_auto_refresh()
            self.status_var.set("Auto-refresh enabled (5s)")
        else:
            self._auto_refresh_btn.configure(text="Auto-Refresh: OFF")
            self.status_var.set("Auto-refresh disabled")

    def _do_auto_refresh(self):
        """Perform auto-refresh cycle."""
        if self._auto_refresh_active and self.current_db:
            self.load_log_entries()
            self.root.after(5000, self._do_auto_refresh)

    def setup_auto_refresh(self):
        interval = int(self.config.get("FILTERS", "auto_refresh_interval", "0"))
        if interval > 0:
            self.root.after(interval * 1000, self.auto_refresh)

    def auto_refresh(self):
        if self.current_db:
            self.load_log_entries()
        interval = int(self.config.get("FILTERS", "auto_refresh_interval", "0"))
        if interval > 0:
            self.root.after(interval * 1000, self.auto_refresh)

    def load_saved_filters(self):
        pass

    def save_filters(self):
        if self.config.get("FILTERS", "remember_last_filters") == "true":
            self.config.set("FILTERS", "last_search", self.search_var.get())
            self.config.set("FILTERS", "last_level", self.level_var.get())
            self.config.set("FILTERS", "last_module", self.module_var.get())

    def load_databases(self):
        try:
            default_dir = self.config.get("PATHS", "default_logs_directory", "../logs")
            logs_dir = Path(default_dir)

            current_dir = Path(__file__).parent
            project_root = current_dir.parent.parent
            search_paths = [
                logs_dir,
                project_root / "data" / "logs",
                current_dir / "logs",
                current_dir / "../logs",
                current_dir / "../../data/logs",
            ]

            self.databases = {}
            total_found = 0

            for search_path in search_paths:
                if not search_path.exists():
                    continue

                for db_file in search_path.glob("*.db"):
                    if db_file.is_file():
                        size = db_file.stat().st_size / 1024 / 1024
                        modified = datetime.fromtimestamp(db_file.stat().st_mtime)
                        display_name = f"📊 {db_file.name} ({size:.1f}MB) - {modified.strftime('%Y-%m-%d %H:%M')}"
                        self.databases[display_name] = str(db_file)
                        total_found += 1

                archive_dir = search_path / "archive"
                if archive_dir.exists():
                    for zip_file in archive_dir.glob("*.zip"):
                        if zip_file.is_file():
                            size = zip_file.stat().st_size / 1024 / 1024
                            modified = datetime.fromtimestamp(zip_file.stat().st_mtime)
                            display_name = f"📦 [ARCHIVE] {zip_file.name} ({size:.1f}MB) - {modified.strftime('%Y-%m-%d %H:%M')}"
                            self.databases[display_name] = str(zip_file)
                            total_found += 1

                if self.config.get("PATHS", "auto_scan_subdirectories") == "true":
                    for subdir in search_path.iterdir():
                        if subdir.is_dir() and subdir.name not in ["archive"]:
                            for db_file in subdir.glob("*.db"):
                                if db_file.is_file():
                                    size = db_file.stat().st_size / 1024 / 1024
                                    modified = datetime.fromtimestamp(
                                        db_file.stat().st_mtime
                                    )
                                    rel_path = db_file.relative_to(search_path)
                                    display_name = f"📁 {rel_path} ({size:.1f}MB) - {modified.strftime('%Y-%m-%d %H:%M')}"
                                    self.databases[display_name] = str(db_file)
                                    total_found += 1

            db_names = sorted(self.databases.keys(), reverse=True)
            self.db_combo["values"] = db_names

            if db_names:
                self.db_combo.set(db_names[0])
                self.on_database_selected(None)
                self.status_var.set(f"🔍 Found {total_found} databases")
            else:
                self.status_var.set("❌ No databases found - check configuration")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load databases: {str(e)}")
            self.status_var.set("❌ Error loading databases")

    def browse_database(self):
        filetypes = [
            ("Database files", "*.db *.zip"),
            ("SQLite databases", "*.db"),
            ("ZIP archives", "*.zip"),
            ("All files", "*.*"),
        ]

        filename = filedialog.askopenfilename(
            title="Select Database File",
            filetypes=filetypes,
            initialdir=self.config.get("PATHS", "default_logs_directory", "../logs"),
        )

        if filename:
            path = Path(filename)
            size = path.stat().st_size / 1024 / 1024
            modified = datetime.fromtimestamp(path.stat().st_mtime)
            display_name = (
                f"📂 {path.name} ({size:.1f}MB) - {modified.strftime('%Y-%m-%d %H:%M')}"
            )

            self.databases[display_name] = filename

            db_names = list(self.databases.keys())
            self.db_combo["values"] = db_names
            self.db_combo.set(display_name)
            self.on_database_selected(None)

    def on_database_selected(self, event):
        selected = self.db_var.get()
        if not selected or selected not in self.databases:
            return

        self.current_db = self.databases[selected]
        self.status_var.set("📊 Loading database...")
        self.root.update()
        self.load_log_entries()

    def load_log_entries(self):
        if not self.current_db:
            return

        try:
            self.status_var.set("📊 Loading log entries...")
            self.root.update()

            limit = int(self.config.get("FILTERS", "default_limit", "1000"))

            with LogDatabase(self.current_db) as db:
                cursor = db.conn.execute(
                    f"""
                    SELECT id, timestamp, level, module, message, created_at
                    FROM logs 
                    ORDER BY id DESC 
                    LIMIT {limit}
                """
                )

                self.log_entries = [dict(row) for row in cursor.fetchall()]

                cursor = db.conn.execute(
                    "SELECT DISTINCT module FROM logs ORDER BY module"
                )
                modules = [row[0] for row in cursor.fetchall()]
                self.module_combo["values"] = ["All"] + modules
                if self.module_var.get() == "":
                    self.module_var.set("All")

                cursor = db.conn.execute("SELECT COUNT(*) FROM logs")
                total_count = cursor.fetchone()[0]

                cursor = db.conn.execute(
                    """
                    SELECT level, COUNT(*) 
                    FROM logs 
                    GROUP BY level 
                    ORDER BY level
                """
                )
                level_stats = dict(cursor.fetchall())

            self.apply_filters()

            stats_text = f"📊 {len(self.log_entries)} loaded of {total_count} total"
            if level_stats:
                level_summary = " | ".join(
                    [f"{k}: {v}" for k, v in level_stats.items()]
                )
                stats_text += f" | {level_summary}"

            self.status_var.set("✅ Database loaded successfully")
            self.stats_var.set(stats_text)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load log entries: {str(e)}")
            self.status_var.set("❌ Error loading entries")
            self.stats_var.set("Error")

    def apply_filters(self):
        if not self.log_entries:
            self.display_entries([])
            return

        self.status_var.set("🔄 Applying filters...")
        self.root.update()

        filtered = self.log_entries[:]

        search_text = self.search_var.get().lower()
        if search_text and search_text != "search in messages and modules...":
            filtered = [
                entry
                for entry in filtered
                if search_text in entry["message"].lower()
                or search_text in entry["module"].lower()
            ]

        level_filter = self.level_var.get()
        if level_filter and level_filter != "All":
            filtered = [entry for entry in filtered if entry["level"] == level_filter]

        module_filter = self.module_var.get()
        if module_filter and module_filter != "All":
            filtered = [entry for entry in filtered if entry["module"] == module_filter]

        date_from = self.date_from_var.get()
        date_to = self.date_to_var.get()

        if date_from and date_from != "YYYY-MM-DD":
            try:
                from_date = datetime.strptime(date_from, "%Y-%m-%d")
                filtered = [
                    entry
                    for entry in filtered
                    if datetime.strptime(entry["timestamp"][:10], "%Y-%m-%d")
                    >= from_date
                ]
            except ValueError:
                pass

        if date_to and date_to != "YYYY-MM-DD":
            try:
                to_date = datetime.strptime(date_to, "%Y-%m-%d")
                filtered = [
                    entry
                    for entry in filtered
                    if datetime.strptime(entry["timestamp"][:10], "%Y-%m-%d") <= to_date
                ]
            except ValueError:
                pass

        self.filtered_entries = filtered
        self.display_entries(filtered)
        self._update_stats_badges(filtered)
        self.save_filters()

    def display_entries(self, entries: List[Dict]):
        for item in self.log_tree.get_children():
            self.log_tree.delete(item)

        if not entries:
            self.stats_var.set("No entries match current filters")
            self.status_var.set("🔍 No results")
            return

        for i, entry in enumerate(entries):
            level = entry["level"]

            try:
                timestamp = datetime.strptime(
                    entry["timestamp"], "%Y-%m-%d %H:%M:%S.%f"
                )
                formatted_time = timestamp.strftime("%Y-%m-%d %H:%M:%S")
            except:
                formatted_time = entry["timestamp"]

            message = entry["message"]
            if len(message) > 200:
                message = message[:197] + "..."

            tags = [level]
            if i % 2 == 0:
                tags.append("evenrow")
            else:
                tags.append("oddrow")

            self.log_tree.insert(
                "",
                "end",
                values=(entry["id"], formatted_time, level, entry["module"], message),
                tags=tags,
            )

        level_counts = {}
        for entry in entries:
            level = entry["level"]
            level_counts[level] = level_counts.get(level, 0) + 1

        stats_parts = [f"📊 {len(entries)} entries"]
        if level_counts:
            level_summary = " | ".join(
                [f"{k}: {v}" for k, v in sorted(level_counts.items())]
            )
            stats_parts.append(level_summary)

        self.stats_var.set(" | ".join(stats_parts))
        self.status_var.set("✅ Filters applied")

    def on_filter_changed(self, *args):
        if hasattr(self, "_filter_timer"):
            self.root.after_cancel(self._filter_timer)
        self._filter_timer = self.root.after(300, self.apply_filters)

    def set_today(self):
        today = datetime.now().strftime("%Y-%m-%d")
        self.date_from_var.set(today)
        self.date_to_var.set(today)

    def set_last_week(self):
        today = datetime.now()
        week_ago = today - timedelta(days=7)
        self.date_from_var.set(week_ago.strftime("%Y-%m-%d"))
        self.date_to_var.set(today.strftime("%Y-%m-%d"))

    def clear_filters(self):
        self.search_var.set("")
        self.search_entry.delete(0, "end")
        self.search_entry.insert(0, "Search in messages and modules...")
        self.search_entry.configure(foreground=ModernStyle.BRIGHT_COLORS["text_muted"])
        self.level_var.set("All")
        self.module_var.set("All")
        self.date_from_var.set("")
        self.date_from_entry.delete(0, "end")
        self.date_from_entry.insert(0, "YYYY-MM-DD")
        self.date_to_var.set("")
        self.date_to_entry.delete(0, "end")
        self.date_to_entry.insert(0, "YYYY-MM-DD")

    def show_log_details(self, event):
        selection = self.log_tree.selection()
        if not selection:
            return

        item = self.log_tree.item(selection[0])
        values = item["values"]

        if not values:
            return

        entry_id = values[0]
        full_entry = next(
            (entry for entry in self.filtered_entries if entry["id"] == entry_id), None
        )

        if not full_entry:
            return

        detail_window = tk.Toplevel(self.root)
        detail_window.title(f"Log Entry Details - ID {entry_id}")
        detail_window.geometry("900x700")
        detail_window.configure(bg=ModernStyle.BRIGHT_COLORS["bg_primary"])

        detail_window.transient(self.root)
        detail_window.grab_set()

        detail_window.update_idletasks()
        x = (detail_window.winfo_screenwidth() // 2) - (
            detail_window.winfo_width() // 2
        )
        y = (detail_window.winfo_screenheight() // 2) - (
            detail_window.winfo_height() // 2
        )
        detail_window.geometry(f"+{x}+{y}")

        main_container = ttk.Frame(detail_window, style="Custom.TFrame")
        main_container.pack(fill="both", expand=True, padx=20, pady=20)
        main_container.grid_rowconfigure(1, weight=1)
        main_container.grid_columnconfigure(0, weight=1)

        header_frame = ttk.Frame(main_container, style="Card.TFrame")
        header_frame.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header_frame.grid_columnconfigure(1, weight=1)

        level = full_entry["level"]
        level_colors = {
            "DEBUG": ModernStyle.BRIGHT_COLORS["text_muted"],
            "INFO": ModernStyle.BRIGHT_COLORS["info"],
            "WARN": ModernStyle.BRIGHT_COLORS["warning"],
            "ERROR": ModernStyle.BRIGHT_COLORS["error"],
        }

        level_label = tk.Label(
            header_frame,
            text=f"● {level}",
            fg=level_colors.get(level, ModernStyle.BRIGHT_COLORS["text_primary"]),
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 14, "bold"),
        )
        level_label.grid(row=0, column=0, sticky="w", padx=16, pady=12)

        id_time_label = tk.Label(
            header_frame,
            text=f"ID: {full_entry['id']} | {full_entry['timestamp']}",
            fg=ModernStyle.BRIGHT_COLORS["text_secondary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10),
        )
        id_time_label.grid(row=0, column=1, sticky="e", padx=16, pady=12)

        details_frame = ttk.Frame(main_container, style="Card.TFrame")
        details_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 16))
        details_frame.grid_rowconfigure(2, weight=1)
        details_frame.grid_columnconfigure(1, weight=1)

        tk.Label(
            details_frame,
            text="Module:",
            fg=ModernStyle.BRIGHT_COLORS["text_secondary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10, "bold"),
        ).grid(row=0, column=0, sticky="nw", padx=16, pady=(16, 8))

        tk.Label(
            details_frame,
            text=full_entry["module"],
            fg=ModernStyle.BRIGHT_COLORS["text_primary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10),
        ).grid(row=0, column=1, sticky="nw", padx=(0, 16), pady=(16, 8))

        tk.Label(
            details_frame,
            text="Full Timestamp:",
            fg=ModernStyle.BRIGHT_COLORS["text_secondary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10, "bold"),
        ).grid(row=1, column=0, sticky="nw", padx=16, pady=8)

        tk.Label(
            details_frame,
            text=full_entry["timestamp"],
            fg=ModernStyle.BRIGHT_COLORS["text_primary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10),
        ).grid(row=1, column=1, sticky="nw", padx=(0, 16), pady=8)

        tk.Label(
            details_frame,
            text="Message:",
            fg=ModernStyle.BRIGHT_COLORS["text_secondary"],
            bg=ModernStyle.BRIGHT_COLORS["bg_secondary"],
            font=("", 10, "bold"),
        ).grid(row=2, column=0, sticky="nw", padx=16, pady=(8, 16))

        message_container = ttk.Frame(details_frame, style="Custom.TFrame")
        message_container.grid(
            row=2, column=1, sticky="nsew", padx=(0, 16), pady=(8, 16)
        )
        message_container.grid_rowconfigure(0, weight=1)
        message_container.grid_columnconfigure(0, weight=1)

        message_text = tk.Text(
            message_container,
            bg=ModernStyle.BRIGHT_COLORS["bg_quaternary"],
            fg=ModernStyle.BRIGHT_COLORS["text_primary"],
            wrap="word",
            height=15,
            font=ModernStyle.get_custom_font(self.config),
            selectbackground=ModernStyle.BRIGHT_COLORS["selection"],
            insertbackground=ModernStyle.BRIGHT_COLORS["text_primary"],
            border=2,
            relief="solid",
        )

        message_scrollbar = ttk.Scrollbar(
            message_container,
            orient="vertical",
            command=message_text.yview,
            style="Custom.Vertical.TScrollbar",
        )
        message_text.configure(yscrollcommand=message_scrollbar.set)

        message_text.grid(row=0, column=0, sticky="nsew")
        message_scrollbar.grid(row=0, column=1, sticky="ns")

        message_text.insert("1.0", full_entry["message"])
        message_text.configure(state="disabled")

        button_frame = ttk.Frame(main_container, style="Custom.TFrame")
        button_frame.grid(row=2, column=0, sticky="ew")

        ttk.Button(
            button_frame,
            text="📋 Copy Message",
            command=lambda: self.copy_message_to_clipboard(full_entry["message"]),
            style="Secondary.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            button_frame,
            text="🔍 Filter by Module",
            command=lambda: self.filter_and_close(
                detail_window, "module", full_entry["module"]
            ),
            style="Secondary.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            button_frame,
            text="🎯 Filter by Level",
            command=lambda: self.filter_and_close(
                detail_window, "level", full_entry["level"]
            ),
            style="Secondary.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            button_frame,
            text="✅ Close",
            command=detail_window.destroy,
            style="Success.TButton",
        ).pack(side="right")

    def copy_message_to_clipboard(self, message):
        self.root.clipboard_clear()
        self.root.clipboard_append(message)
        self.status_var.set("📋 Message copied to clipboard")

    def filter_and_close(self, window, filter_type, value):
        if filter_type == "module":
            self.module_var.set(value)
        elif filter_type == "level":
            self.level_var.set(value)
        window.destroy()
        self.on_filter_changed()

    def export_logs(self):
        if not self.filtered_entries:
            messagebox.showwarning("Warning", "No entries to export")
            return

        filename = filedialog.asksaveasfilename(
            title="Export Logs",
            defaultextension=".csv",
            filetypes=[
                ("CSV files", "*.csv"),
                ("JSON files", "*.json"),
                ("All files", "*.*"),
            ],
            initialdir=self.config.get("PATHS", "default_logs_directory", "../logs"),
        )

        if not filename:
            return

        try:
            if filename.endswith(".json"):
                import json

                with open(filename, "w", encoding="utf-8") as jsonfile:
                    json.dump(
                        self.filtered_entries, jsonfile, indent=2, ensure_ascii=False
                    )
            else:
                import csv

                with open(filename, "w", newline="", encoding="utf-8") as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(["ID", "Timestamp", "Level", "Module", "Message"])
                    for entry in self.filtered_entries:
                        writer.writerow(
                            [
                                entry["id"],
                                entry["timestamp"],
                                entry["level"],
                                entry["module"],
                                entry["message"],
                            ]
                        )

            messagebox.showinfo(
                "Success",
                f"Exported {len(self.filtered_entries)} entries to {filename}",
            )
            self.status_var.set(f"✅ Exported {len(self.filtered_entries)} entries")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to export logs: {str(e)}")
            self.status_var.set("❌ Export failed")


def main():
    """Main application entry point."""
    root = tk.Tk()
    app = LogViewerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()