"""
Controller for driving Chrome, Edge, and Firefox in kiosk mode using local
WebDrivers (offline-friendly), with full logging of every operation.
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import os
import time
from pathlib import Path
import winreg
import subprocess

try:
    from src.utils.Logger import Logger
except ImportError:
    # Fallback - simple console logger
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "BrowserController")

        def info(self, msg, module=None):
            print(f"[INFO] {module or self.module}: {msg}")

        def error(self, msg, module=None):
            print(f"[ERROR] {module or self.module}: {msg}")

        def warning(self, msg, module=None):
            print(f"[WARNING] {module or self.module}: {msg}")

        def debug(self, msg, module=None):
            print(f"[DEBUG] {module or self.module}: {msg}")


class BrowserController:
    """
    Universal browser controller supporting Chrome, Edge, and Firefox,
    with full logging of every operation.
    """

    def __init__(
        self,
        browser_type="chrome",
        bin_path="bin",
        headless=False,
        kiosk_mode=True,
        private_mode=True,
        logger=None,
    ):
        """
        Initialize the browser controller.

        Args:
            browser_type (str): Browser type ('chrome', 'edge', 'firefox').
            bin_path (str): Path to the folder with the browser and driver.
            headless (bool): Run headless.
            kiosk_mode (bool): Run in kiosk mode (fullscreen).
            private_mode (bool): Private/incognito mode.
            logger: Optional logger (a new one is created when None).
        """
        self.browser_type = browser_type.lower()
        self.bin_path = Path(bin_path)
        self.driver = None
        self.headless = headless
        self.kiosk_mode = kiosk_mode
        self.private_mode = private_mode
        self.default_timeout = 10

        # Logger - use the one provided or create a new one
        if logger is None:
            try:
                self.logger = Logger(module=f"Browser-{self.browser_type.title()}")
            except Exception as e:
                print(
                    f"[WARNING] Failed to create Logger: {e}. Using fallback logging."
                )
                self.logger = None
        else:
            self.logger = logger

        # Log the initialization
        self._log_info("BrowserController initialized")
        self._log_info(f"Browser type: {self.browser_type}")
        self._log_info(f"Bin path: {self.bin_path}")
        self._log_info(f"Kiosk mode: {self.kiosk_mode}")
        self._log_info(f"Headless: {self.headless}")
        self._log_info(f"Private mode: {self.private_mode}")
        self._log_debug(f"Default timeout: {self.default_timeout}s")

    def _log_info(self, message: str):
        """Log INFO with the browser name."""
        if self.logger:
            self.logger.info(f"[{self.browser_type.upper()}] {message}")

    def _log_error(self, message: str):
        """Log ERROR with the browser name."""
        if self.logger:
            self.logger.error(f"[{self.browser_type.upper()}] {message}")

    def _log_warning(self, message: str):
        """Log WARNING with the browser name."""
        if self.logger:
            self.logger.warning(f"[{self.browser_type.upper()}] {message}")

    def _log_debug(self, message: str):
        """Log DEBUG with the browser name."""
        if self.logger:
            self.logger.debug(f"[{self.browser_type.upper()}] {message}")

    @staticmethod
    def _find_browser(exe_name):
        """Locate a browser executable on the system."""
        # 1) Registry
        locations = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
        ]

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for loc in locations:
                try:
                    with winreg.OpenKey(hive, f"{loc}\\{exe_name}") as key:
                        return winreg.QueryValueEx(key, "")[0]
                except FileNotFoundError:
                    pass

        # 2) where
        try:
            return subprocess.check_output(
                ["where", exe_name], stderr=subprocess.DEVNULL, text=True
            ).splitlines()[0]
        except subprocess.CalledProcessError:
            pass

        # 3) fallback
        candidates = [
            rf"C:\Program Files\{exe_name.split('.')[0].title()}\{exe_name}",
            rf"C:\Program Files (x86)\{exe_name.split('.')[0].title()}\{exe_name}",
        ]

        for c in candidates:
            if os.path.exists(c):
                return c

        return None

    def _resolve_chrome_binary(self):
        """
        Resolve the Chrome executable to use: prefer the portable build in
        bin/chrome-win, otherwise fall back to a system-installed Chrome.

        Returns:
            Path to chrome.exe or None (let Selenium resolve it).
        """
        # Portable build inside the given bin path
        local_chrome = self.bin_path / "chrome-win" / "chrome.exe"
        if local_chrome.exists():
            return local_chrome

        # Portable/system resolution via GlobalSettings, when available
        try:
            from SoftwareConfiguration import GlobalSettings
            resolved = GlobalSettings.get_chrome_binary()
            if resolved:
                return resolved
        except Exception:
            pass

        return None

    def _ensure_driver(self):
        """Automatically check and download the driver before starting the browser."""
        try:
            from src.utils.DriverManager import DriverManager
            dm = DriverManager(bin_dir=self.bin_path, logger=self.logger)

            if self.browser_type == "chrome":
                result = dm.ensure_chrome_driver()
            elif self.browser_type == "edge":
                result = dm.ensure_edge_driver()
            elif self.browser_type == "firefox":
                result = dm.ensure_firefox_driver()
            else:
                return

            action = result.get("action", "ok")
            if action == "updated":
                self._log_info(f"Driver auto-updated: {result.get('message', '')}")
            elif action == "failed":
                self._log_warning(f"Driver check failed: {result.get('message', '')}")
            elif action == "ok":
                self._log_debug(f"Driver OK: {result.get('message', '')}")

        except Exception as e:
            self._log_warning(f"Driver auto-check failed (non-critical): {e}")

    def start(self):
        """Start the browser with the appropriate settings."""
        self._log_info("Starting browser...")

        # Auto-check and download the driver before starting
        self._ensure_driver()

        try:
            if self.browser_type == "chrome":
                self._start_chrome()
            elif self.browser_type == "edge":
                self._start_edge()
            elif self.browser_type == "firefox":
                self._start_firefox()
            else:
                error_msg = f"Unsupported browser type: {self.browser_type}"
                self._log_error(error_msg)
                raise ValueError(error_msg)

            self._log_info("Browser started successfully")
            return self

        except Exception as e:
            self._log_error(f"Failed to start browser: {e}")
            raise

    def _start_chrome(self):
        """Start Google Chrome."""
        self._log_info("Initializing Chrome browser...")

        chrome_driver_path = self.bin_path / "chromedriver.exe"
        chrome_binary_path = self._resolve_chrome_binary()

        self._log_debug(f"Chrome driver path: {chrome_driver_path}")
        self._log_debug(f"Chrome binary path: {chrome_binary_path}")

        options = webdriver.ChromeOptions()

        # Set the browser executable path (portable build or resolved system Chrome)
        if chrome_binary_path:
            options.binary_location = str(chrome_binary_path)
            self._log_info(f"Using Chrome binary from: {chrome_binary_path}")
        else:
            self._log_debug("Using system Chrome installation (Selenium default)")

        # Kiosk mode
        if self.kiosk_mode:
            options.add_argument("--kiosk")
            self._log_debug("Kiosk mode enabled")
        else:
            options.add_argument("--start-maximized")
            self._log_debug("Maximized mode enabled")

        # Headless mode
        if self.headless:
            options.add_argument("--headless")
            self._log_debug("Headless mode enabled")

        if self.private_mode:
            options.add_argument("--incognito")
            self._log_debug("Incognito mode enabled")

        # Extra options for stability
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-software-rasterizer")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-notifications")
        options.add_argument("--disable-popup-blocking")

        # Disable the automation banner
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        self._log_debug("Chrome options configured")

        # Start with the local driver
        try:
            if chrome_driver_path.exists():
                self._log_info(f"Using local Chrome driver: {chrome_driver_path}")
                service = ChromeService(executable_path=str(chrome_driver_path))
                self.driver = webdriver.Chrome(service=service, options=options)
            else:
                self._log_warning("Local Chrome driver not found, using system driver")
                self.driver = webdriver.Chrome(options=options)

            self._log_info("Chrome driver initialized successfully")
        except Exception as e:
            self._log_error(f"Failed to initialize Chrome driver: {e}")
            raise

    def _start_edge(self):
        """Start Microsoft Edge."""
        self._log_info("Initializing Edge browser...")

        edge_driver_path = self.bin_path / "msedgedriver.exe"
        self._log_debug(f"Edge driver path: {edge_driver_path}")

        options = webdriver.EdgeOptions()

        # Kiosk mode
        if self.kiosk_mode:
            options.add_argument("--kiosk")
            self._log_debug("Kiosk mode enabled")
        else:
            options.add_argument("--start-maximized")
            self._log_debug("Maximized mode enabled")

        # Headless mode
        if self.headless:
            options.add_argument("--headless")
            self._log_debug("Headless mode enabled")

        if self.private_mode:
            options.add_argument("--inprivate")
            self._log_debug("InPrivate mode enabled")

        # Extra options
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-notifications")

        # Disable the automation banner
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        self._log_debug("Edge options configured")

        # Start with the local driver
        try:
            if edge_driver_path.exists():
                self._log_info(f"Using local Edge driver: {edge_driver_path}")
                service = EdgeService(executable_path=str(edge_driver_path))
                self.driver = webdriver.Edge(service=service, options=options)
            else:
                self._log_warning("Local Edge driver not found, using system driver")
                self.driver = webdriver.Edge(options=options)

            self._log_info("Edge driver initialized successfully")
        except Exception as e:
            self._log_error(f"Failed to initialize Edge driver: {e}")
            raise

    def _start_firefox(self):
        """Start Mozilla Firefox."""
        self._log_info("Initializing Firefox browser...")

        firefox_binary_path = self._find_browser("firefox.exe")
        firefox_driver_path = self.bin_path / "geckodriver.exe"

        self._log_debug(f"Firefox driver path: {firefox_driver_path}")
        if firefox_binary_path:
            self._log_debug(f"Firefox binary found: {firefox_binary_path}")
        else:
            self._log_warning("Firefox binary not found in system")

        options = webdriver.FirefoxOptions()

        # Kiosk mode
        if self.kiosk_mode:
            options.add_argument("--kiosk")
            self._log_debug("Kiosk mode enabled")

        # Headless mode
        if self.headless:
            options.add_argument("--headless")
            self._log_debug("Headless mode enabled")

        if self.private_mode:
            options.add_argument("--private-window")
            self._log_debug("Private window mode enabled")

        # Set the browser executable path
        if firefox_binary_path:
            options.binary_location = str(firefox_binary_path)
            self._log_info(f"Using Firefox binary: {firefox_binary_path}")

        # Extra options
        options.set_preference("dom.webnotifications.enabled", False)
        options.set_preference("dom.push.enabled", False)

        self._log_debug("Firefox options configured")

        # Start with the local driver
        try:
            if firefox_driver_path.exists():
                self._log_info(f"Using local Firefox driver: {firefox_driver_path}")
                service = FirefoxService(executable_path=str(firefox_driver_path))
                self.driver = webdriver.Firefox(service=service, options=options)
            else:
                self._log_warning("Local Firefox driver not found, using system driver")
                self.driver = webdriver.Firefox(options=options)

            self._log_info("Firefox driver initialized successfully")
        except Exception as e:
            self._log_error(f"Failed to initialize Firefox driver: {e}")
            raise

    def open_url(self, url):
        """
        Open the given URL.

        Args:
            url (str): URL to open.
        """
        if not self.driver:
            error_msg = "Browser is not running. Call start() first."
            self._log_error(error_msg)
            raise RuntimeError(error_msg)

        self._log_info(f"Opening URL: {url}")

        try:
            self.driver.get(url)
            self._log_info(f"URL opened successfully: {url}")
        except Exception as e:
            self._log_error(f"Failed to open URL {url}: {e}")
            raise

        return self

    def go_back(self):
        """Navigate back to the previous page."""
        if self.driver:
            self._log_info("Navigating back")
            try:
                self.driver.back()
                self._log_debug("Navigated back successfully")
            except Exception as e:
                self._log_error(f"Failed to navigate back: {e}")
        else:
            self._log_warning("Cannot navigate back - driver not initialized")
        return self

    def go_forward(self):
        """Navigate forward to the next page."""
        if self.driver:
            self._log_info("Navigating forward")
            try:
                self.driver.forward()
                self._log_debug("Navigated forward successfully")
            except Exception as e:
                self._log_error(f"Failed to navigate forward: {e}")
        else:
            self._log_warning("Cannot navigate forward - driver not initialized")
        return self

    def refresh(self):
        """Refresh the current page."""
        if self.driver:
            current_url = self.get_current_url()
            self._log_info(f"Refreshing page: {current_url}")
            try:
                self.driver.refresh()
                self._log_debug("Page refreshed successfully")
            except Exception as e:
                self._log_error(f"Failed to refresh page: {e}")
        else:
            self._log_warning("Cannot refresh - driver not initialized")
        return self

    def is_page_loaded(self, timeout=None):
        """
        Check whether the page has fully loaded.

        Args:
            timeout (int): Maximum wait time in seconds.

        Returns:
            bool: True if the page loaded, False otherwise.
        """
        if not self.driver:
            self._log_warning("Cannot check page load - driver not initialized")
            return False

        timeout = timeout or self.default_timeout
        self._log_debug(f"Checking if page loaded (timeout: {timeout}s)")

        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.execute_script("return document.readyState")
                == "complete"
            )
            self._log_debug("Page loaded successfully")
            return True
        except TimeoutException:
            self._log_warning(f"Page load timeout after {timeout}s")
            return False

    def wait_for_element(self, selector, by=By.CSS_SELECTOR, timeout=None):
        """
        Wait for an element to appear on the page.

        Args:
            selector (str): Element selector.
            by (By): Selector type (By.ID, By.CSS_SELECTOR, By.XPATH, etc.).
            timeout (int): Maximum wait time in seconds.

        Returns:
            WebElement or None.
        """
        if not self.driver:
            self._log_warning("Cannot wait for element - driver not initialized")
            return None

        timeout = timeout or self.default_timeout
        self._log_debug(f"Waiting for element: {selector} (timeout: {timeout}s)")

        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((by, selector))
            )
            self._log_debug(f"Element found: {selector}")
            return element
        except TimeoutException:
            self._log_warning(f"Element not found after {timeout}s: {selector}")
            return None

    def find_element(self, selector, by=By.CSS_SELECTOR):
        """
        Find an element on the page.

        Args:
            selector (str): Element selector.
            by (By): Selector type.

        Returns:
            WebElement or None.
        """
        if not self.driver:
            self._log_warning("Cannot find element - driver not initialized")
            return None

        self._log_debug(f"Finding element: {selector}")

        try:
            element = self.driver.find_element(by, selector)
            self._log_debug(f"Element found: {selector}")
            return element
        except NoSuchElementException:
            self._log_debug(f"Element not found: {selector}")
            return None

    def find_elements(self, selector, by=By.CSS_SELECTOR):
        """
        Find all elements matching the selector.

        Args:
            selector (str): Element selector.
            by (By): Selector type.

        Returns:
            List of WebElement.
        """
        if not self.driver:
            self._log_warning("Cannot find elements - driver not initialized")
            return []

        self._log_debug(f"Finding elements: {selector}")

        try:
            elements = self.driver.find_elements(by, selector)
            self._log_debug(f"Found {len(elements)} elements matching: {selector}")
            return elements
        except NoSuchElementException:
            self._log_debug(f"No elements found: {selector}")
            return []

    def click_element(self, selector, by=By.CSS_SELECTOR, wait=True, timeout=None):
        """
        Click an element.

        Args:
            selector (str): Element selector.
            by (By): Selector type.
            wait (bool): Whether to wait for the element before clicking.
            timeout (int): Maximum wait time.

        Returns:
            bool: True if the click succeeded.
        """
        self._log_debug(f"Attempting to click element: {selector}")

        try:
            if wait:
                element = self.wait_for_element(selector, by, timeout)
            else:
                element = self.find_element(selector, by)

            if element:
                element.click()
                self._log_info(f"Clicked element: {selector}")
                return True
            else:
                self._log_warning(f"Cannot click - element not found: {selector}")
                return False
        except Exception as e:
            self._log_error(f"Failed to click element {selector}: {e}")
            return False

    def get_text(self, selector, by=By.CSS_SELECTOR):
        """
        Get the text of an element.

        Args:
            selector (str): Element selector.
            by (By): Selector type.

        Returns:
            str: The element text, or None.
        """
        self._log_debug(f"Getting text from element: {selector}")
        element = self.find_element(selector, by)

        if element:
            text = element.text
            self._log_debug(
                f"Text retrieved from {selector}: {text[:50]}..."
                if len(text) > 50
                else f"Text retrieved from {selector}: {text}"
            )
            return text
        else:
            self._log_debug(f"Cannot get text - element not found: {selector}")
            return None

    def get_attribute(self, selector, attribute, by=By.CSS_SELECTOR):
        """
        Get an element attribute.

        Args:
            selector (str): Element selector.
            attribute (str): Attribute name.
            by (By): Selector type.

        Returns:
            str: The attribute value, or None.
        """
        self._log_debug(f"Getting attribute '{attribute}' from element: {selector}")
        element = self.find_element(selector, by)

        if element:
            value = element.get_attribute(attribute)
            self._log_debug(f"Attribute '{attribute}' value: {value}")
            return value
        else:
            self._log_debug(f"Cannot get attribute - element not found: {selector}")
            return None

    def execute_script(self, script, *args):
        """
        Execute a JavaScript snippet.

        Args:
            script (str): JavaScript code to run.
            *args: Arguments passed to the script.

        Returns:
            The script's return value.
        """
        if self.driver:
            self._log_debug(
                f"Executing JavaScript: {script[:100]}..."
                if len(script) > 100
                else f"Executing JavaScript: {script}"
            )
            try:
                result = self.driver.execute_script(script, *args)
                self._log_debug("JavaScript executed successfully")
                return result
            except Exception as e:
                self._log_error(f"JavaScript execution failed: {e}")
                return None
        else:
            self._log_warning("Cannot execute JavaScript - driver not initialized")
            return None

    def take_screenshot(self, filepath):
        """
        Take a screenshot.

        Args:
            filepath (str): Path to save the screenshot.

        Returns:
            bool: True if the screenshot succeeded.
        """
        if self.driver:
            self._log_info(f"Taking screenshot: {filepath}")
            try:
                result = self.driver.save_screenshot(filepath)
                if result:
                    self._log_info(f"Screenshot saved: {filepath}")
                else:
                    self._log_error(f"Screenshot failed: {filepath}")
                return result
            except Exception as e:
                self._log_error(f"Screenshot error: {e}")
                return False
        else:
            self._log_warning("Cannot take screenshot - driver not initialized")
            return False

    def get_current_url(self):
        """
        Get the current URL.

        Returns:
            str: The current URL.
        """
        if self.driver:
            url = self.driver.current_url
            self._log_debug(f"Current URL: {url}")
            return url
        else:
            self._log_warning("Cannot get URL - driver not initialized")
            return None

    def get_page_title(self):
        """
        Get the page title.

        Returns:
            str: The page title.
        """
        if self.driver:
            title = self.driver.title
            self._log_debug(f"Page title: {title}")
            return title
        else:
            self._log_warning("Cannot get title - driver not initialized")
            return None

    def close(self):
        """Close the current tab."""
        if self.driver:
            self._log_info("Closing current tab")
            try:
                self.driver.close()
                self._log_debug("Tab closed successfully")
            except Exception as e:
                self._log_error(f"Failed to close tab: {e}")
        else:
            self._log_warning("Cannot close tab - driver not initialized")

    def quit(self):
        """Quit the browser."""
        if self.driver:
            self._log_info("Quitting browser")
            try:
                self.driver.quit()
                self.driver = None
                self._log_info("Browser closed successfully")
            except Exception as e:
                self._log_error(f"Error while quitting browser: {e}")
                self.driver = None
        else:
            self._log_debug("Browser already closed")

    def __enter__(self):
        """Context manager entry."""
        self._log_debug("Entering context manager")
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self._log_debug("Exiting context manager")
        if exc_type:
            self._log_error(f"Exception in context: {exc_type.__name__}: {exc_val}")
        self.quit()
