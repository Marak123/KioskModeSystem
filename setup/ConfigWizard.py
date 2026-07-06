import json
import socket
import tkinter as tk
from tkinter import ttk, messagebox, filedialog


class ConfigWizard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("KioskMode Config Wizard")
        self.geometry("800x600")

        self.hostname = socket.gethostname()

        self.config = {
            "monitors": [],
            "network": {
                "internet_check_enabled": True,
                "wifi_fallback_enabled": True,
                "wifi_ssid": ""
            },
            "schedule": {
                "restart_enabled": False,
                "restart_hour": 2,
                "restart_minute": 0
            },
            "security": {
                "max_login_attempts": 3,
                "admin_password_hash": ""
            },
            "kiosk": {
                "kill_explorer": True,
                "block_system_keys": True
            },
            "status": {
                "server_url": ""
            }
        }

        self.step = 0
        self.steps = [
            self.step_general,
            self.step_monitors,
            self.step_network,
            self.step_schedule,
            self.step_security,
            self.step_kiosk,
            self.step_export
        ]

        self.container = ttk.Frame(self)
        self.container.pack(fill="both", expand=True)

        self.nav = ttk.Frame(self)
        self.nav.pack(fill="x", side="bottom")

        ttk.Button(self.nav, text="Back", command=self.back).pack(side="left")
        ttk.Button(self.nav, text="Next", command=self.next).pack(side="right")

        self.render()

    # ---------------- NAVIGATION ----------------

    def next(self):
        if self.step < len(self.steps) - 1:
            self.step += 1
            self.render()

    def back(self):
        if self.step > 0:
            self.step -= 1
            self.render()

    def render(self):
        for w in self.container.winfo_children():
            w.destroy()
        self.steps[self.step]()

    # ---------------- STEPS ----------------

    def step_general(self):
        ttk.Label(self.container, text="General", font=("Arial", 16)).pack(pady=10)

        ttk.Label(self.container, text=f"Hostname: {self.hostname}").pack()

        ttk.Label(self.container, text="Server URL").pack()
        server = ttk.Entry(self.container)
        server.insert(0, self.config["status"]["server_url"])
        server.pack()

        def save():
            self.config["status"]["server_url"] = server.get()

        ttk.Button(self.container, text="Save", command=save).pack()

    def step_monitors(self):
        ttk.Label(self.container, text="Monitors", font=("Arial", 16)).pack(pady=10)

        frame = ttk.Frame(self.container)
        frame.pack()

        listbox = tk.Listbox(frame)
        listbox.pack(side="left")

        def refresh():
            listbox.delete(0, tk.END)
            for i, m in enumerate(self.config["monitors"]):
                listbox.insert(tk.END, f"Monitor {i} - {m.get('app_type')}")

        def add():
            self.config["monitors"].append({
                "monitor_index": len(self.config["monitors"]),
                "app_type": "Firefox",
                "report_name": "ExampleDashboard",
                "refresh_interval_minutes": 15
            })
            refresh()

        ttk.Button(frame, text="Add Monitor", command=add).pack(side="left")

        refresh()

    def step_network(self):
        ttk.Label(self.container, text="Network", font=("Arial", 16)).pack(pady=10)

        var = tk.BooleanVar(value=self.config["network"]["internet_check_enabled"])
        ttk.Checkbutton(self.container, text="Internet Check", variable=var).pack()

        def save():
            self.config["network"]["internet_check_enabled"] = var.get()

        ttk.Button(self.container, text="Save", command=save).pack()

    def step_schedule(self):
        ttk.Label(self.container, text="Schedule", font=("Arial", 16)).pack(pady=10)

        hour = ttk.Entry(self.container)
        hour.insert(0, str(self.config["schedule"]["restart_hour"]))
        hour.pack()

        def save():
            self.config["schedule"]["restart_hour"] = int(hour.get())

        ttk.Button(self.container, text="Save", command=save).pack()

    def step_security(self):
        ttk.Label(self.container, text="Security", font=("Arial", 16)).pack(pady=10)

        attempts = ttk.Entry(self.container)
        attempts.insert(0, str(self.config["security"]["max_login_attempts"]))
        attempts.pack()

        def save():
            self.config["security"]["max_login_attempts"] = int(attempts.get())

        ttk.Button(self.container, text="Save", command=save).pack()

    def step_kiosk(self):
        ttk.Label(self.container, text="Kiosk", font=("Arial", 16)).pack(pady=10)

        var = tk.BooleanVar(value=self.config["kiosk"]["kill_explorer"])
        ttk.Checkbutton(self.container, text="Kill Explorer", variable=var).pack()

        def save():
            self.config["kiosk"]["kill_explorer"] = var.get()

        ttk.Button(self.container, text="Save", command=save).pack()

    def step_export(self):
        ttk.Label(self.container, text="Export", font=("Arial", 16)).pack(pady=10)

        def export():
            path = filedialog.asksaveasfilename(defaultextension=".json")
            if path:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.config, f, indent=2)
                messagebox.showinfo("OK", "Saved config")

        ttk.Button(self.container, text="Export JSON", command=export).pack()


if __name__ == "__main__":
    app = ConfigWizard()
    app.mainloop()
