"""
DriverManager - Automatic download and update of browser WebDrivers.

Supports:
    - ChromeDriver (for Chrome 115+)
    - MSEdgeDriver (for Edge)
    - GeckoDriver (for Firefox)

Detects a driver/browser version mismatch and automatically downloads the
correct version when the internet is reachable.

Requires: pip install webdriver-manager
"""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "DriverManager")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class DriverManager:
    """
    Manages browser WebDrivers - checks versions and auto-downloads.

    Usage:
        dm = DriverManager(bin_dir=Path("bin"), logger=logger)
        result = dm.ensure_chrome_driver()
        result = dm.ensure_edge_driver()
        result = dm.ensure_firefox_driver()
    """

    def __init__(self, bin_dir: Path = None, logger=None):
        if bin_dir is None:
            try:
                from src.config.software.global_settings import GlobalSettings
                self.bin_dir = GlobalSettings.BIN_DIR
            except ImportError:
                self.bin_dir = Path(__file__).parent.parent.parent / "bin"
        else:
            self.bin_dir = bin_dir

        self.logger = logger or Logger(module="DriverManager")
        self.bin_dir.mkdir(parents=True, exist_ok=True)

    # ========================================================================
    # Public API
    # ========================================================================

    def ensure_chrome_driver(self) -> Dict[str, Any]:
        """
        Check ChromeDriver against Chrome and download it if needed.

        Returns:
            Dict with keys:
                match (bool): whether the versions match
                browser_version (str): Chrome version
                driver_version (str): ChromeDriver version
                action (str): "ok", "updated", "failed", "skipped"
                message (str): description of what happened
        """
        result = {
            "match": True,
            "browser_version": "?",
            "driver_version": "?",
            "action": "ok",
            "message": "",
        }

        browser_version = self._get_chrome_version()
        result["browser_version"] = browser_version or "?"

        if not browser_version:
            result["action"] = "skipped"
            result["message"] = "Chrome not found - skipped"
            self.logger.debug("Chrome not found, skipping driver check")
            return result

        driver_path = self.bin_dir / "chromedriver.exe"
        driver_version = self._get_driver_version(driver_path, r"(\d+\.\d+\.\d+\.\d+)")
        result["driver_version"] = driver_version or "?"

        browser_major = browser_version.split(".")[0]
        driver_major = driver_version.split(".")[0] if driver_version else None

        if driver_major and browser_major == driver_major:
            result["message"] = f"ChromeDriver v{driver_version} OK for Chrome v{browser_version}"
            self.logger.info(f"[ChromeDriver] Versions match: Chrome={browser_version}, Driver={driver_version}")
            return result

        result["match"] = False
        self.logger.warning(
            f"[ChromeDriver] Version mismatch! Chrome={browser_version} (major {browser_major}), "
            f"Driver={driver_version or 'none'} (major {driver_major or '?'})"
        )

        try:
            new_version = self._download_chrome_driver(browser_version)
            if new_version:
                result["driver_version"] = new_version
                result["match"] = True
                result["action"] = "updated"
                result["message"] = (
                    f"ChromeDriver updated: v{driver_version or '?'} -> v{new_version} "
                    f"(for Chrome v{browser_version})"
                )
                self.logger.info(f"[ChromeDriver] {result['message']}")
            else:
                result["action"] = "failed"
                result["message"] = (
                    f"Chrome v{browser_version} requires ChromeDriver v{browser_major}.x "
                    f"(current: v{driver_version or 'none'}). Automatic download failed."
                )
                self.logger.error(f"[ChromeDriver] {result['message']}")
        except Exception as e:
            result["action"] = "failed"
            result["message"] = f"ChromeDriver download error: {e}"
            self.logger.error(f"[ChromeDriver] {result['message']}")

        return result

    def ensure_edge_driver(self) -> Dict[str, Any]:
        """
        Check MSEdgeDriver against Edge and download it if needed.

        Returns:
            Dict with the same keys as ensure_chrome_driver().
        """
        result = {
            "match": True,
            "browser_version": "?",
            "driver_version": "?",
            "action": "ok",
            "message": "",
        }

        browser_version = self._get_edge_version()
        result["browser_version"] = browser_version or "?"

        if not browser_version:
            result["action"] = "skipped"
            result["message"] = "Edge not found - skipped"
            self.logger.debug("Edge not found, skipping driver check")
            return result

        driver_path = self.bin_dir / "msedgedriver.exe"
        driver_version = self._get_driver_version(driver_path, r"(\d+\.\d+\.\d+\.\d+)")
        result["driver_version"] = driver_version or "?"

        browser_major = browser_version.split(".")[0]
        driver_major = driver_version.split(".")[0] if driver_version else None

        if driver_major and browser_major == driver_major:
            result["message"] = f"MSEdgeDriver v{driver_version} OK for Edge v{browser_version}"
            self.logger.info(f"[EdgeDriver] Versions match: Edge={browser_version}, Driver={driver_version}")
            return result

        result["match"] = False
        self.logger.warning(
            f"[EdgeDriver] Version mismatch! Edge={browser_version} (major {browser_major}), "
            f"Driver={driver_version or 'none'} (major {driver_major or '?'})"
        )

        try:
            new_version = self._download_edge_driver(browser_version)
            if new_version:
                result["driver_version"] = new_version
                result["match"] = True
                result["action"] = "updated"
                result["message"] = (
                    f"MSEdgeDriver updated: v{driver_version or '?'} -> v{new_version} "
                    f"(for Edge v{browser_version})"
                )
                self.logger.info(f"[EdgeDriver] {result['message']}")
            else:
                result["action"] = "failed"
                result["message"] = (
                    f"Edge v{browser_version} requires MSEdgeDriver v{browser_major}.x "
                    f"(current: v{driver_version or 'none'}). Automatic download failed."
                )
                self.logger.error(f"[EdgeDriver] {result['message']}")
        except Exception as e:
            result["action"] = "failed"
            result["message"] = f"MSEdgeDriver download error: {e}"
            self.logger.error(f"[EdgeDriver] {result['message']}")

        return result

    def ensure_firefox_driver(self) -> Dict[str, Any]:
        """
        Check GeckoDriver against Firefox and download the latest if it is missing
        or incompatible.

        Returns:
            Dict with the same keys as ensure_chrome_driver().
        """
        result = {
            "match": True,
            "browser_version": "?",
            "driver_version": "?",
            "action": "ok",
            "message": "",
        }

        browser_version = self._get_firefox_version()
        result["browser_version"] = browser_version or "?"

        if not browser_version:
            result["action"] = "skipped"
            result["message"] = "Firefox not found - skipped"
            return result

        driver_path = self.bin_dir / "geckodriver.exe"
        driver_version = self._get_driver_version(driver_path, r"(\d+\.\d+\.\d+)")
        result["driver_version"] = driver_version or "?"

        needs_download = False

        if not driver_version:
            needs_download = True
            self.logger.warning("[GeckoDriver] Not found in bin/ - attempting download")
        else:
            try:
                gecko_minor = int(driver_version.split(".")[1])
                ff_major = int(browser_version.split(".")[0])

                if gecko_minor >= 33 and ff_major < 115:
                    needs_download = True
                    result["match"] = False
                    self.logger.warning(
                        f"[GeckoDriver] v{driver_version} incompatible with Firefox v{browser_version}"
                    )
                elif gecko_minor == 32 and ff_major < 102:
                    needs_download = True
                    result["match"] = False
                    self.logger.warning(
                        f"[GeckoDriver] v{driver_version} incompatible with Firefox v{browser_version}"
                    )
                else:
                    result["message"] = (
                        f"GeckoDriver v{driver_version} compatible with Firefox v{browser_version}"
                    )
                    self.logger.info(f"[GeckoDriver] {result['message']}")
                    return result
            except (ValueError, IndexError):
                result["message"] = "Could not verify geckodriver compatibility"
                self.logger.info(f"[GeckoDriver] {result['message']}")
                return result

        if needs_download:
            try:
                new_version = self._download_gecko_driver()
                if new_version:
                    result["driver_version"] = new_version
                    result["match"] = True
                    result["action"] = "updated"
                    result["message"] = (
                        f"GeckoDriver updated: v{driver_version or '?'} -> v{new_version} "
                        f"(for Firefox v{browser_version})"
                    )
                    self.logger.info(f"[GeckoDriver] {result['message']}")
                else:
                    result["action"] = "failed"
                    result["match"] = False
                    result["message"] = (
                        f"Firefox v{browser_version} - failed to download GeckoDriver. "
                        "Download it manually from github.com/mozilla/geckodriver/releases"
                    )
                    self.logger.error(f"[GeckoDriver] {result['message']}")
            except Exception as e:
                result["action"] = "failed"
                result["match"] = False
                result["message"] = f"GeckoDriver download error: {e}"
                self.logger.error(f"[GeckoDriver] {result['message']}")

        return result

    # ========================================================================
    # Version detection
    # ========================================================================

    def _get_chrome_version(self) -> Optional[str]:
        """Get the Chrome version (portable build or system install)."""

        # Check the resolved Chrome binary (portable build or system install)
        chrome_paths = []
        try:
            from src.config.software.global_settings import GlobalSettings
            chrome_binary = GlobalSettings.get_chrome_binary()
            if chrome_binary:
                chrome_paths.append(str(chrome_binary))
        except ImportError:
            pass

        # Standard Chrome installation paths on Windows
        chrome_paths += [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            "chrome.exe",  # chrome on PATH
        ]

        for path in chrome_paths:
            version = self._run_version_command([path, "--version"], r"(\d+\.\d+\.\d+\.\d+)")
            if version:
                self.logger.debug(f"[Chrome] Version {version} from: {path}")
                return version

        # Fallback: Windows registry
        version = self._get_version_from_registry([
            r"SOFTWARE\Google\Chrome\BLBeacon",
            r"SOFTWARE\WOW6432Node\Google\Chrome\BLBeacon",
        ], "version")
        if version:
            self.logger.debug(f"[Chrome] Version {version} from registry")
            return version

        return None

    def _get_edge_version(self) -> Optional[str]:
        """
        Get the Microsoft Edge version.

        Priority:
          1. Windows registry (HKLM) - most reliable
          2. Windows registry (HKCU) - Edge installed per-user
          3. Running msedge.exe --version
        """
        # Registry - HKLM (system install)
        version = self._get_version_from_registry([
            r"SOFTWARE\Microsoft\Edge\BLBeacon",
            r"SOFTWARE\WOW6432Node\Microsoft\Edge\BLBeacon",
        ], "version", hive="HKLM")
        if version:
            self.logger.debug(f"[Edge] Version {version} from HKLM registry")
            return version

        # Registry - HKCU (per-user install)
        version = self._get_version_from_registry([
            r"SOFTWARE\Microsoft\Edge\BLBeacon",
        ], "version", hive="HKCU")
        if version:
            self.logger.debug(f"[Edge] Version {version} from HKCU registry")
            return version

        # Fallback: run msedge.exe
        edge_paths = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
            "msedge.exe",
        ]
        for path in edge_paths:
            version = self._run_version_command([path, "--version"], r"(\d+\.\d+\.\d+\.\d+)")
            if version:
                self.logger.debug(f"[Edge] Version {version} from: {path}")
                return version

        # Last resort: reg.exe (cmd)
        for key_path in [
            r"HKLM\SOFTWARE\Microsoft\Edge\BLBeacon",
            r"HKLM\SOFTWARE\WOW6432Node\Microsoft\Edge\BLBeacon",
            r"HKCU\SOFTWARE\Microsoft\Edge\BLBeacon",
        ]:
            try:
                proc = subprocess.run(
                    ["reg", "query", key_path, "/v", "version"],
                    capture_output=True, text=True, timeout=5, encoding="cp1250", errors="replace"
                )
                match = re.search(r"version\s+REG_SZ\s+(\d+\.\d+\.\d+\.\d+)", proc.stdout, re.IGNORECASE)
                if match:
                    self.logger.debug(f"[Edge] Version {match.group(1)} from reg.exe ({key_path})")
                    return match.group(1)
            except Exception:
                continue

        return None

    def _get_firefox_version(self) -> Optional[str]:
        """Get the Firefox version."""
        firefox_paths = [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            os.path.expandvars(r"%ProgramFiles%\Mozilla Firefox\firefox.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe"),
            "firefox.exe",
        ]
        for path in firefox_paths:
            version = self._run_version_command([path, "--version"], r"(\d+\.\d+(?:\.\d+)?)")
            if version:
                self.logger.debug(f"[Firefox] Version {version} from: {path}")
                return version
        return None

    def _get_driver_version(self, driver_path: Path, pattern: str) -> Optional[str]:
        """Get a driver's version from its --version output."""
        if not driver_path.exists():
            return None
        version = self._run_version_command([str(driver_path), "--version"], pattern)
        return version

    # ========================================================================
    # Download methods (via webdriver-manager)
    # ========================================================================

    def _download_chrome_driver(self, browser_version: str) -> Optional[str]:
        """
        Download ChromeDriver for the given Chrome version via webdriver-manager.
        The resulting file is copied to bin_dir/chromedriver.exe.

        Returns:
            The downloaded driver version, or None on failure.
        """
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            from webdriver_manager.core.driver_cache import DriverCacheManager
        except ImportError:
            self.logger.error(
                "[ChromeDriver] webdriver-manager is not installed. "
                "Install it: pip install webdriver-manager"
            )
            return None

        major = browser_version.split(".")[0]
        self.logger.info(f"[ChromeDriver] Downloading driver for Chrome {browser_version} (major {major})...")

        try:
            # webdriver-manager supports Chrome 115+ via the Chrome for Testing API.
            # driver_version=None -> automatically matches the installed Chrome.
            manager = ChromeDriverManager(
                driver_version=browser_version,
                cache_manager=DriverCacheManager(root_dir=str(self.bin_dir / "_wdm_cache")),
            )
            cached_path = manager.install()
            return self._install_driver_to_bin(cached_path, "chromedriver.exe")
        except Exception as e:
            self.logger.warning(f"[ChromeDriver] Download of v{browser_version} failed: {e}")

        # Fallback: try the exact major.0.0.0 version
        try:
            latest_version = self._fetch_chrome_latest_for_major(major)
            if latest_version and latest_version != browser_version:
                self.logger.info(f"[ChromeDriver] Fallback: trying version {latest_version}")
                manager = ChromeDriverManager(
                    driver_version=latest_version,
                    cache_manager=DriverCacheManager(root_dir=str(self.bin_dir / "_wdm_cache")),
                )
                cached_path = manager.install()
                return self._install_driver_to_bin(cached_path, "chromedriver.exe")
        except Exception as e2:
            self.logger.error(f"[ChromeDriver] Fallback also failed: {e2}")

        return None

    def _download_edge_driver(self, browser_version: str) -> Optional[str]:
        """
        Download MSEdgeDriver for the given Edge version via webdriver-manager.
        The resulting file is copied to bin_dir/msedgedriver.exe.

        Returns:
            The downloaded driver version, or None on failure.
        """
        try:
            from webdriver_manager.microsoft import EdgeChromiumDriverManager
            from webdriver_manager.core.driver_cache import DriverCacheManager
        except ImportError:
            self.logger.error(
                "[EdgeDriver] webdriver-manager is not installed. "
                "Install it: pip install webdriver-manager"
            )
            return None

        self.logger.info(f"[EdgeDriver] Downloading driver for Edge {browser_version}...")

        try:
            manager = EdgeChromiumDriverManager(
                version=browser_version,
                cache_manager=DriverCacheManager(root_dir=str(self.bin_dir / "_wdm_cache")),
            )
            cached_path = manager.install()
            new_version = self._install_driver_to_bin(cached_path, "msedgedriver.exe")
            return new_version
        except Exception as e:
            self.logger.warning(f"[EdgeDriver] Download of v{browser_version} failed: {e}")

        # Fallback: try the LATEST_RELEASE version for the major
        try:
            major = browser_version.split(".")[0]
            import urllib.request
            latest_url = f"https://msedgedriver.microsoft.com/LATEST_RELEASE_{major}"
            req = urllib.request.Request(latest_url, headers={"User-Agent": "DriverManager/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                latest_version = resp.read().decode(errors="replace").strip()

            match = re.search(r"(\d+\.\d+\.\d+\.\d+)", latest_version)
            if match:
                latest_version = match.group(1)
                if latest_version != browser_version:
                    self.logger.info(f"[EdgeDriver] Fallback: trying version {latest_version}")
                    manager = EdgeChromiumDriverManager(
                        version=latest_version,
                        cache_manager=DriverCacheManager(root_dir=str(self.bin_dir / "_wdm_cache")),
                    )
                    cached_path = manager.install()
                    return self._install_driver_to_bin(cached_path, "msedgedriver.exe")
        except Exception as e2:
            self.logger.error(f"[EdgeDriver] Fallback also failed: {e2}")

        return None

    def _download_gecko_driver(self) -> Optional[str]:
        """
        Download the latest GeckoDriver via webdriver-manager.
        The resulting file is copied to bin_dir/geckodriver.exe.

        Returns:
            The downloaded driver version, or None on failure.
        """
        try:
            from webdriver_manager.firefox import GeckoDriverManager
            from webdriver_manager.core.driver_cache import DriverCacheManager
        except ImportError:
            self.logger.error(
                "[GeckoDriver] webdriver-manager is not installed. "
                "Install it: pip install webdriver-manager"
            )
            return None

        self.logger.info("[GeckoDriver] Downloading the latest GeckoDriver...")

        try:
            manager = GeckoDriverManager(
                cache_manager=DriverCacheManager(root_dir=str(self.bin_dir / "_wdm_cache")),
            )
            cached_path = manager.install()
            self._install_driver_to_bin(cached_path, "geckodriver.exe")

            # geckodriver uses the x.x.x format (3 segments)
            actual_version = self._get_driver_version(
                self.bin_dir / "geckodriver.exe", r"(\d+\.\d+\.\d+)"
            )
            return actual_version
        except Exception as e:
            self.logger.error(f"[GeckoDriver] Download failed: {e}")
            return None

    # ========================================================================
    # Helper methods
    # ========================================================================

    def _install_driver_to_bin(self, source_path: str, output_name: str) -> Optional[str]:
        """
        Copy a driver from the webdriver-manager cache into bin_dir.

        Before overwriting, the old file is renamed to:
            {driver_name}_{old_version}.exe
        e.g. chromedriver_124.0.6367.91.exe

        After copying the new driver, the webdriver-manager cache (_wdm_cache)
        is cleaned up.

        Args:
            source_path: path to the driver in the wdm cache.
            output_name: destination file name (e.g. chromedriver.exe).

        Returns:
            The installed driver version, or None on error.
        """
        dest_path = self.bin_dir / output_name

        if not source_path or not Path(source_path).exists():
            self.logger.error(f"[DriverManager] Source does not exist: {source_path}")
            return None

        # Rename the old driver to {stem}_{version}.exe before overwriting
        if dest_path.exists():
            old_version = None
            for pattern in [r"(\d+\.\d+\.\d+\.\d+)", r"(\d+\.\d+\.\d+)"]:
                old_version = self._get_driver_version(dest_path, pattern)
                if old_version:
                    break

            stem = dest_path.stem  # e.g. "chromedriver"
            version_tag = old_version if old_version else "unknown"
            archived_name = f"{stem}_{version_tag}.exe"
            archived_path = self.bin_dir / archived_name

            try:
                # If such an archive already exists, remove it before renaming
                if archived_path.exists():
                    archived_path.unlink()
                dest_path.rename(archived_path)
                self.logger.debug(
                    f"[DriverManager] Old driver archived as: {archived_name}"
                )
            except Exception as rename_err:
                self.logger.warning(
                    f"[DriverManager] Could not archive the old driver "
                    f"({dest_path.name} -> {archived_name}): {rename_err}"
                )

        # Copy the new driver
        try:
            shutil.copy2(source_path, str(dest_path))
            os.chmod(str(dest_path), stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP)
            self.logger.debug(f"[DriverManager] Installed: {dest_path.name} (from {source_path})")
        except Exception as copy_err:
            self.logger.error(f"[DriverManager] Driver copy error: {copy_err}")
            return None

        # Read the new driver's version
        new_version = None
        for pattern in [r"(\d+\.\d+\.\d+\.\d+)", r"(\d+\.\d+\.\d+)"]:
            new_version = self._get_driver_version(dest_path, pattern)
            if new_version:
                break

        if new_version:
            self.logger.info(
                f"[DriverManager] {output_name} v{new_version} installed in {self.bin_dir}"
            )

        # Clean up the webdriver-manager cache after a successful download
        self._cleanup_wdm_cache()

        return new_version

    def _cleanup_wdm_cache(self) -> None:
        """
        Remove the _wdm_cache folder from bin_dir after downloading a driver.
        The cache is created by webdriver-manager as a temporary directory and is
        not needed once the driver has been copied to bin/.
        """
        cache_dir = self.bin_dir / "_wdm_cache"
        if cache_dir.exists():
            try:
                shutil.rmtree(str(cache_dir))
                self.logger.debug(f"[DriverManager] wdm cache removed: {cache_dir}")
            except Exception as e:
                self.logger.warning(f"[DriverManager] Could not remove wdm cache: {e}")

    def _run_version_command(self, cmd: list, pattern: str) -> Optional[str]:
        """
        Run a command and extract a version number from its output (stdout + stderr).
        Handles a missing file, timeout, and encoding errors.

        Returns:
            The version as a string, or None on failure.
        """
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=10,
                encoding="utf-8",
                errors="replace",
            )
            output = (proc.stdout or "") + (proc.stderr or "")
            match = re.search(pattern, output)
            if match:
                return match.group(1)
        except FileNotFoundError:
            pass  # file does not exist - a normal case
        except subprocess.TimeoutExpired:
            self.logger.debug(f"[DriverManager] Timeout: {cmd[0]}")
        except Exception as e:
            self.logger.debug(f"[DriverManager] Error running {cmd[0]}: {e}")
        return None

    def _get_version_from_registry(
        self,
        key_paths: list,
        value_name: str,
        hive: str = "HKLM",
    ) -> Optional[str]:
        """
        Read a value from the Windows registry via the winreg module.

        Args:
            key_paths: list of registry key paths (without the hive name).
            value_name: registry value name (e.g. "version").
            hive: "HKLM" or "HKCU".

        Returns:
            The value as a string, or None if not found.
        """
        try:
            import winreg
        except ImportError:
            return None  # not Windows

        hive_map = {
            "HKLM": winreg.HKEY_LOCAL_MACHINE,
            "HKCU": winreg.HKEY_CURRENT_USER,
        }
        root = hive_map.get(hive, winreg.HKEY_LOCAL_MACHINE)

        for key_path in key_paths:
            for flag in [winreg.KEY_READ, winreg.KEY_READ | winreg.KEY_WOW64_64KEY]:
                try:
                    key = winreg.OpenKey(root, key_path, 0, flag)
                    value, _ = winreg.QueryValueEx(key, value_name)
                    winreg.CloseKey(key)
                    if value:
                        return str(value)
                except OSError:
                    continue

        return None

    def _fetch_chrome_latest_for_major(self, major: str) -> Optional[str]:
        """Fetch the latest ChromeDriver version for a major from the Chrome for Testing API."""
        import urllib.request
        try:
            url = f"https://googlechromelabs.github.io/chrome-for-testing/LATEST_RELEASE_{major}"
            req = urllib.request.Request(url, headers={"User-Agent": "DriverManager/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                version = resp.read().decode().strip()
                if re.match(r"\d+\.\d+\.\d+\.\d+", version):
                    return version
        except Exception as e:
            self.logger.debug(f"[ChromeDriver] Could not fetch LATEST_RELEASE_{major}: {e}")
        return None
