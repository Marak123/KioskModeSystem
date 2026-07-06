"""
SystemMonitor - System monitoring and resource tracking
Maintains database compatibility with existing applications.
"""

import os
import time
import socket
import sqlite3
import zipfile
import threading
import psutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
import json

from src.utils.Logger import Logger


@dataclass
class SystemMetrics:
    """System metrics data structure."""

    timestamp: str
    cpu_percent: float
    memory_percent: float
    memory_used_mb: float
    memory_total_mb: float
    disk_read_bytes: float
    disk_write_bytes: float
    network_sent_bytes: float
    network_recv_bytes: float
    gpu_percent: float = 0.0
    gpu_memory_percent: float = 0.0
    gpu_memory_used_mb: float = 0.0


@dataclass
class ProcessInfo:
    """Process information data structure."""

    pid: int
    name: str
    cpu_percent: float
    memory_percent: float
    memory_mb: float
    disk_read_bytes: float
    disk_write_bytes: float
    network_connections: int
    status: str
    create_time: float


class SystemMonitor:
    """System monitoring with SQLite storage."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        max_db_size_mb: int = 500,
        metrics_interval: int = 10,
        process_interval: int = 60,
        disk_usage_interval: int = 300,
        keyboard_buffer_flush_interval: int = 5,
    ):
        self.hostname = socket.gethostname()
        self.logger = Logger(module="SystemMonitor")

        # Path configuration
        if db_path is None:
            try:
                from SoftwareConfiguration import GlobalSettings
                self.db_path = GlobalSettings.MONITORING_DIR
            except ImportError:
                project_dir = Path(__file__).parent.parent.parent
                self.db_path = project_dir / "data" / "monitoring"
        else:
            self.db_path = Path(db_path)

        self.archive_path = self.db_path / "archive"
        self.db_path.mkdir(parents=True, exist_ok=True)
        self.archive_path.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_path / f"{self.hostname}_monit.db"

        # Configuration
        self.max_db_size = max_db_size_mb * 1024 * 1024
        self.metrics_interval = metrics_interval
        self.process_interval = process_interval
        self.disk_usage_interval = disk_usage_interval
        self.keyboard_buffer_flush_interval = keyboard_buffer_flush_interval

        # State
        self.monitoring_active = False
        self.threads = []
        self.last_metrics = None

        # Keyboard input buffer
        self._keyboard_buffer = []
        self._keyboard_buffer_lock = threading.Lock()
        self._keyboard_current_input = ""
        self._keyboard_input_start = None
        self._keyboard_last_key_time = None
        self._keyboard_input_timeout = 2.0  # seconds of silence to flush

        # Initialize
        self._check_and_archive_database()
        self._init_database()

    def _check_and_archive_database(self):
        """Check and archive database if too large."""
        if self.db_file.exists() and self.db_file.stat().st_size > self.max_db_size:
            self._archive_database()

    def _archive_database(self):
        """Archive database to ZIP."""
        if not self.db_file.exists():
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_file = self.archive_path / f"{self.hostname}_monitoring_{timestamp}.zip"

        with zipfile.ZipFile(archive_file, "w", zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(self.db_file, f"{self.hostname}_monitoring_{timestamp}.db")

        self.db_file.unlink()
        self.logger.info(f"Database archived to: {archive_file.name}")
        self._cleanup_old_archives()

    def _cleanup_old_archives(self, keep_count: int = 10):
        """Remove old archives."""
        archives = sorted(
            [f for f in self.archive_path.glob("*.zip") if f.is_file()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for archive in archives[keep_count:]:
            archive.unlink()

    def _init_database(self):
        """Initialize database tables."""
        with sqlite3.connect(self.db_file) as conn:
            # System metrics table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS system_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    cpu_percent REAL,
                    memory_percent REAL,
                    memory_used_mb REAL,
                    memory_total_mb REAL,
                    disk_read_bytes REAL,
                    disk_write_bytes REAL,
                    network_sent_bytes REAL,
                    network_recv_bytes REAL,
                    gpu_percent REAL,
                    gpu_memory_percent REAL,
                    gpu_memory_used_mb REAL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Process table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    pid INTEGER,
                    name TEXT,
                    cpu_percent REAL,
                    memory_percent REAL,
                    memory_mb REAL,
                    disk_read_bytes REAL,
                    disk_write_bytes REAL,
                    network_connections INTEGER,
                    status TEXT,
                    create_time REAL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Keyboard inputs table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS keyboard_inputs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    input_text TEXT,
                    duration_ms INTEGER,
                    input_type TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Disk usage table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS disk_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    drive_letter TEXT,
                    total_gb REAL,
                    used_gb REAL,
                    free_gb REAL,
                    percent REAL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Process snapshots table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS process_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    process_list TEXT,
                    process_count INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Indexes
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON system_metrics(timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_process_timestamp ON processes(timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_disk_usage_timestamp ON disk_usage(timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_keyboard_timestamp ON keyboard_inputs(timestamp)"
            )
            conn.commit()

    def _collect_system_metrics(self) -> SystemMetrics:
        """Collect current system metrics."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        # Basic metrics
        cpu_percent = psutil.cpu_percent(interval=0)
        memory = psutil.virtual_memory()

        # Disk I/O
        disk_io = psutil.disk_io_counters()
        disk_read = disk_io.read_bytes if disk_io else 0
        disk_write = disk_io.write_bytes if disk_io else 0

        # Network I/O
        net_io = psutil.net_io_counters()

        return SystemMetrics(
            timestamp=timestamp,
            cpu_percent=cpu_percent,
            memory_percent=memory.percent,
            memory_used_mb=memory.used / 1024 / 1024,
            memory_total_mb=memory.total / 1024 / 1024,
            disk_read_bytes=disk_read,
            disk_write_bytes=disk_write,
            network_sent_bytes=net_io.bytes_sent,
            network_recv_bytes=net_io.bytes_recv,
        )

    def _collect_processes(self) -> List[ProcessInfo]:
        """Collect process information."""
        processes = []
        for proc in psutil.process_iter(
            [
                "pid",
                "name",
                "cpu_percent",
                "memory_info",
                "status",
                "create_time",
                "io_counters",
            ]
        ):
            try:
                info = proc.info
                memory_mb = (
                    info["memory_info"].rss / 1024 / 1024
                    if info.get("memory_info")
                    else 0
                )
                io = info.get("io_counters")

                # Count network connections separately (requires privileges)
                net_connections = 0
                try:
                    net_connections = len(proc.net_connections())
                except (psutil.AccessDenied, psutil.NoSuchProcess, AttributeError):
                    pass

                processes.append(
                    ProcessInfo(
                        pid=info["pid"],
                        name=info["name"],
                        cpu_percent=info.get("cpu_percent", 0),
                        memory_percent=proc.memory_percent(),
                        memory_mb=memory_mb,
                        disk_read_bytes=io.read_bytes if io else 0,
                        disk_write_bytes=io.write_bytes if io else 0,
                        network_connections=net_connections,
                        status=info.get("status", "unknown"),
                        create_time=info.get("create_time", 0),
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return processes

    def _save_system_metrics(self, metrics: SystemMetrics):
        """Save system metrics to database."""
        with sqlite3.connect(self.db_file) as conn:
            conn.execute(
                """
                INSERT INTO system_metrics (
                    timestamp, cpu_percent, memory_percent, memory_used_mb,
                    memory_total_mb, disk_read_bytes, disk_write_bytes,
                    network_sent_bytes, network_recv_bytes, gpu_percent,
                    gpu_memory_percent, gpu_memory_used_mb
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    metrics.timestamp,
                    metrics.cpu_percent,
                    metrics.memory_percent,
                    metrics.memory_used_mb,
                    metrics.memory_total_mb,
                    metrics.disk_read_bytes,
                    metrics.disk_write_bytes,
                    metrics.network_sent_bytes,
                    metrics.network_recv_bytes,
                    metrics.gpu_percent,
                    metrics.gpu_memory_percent,
                    metrics.gpu_memory_used_mb,
                ),
            )
            conn.commit()

    def _save_processes(self, processes: List[ProcessInfo]):
        """Save processes to database."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        significant_processes = [
            p for p in processes if p.cpu_percent > 1 or p.memory_mb > 50
        ]

        with sqlite3.connect(self.db_file) as conn:
            for proc in significant_processes:
                conn.execute(
                    """
                    INSERT INTO processes (
                        timestamp, pid, name, cpu_percent, memory_percent,
                        memory_mb, disk_read_bytes, disk_write_bytes,
                        network_connections, status, create_time
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        timestamp,
                        proc.pid,
                        proc.name,
                        proc.cpu_percent,
                        proc.memory_percent,
                        proc.memory_mb,
                        proc.disk_read_bytes,
                        proc.disk_write_bytes,
                        proc.network_connections,
                        proc.status,
                        proc.create_time,
                    ),
                )

            # Process snapshot
            process_names = [p.name for p in processes]
            conn.execute(
                """
                INSERT INTO process_snapshots (timestamp, process_list, process_count)
                VALUES (?, ?, ?)
            """,
                (timestamp, json.dumps(process_names), len(processes)),
            )

            conn.commit()

    # ========================================================================
    # Disk usage collection
    # ========================================================================

    def _collect_disk_usage(self):
        """Collect disk usage for all mounted partitions."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        entries = []
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                entries.append({
                    "timestamp": timestamp,
                    "drive_letter": part.device.rstrip("\\"),
                    "total_gb": round(usage.total / (1024 ** 3), 2),
                    "used_gb": round(usage.used / (1024 ** 3), 2),
                    "free_gb": round(usage.free / (1024 ** 3), 2),
                    "percent": usage.percent,
                })
            except (PermissionError, OSError):
                continue
        return entries

    def _save_disk_usage(self, entries: list):
        """Save disk usage entries to database."""
        if not entries:
            return
        with sqlite3.connect(self.db_file) as conn:
            conn.executemany(
                """INSERT INTO disk_usage (timestamp, drive_letter, total_gb, used_gb, free_gb, percent)
                   VALUES (:timestamp, :drive_letter, :total_gb, :used_gb, :free_gb, :percent)""",
                entries,
            )
            conn.commit()

    def _monitor_disk_usage(self):
        """Monitor disk usage thread."""
        while self.monitoring_active:
            try:
                entries = self._collect_disk_usage()
                self._save_disk_usage(entries)
            except Exception as e:
                self.logger.error(f"Error monitoring disk usage: {e}")
            time.sleep(self.disk_usage_interval)

    # ========================================================================
    # Keyboard input collection
    # ========================================================================

    def on_keyboard_event(self, key_char: str):
        """
        Called externally (e.g. from KeyboardManager) when a key is pressed.
        Buffers keystrokes and flushes complete inputs to database.
        """
        now = time.time()
        with self._keyboard_buffer_lock:
            if self._keyboard_input_start is None:
                self._keyboard_input_start = now

            self._keyboard_last_key_time = now
            self._keyboard_current_input += key_char

    def _flush_keyboard_buffer(self):
        """Flush current keyboard input buffer to database if idle long enough."""
        now = time.time()
        with self._keyboard_buffer_lock:
            if (
                self._keyboard_current_input
                and self._keyboard_last_key_time
                and (now - self._keyboard_last_key_time) >= self._keyboard_input_timeout
            ):
                text = self._keyboard_current_input
                start = self._keyboard_input_start
                duration_ms = int((self._keyboard_last_key_time - start) * 1000) if start else 0

                # Determine input type: scanner inputs are fast (>5 chars in <500ms)
                chars_per_sec = len(text) / max(duration_ms / 1000, 0.01) if duration_ms > 0 else 0
                input_type = "scanner" if len(text) >= 5 and chars_per_sec > 15 else "keyboard"

                self._keyboard_buffer.append({
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                    "input_text": text,
                    "duration_ms": duration_ms,
                    "input_type": input_type,
                })

                # Reset
                self._keyboard_current_input = ""
                self._keyboard_input_start = None
                self._keyboard_last_key_time = None

    def _save_keyboard_buffer(self):
        """Save buffered keyboard inputs to database."""
        with self._keyboard_buffer_lock:
            if not self._keyboard_buffer:
                return
            entries = list(self._keyboard_buffer)
            self._keyboard_buffer.clear()

        with sqlite3.connect(self.db_file) as conn:
            conn.executemany(
                """INSERT INTO keyboard_inputs (timestamp, input_text, duration_ms, input_type)
                   VALUES (:timestamp, :input_text, :duration_ms, :input_type)""",
                entries,
            )
            conn.commit()

    def _monitor_keyboard(self):
        """Monitor keyboard inputs thread - flushes buffer periodically."""
        while self.monitoring_active:
            try:
                self._flush_keyboard_buffer()
                self._save_keyboard_buffer()
            except Exception as e:
                self.logger.error(f"Error saving keyboard inputs: {e}")
            time.sleep(self.keyboard_buffer_flush_interval)

    # ========================================================================
    # Monitoring threads
    # ========================================================================

    def _monitor_system_metrics(self):
        """Monitor system metrics thread."""
        while self.monitoring_active:
            try:
                metrics = self._collect_system_metrics()
                self._save_system_metrics(metrics)
            except Exception as e:
                self.logger.error(f"Error monitoring metrics: {e}")
            time.sleep(self.metrics_interval)

    def _monitor_processes(self):
        """Monitor processes thread."""
        while self.monitoring_active:
            try:
                processes = self._collect_processes()
                self._save_processes(processes)
            except Exception as e:
                self.logger.error(f"Error monitoring processes: {e}")
            time.sleep(self.process_interval)

    def start_monitoring(self):
        """Start system monitoring."""
        if self.monitoring_active:
            self.logger.warning("Monitoring already active")
            return

        self.monitoring_active = True

        # Start threads
        metrics_thread = threading.Thread(
            target=self._monitor_system_metrics, daemon=True, name="SystemMetrics"
        )
        process_thread = threading.Thread(
            target=self._monitor_processes, daemon=True, name="Processes"
        )
        disk_thread = threading.Thread(
            target=self._monitor_disk_usage, daemon=True, name="DiskUsage"
        )
        keyboard_thread = threading.Thread(
            target=self._monitor_keyboard, daemon=True, name="KeyboardInputs"
        )

        metrics_thread.start()
        process_thread.start()
        disk_thread.start()
        keyboard_thread.start()

        self.threads.extend([metrics_thread, process_thread, disk_thread, keyboard_thread])
        self.logger.info("System monitoring started (metrics, processes, disk, keyboard)")

    def stop_monitoring(self):
        """Stop system monitoring."""
        self.monitoring_active = False
        # Final flush of keyboard buffer
        try:
            self._flush_keyboard_buffer()
            self._save_keyboard_buffer()
        except Exception:
            pass
        for thread in self.threads:
            thread.join(timeout=5)
        self.threads.clear()
        self.logger.info("System monitoring stopped")

    def get_statistics(self, hours: int = 24) -> Dict[str, Any]:
        """Get system statistics."""
        cutoff_time = datetime.now().timestamp() - (hours * 3600)
        cutoff_str = datetime.fromtimestamp(cutoff_time).strftime("%Y-%m-%d %H:%M:%S")

        stats = {}
        try:
            with sqlite3.connect(self.db_file) as conn:
                # System metrics
                cursor = conn.execute(
                    """
                    SELECT AVG(cpu_percent), MAX(cpu_percent), AVG(memory_percent), 
                           MAX(memory_percent), COUNT(*)
                    FROM system_metrics WHERE timestamp > ?
                """,
                    (cutoff_str,),
                )
                row = cursor.fetchone()
                stats["system"] = {
                    "avg_cpu": round(row[0] or 0, 2),
                    "max_cpu": round(row[1] or 0, 2),
                    "avg_memory": round(row[2] or 0, 2),
                    "max_memory": round(row[3] or 0, 2),
                    "samples": row[4] or 0,
                }

                # Top CPU processes
                cursor = conn.execute(
                    """
                    SELECT name, AVG(cpu_percent), COUNT(*)
                    FROM processes WHERE timestamp > ?
                    GROUP BY name ORDER BY AVG(cpu_percent) DESC LIMIT 10
                """,
                    (cutoff_str,),
                )
                stats["top_cpu_processes"] = [
                    {"name": row[0], "avg_cpu": round(row[1], 2), "count": row[2]}
                    for row in cursor.fetchall()
                ]
        except Exception as e:
            self.logger.error(f"Error getting statistics: {e}")

        return stats


if __name__ == "__main__":
    # Create monitor instance
    monitor = SystemMonitor()

    try:
        # Start monitoring
        monitor.start_monitoring()

        # Run for 60 seconds collecting data
        print("Collecting system metrics for 60 seconds...")
        time.sleep(60)

        # Get and print statistics
        stats = monitor.get_statistics(hours=1)

        print("\nSystem Statistics (Last Hour):")
        print(f"Average CPU Usage: {stats['system']['avg_cpu']}%")
        print(f"Maximum CPU Usage: {stats['system']['max_cpu']}%")
        print(f"Average Memory Usage: {stats['system']['avg_memory']}%")
        print(f"Maximum Memory Usage: {stats['system']['max_memory']}%")
        print(f"Number of Samples: {stats['system']['samples']}")

        print("\nTop CPU-Intensive Processes:")
        for proc in stats["top_cpu_processes"]:
            print(f"{proc['name']}: {proc['avg_cpu']}% CPU (samples: {proc['count']})")

    except KeyboardInterrupt:
        print("\nMonitoring stopped by user")
    finally:
        monitor.stop_monitoring()
