"""
ConnectionChecker - Network connectivity testing
"""

import socket
import requests
from typing import Optional


class ConnectionChecker:
    """Simple network connection checker."""

    def __init__(self, timeout: int = 3):
        self.timeout = timeout
        self.test_urls = ["http://www.google.com", "http://www.cloudflare.com"]

    def check_internet(self) -> bool:
        """Check general internet connectivity."""
        for url in self.test_urls:
            try:
                response = requests.head(url, timeout=self.timeout)
                if response.status_code < 400:
                    return True
            except (requests.RequestException, requests.Timeout):
                continue
        return False

    def check_server(self, host: str, port: int) -> bool:
        """Check specific server connectivity."""
        try:
            with socket.create_connection((host, port), timeout=self.timeout):
                return True
        except (socket.timeout, socket.error):
            return False

    def check_url(self, url: str) -> bool:
        """Check specific URL accessibility."""
        try:
            if not url.startswith(("http://", "https://")):
                url = "http://" + url
            response = requests.head(url, timeout=self.timeout, allow_redirects=True)
            return response.status_code < 400
        except (requests.RequestException, requests.Timeout):
            return False

    def get_status(self) -> dict:
        """Get connectivity status summary."""
        return {
            "internet": self.check_internet(),
            "google": self.check_server("google.com", 80),
            "dns": self.check_server("8.8.8.8", 53),
        }