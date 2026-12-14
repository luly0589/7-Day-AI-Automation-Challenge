"""Validate submitted URLs before handing them to the scraper API."""
import ipaddress
import socket
from urllib.parse import urlsplit


def public_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("Enter a public URL of at most 2,048 characters.")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Enter a public HTTP or HTTPS URL without credentials.")
    try:
        addresses = socket.getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise ValueError("The URL hostname could not be resolved.") from error
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("Private, local, and reserved network addresses are not allowed.")
    return url
