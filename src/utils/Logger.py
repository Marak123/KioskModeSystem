"""
Logger module - SQLite-based logging system
Maintains compatibility with existing applications.

Archiving strategy (OneDrive-safe):
  1. WAL checkpoint (merge .db-wal/.db-shm into .db)
  2. VACUUM INTO tempfile (consistent, compacted copy)
  3. ZIP the tempfile into archive/
  4. DELETE FROM logs + VACUUM (shrink .db to ~12KB)
  5. Never unlink() the main .db — OneDrive sees only content change

Size check includes .db + .db-wal + .db-shm combined.
"""

import os
import socket
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional
import threading


class Logger:
    """SQLite-based logger with automatic archiving."""

    def __init__(self, log_path: Optional[str] = None, module: Optional[str] = None):
        self._hostname = socket.gethostname()
        self._debug_enabled = True
        self._max_log_size = 1 * 1024 * 1024  # 1 MB (small files sync faster)
        self._max_log_files = 5
        self._default_module = module
        self._lock = threading.Lock()

        if log_path is None:
            try:
                from SoftwareConfiguration import GlobalSettings
                self._log_path = GlobalSettings.LOGS_DIR
            except ImportError:
                project_dir = Path(__file__).parent.parent.parent
                self._log_path = project_dir / "data" / "logs"
        else:
            self._log_path = Path(log_path)

        self._archive_path = self._log_path / "archive"
        self._archive_path.mkdir(parents=True, exist_ok=True)
        self._log_path.mkdir(parents=True, exist_ok=True)
        self._db_file = self._log_path / f"{self._hostname}.db"
        self._init_database()

    def _connect(self) -> sqlite3.Connection:
        """Create a new database connection with proper settings."""
        conn = sqlite3.connect(self._db_file, timeout=30)
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_database(self):
        """Initialize SQLite database."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    module TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON logs(timestamp)")
            conn.commit()

    def _get_total_db_size(self) -> int:
        """Get combined size of .db + .db-wal + .db-shm files."""
        total = 0
        for suffix in ("", "-wal", "-shm"):
            f = Path(str(self._db_file) + suffix)
            try:
                total += f.stat().st_size
            except OSError:
                pass
        return total

    def _write_log(self, message: str, level: str, module: str):
        """Write log entry to database."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        with self._lock:
            if self._get_total_db_size() > self._max_log_size:
                self._archive_database()

            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO logs (timestamp, level, module, message) VALUES (?, ?, ?, ?)",
                    (timestamp, level, module, message),
                )
                conn.commit()

    def _archive_database(self):
        """
        Archive database when it exceeds max size.

        Flow:
          1. Checkpoint WAL → merge everything into .db
          2. VACUUM INTO tempfile → consistent, compacted snapshot
          3. ZIP the tempfile into archive/
          4. DELETE FROM logs → remove all rows from main .db
          5. VACUUM → shrink .db file on disk (~12KB)
          6. Remove tempfile
          7. Cleanup old archives beyond max_log_files
        """
        if not self._db_file.exists():
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        temp_copy = self._log_path / f"{self._hostname}_{ts}_tmp.db"
        archive_file = self._archive_path / f"{self._hostname}_{ts}.zip"

        conn = None
        try:
            conn = self._connect()

            # 1. Merge WAL/SHM into main .db and truncate WAL file
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

            # 2. Create a compacted, consistent copy for archiving
            conn.execute(f'VACUUM INTO "{temp_copy}";')

            # 3. ZIP the copy
            with zipfile.ZipFile(archive_file, "w", zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(temp_copy, f"{self._hostname}_{ts}.db")

            # 4. Clear all rows from the main database
            conn.execute("DELETE FROM logs;")
            conn.commit()

            # 5. Shrink .db file on disk (VACUUM must run outside a transaction)
            conn.execute("VACUUM;")

        finally:
            # Close connection before any file cleanup
            if conn is not None:
                conn.close()

            # 6. Remove temp copy
            try:
                temp_copy.unlink(missing_ok=True)
            except OSError:
                pass

        # 7. Remove old archives
        self._cleanup_old_archives()

    def _cleanup_old_archives(self):
        """Remove old archives keeping only the newest max_log_files."""
        archives = sorted(
            [f for f in self._archive_path.glob("*.zip") if f.is_file()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for archive in archives[self._max_log_files :]:
            try:
                archive.unlink()
            except OSError:
                pass

    def _get_module(self, module: Optional[str]) -> str:
        """Get module name."""
        if module is None:
            if self._default_module is None:
                raise ValueError("Module name required")
            module = self._default_module
        return module

    def info(self, message: str, module: Optional[str] = None):
        """Log info message."""
        self._write_log(message, "INFO", self._get_module(module))

    def error(self, message: str, module: Optional[str] = None):
        """Log error message."""
        self._write_log(message, "ERROR", self._get_module(module))

    def warning(self, message: str, module: Optional[str] = None):
        """Log warning message."""
        self._write_log(message, "WARN", self._get_module(module))

    def debug(self, message: str, module: Optional[str] = None):
        """Log debug message."""
        module = self._get_module(module)
        if self._debug_enabled:
            print(f"{module} : {message}")
            self._write_log(message, "DEBUG", module)

    def enable_debug(self):
        """Enable debug logging."""
        self._debug_enabled = True

    def disable_debug(self):
        """Disable debug logging."""
        self._debug_enabled = False

    def clear_logs(self):
        """Clear current database (OneDrive-safe, no unlink)."""
        with self._lock:
            with self._connect() as conn:
                conn.execute("DELETE FROM logs;")
                conn.execute("VACUUM;")
                conn.commit()

    def get_log_path(self) -> str:
        """Get database file path."""
        return str(self._db_file)

    @property
    def debug_enabled(self) -> bool:
        """Check if debug is enabled."""
        return self._debug_enabled

    @property
    def hostname(self) -> str:
        """Get hostname."""
        return self._hostname


# Global logger instance
_global_logger = None


def get_global_logger() -> Logger:
    """Get or create global logger."""
    global _global_logger
    if _global_logger is None:
        _global_logger = Logger()
    return _global_logger


def log_info(message: str, module: str = "MAIN"):
    """Quick info logging."""
    get_global_logger().info(message, module)


def log_error(message: str, module: str = "MAIN"):
    """Quick error logging."""
    get_global_logger().error(message, module)


def log_warning(message: str, module: str = "MAIN"):
    """Quick warning logging."""
    get_global_logger().warning(message, module)


def log_debug(message: str, module: str = "MAIN"):
    """Quick debug logging."""
    get_global_logger().debug(message, module)


if __name__ == "__main__":
    # Run tests
    logger = Logger(module="TEST")
    for i in range(10000):
        logger.info(f"Test info message {i}")
        logger.error(f"Test error message {i}")
        logger.warning(f"Test warning message {i}")
        logger.debug(f"Test debug message {i}")
    # logger.info("Test info message")
    # logger.error("Test error message")
    # logger.warning("Test warning message")
    # logger.debug("Test debug message")

    print("All tests passed!")
