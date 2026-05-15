"""Validate ComfyUI --base-url values to prevent SSRF / arbitrary host probing.

Default policy is loopback-only (127.0.0.0/8, localhost, ::1). Callers that
intentionally talk to a non-loopback host must pass --allow-remote-api.

This module is meant to be importable from every entry-point script and from
batch plans that forward a base_url to subprocess calls.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
from urllib.parse import urlparse


DEFAULT_BASE_URL = os.environ.get("COMFYUI_BASE_URL", "http://127.0.0.1:8188")
ALLOWED_SCHEMES = ("http", "https")
LOOPBACK_HOSTS = {"localhost", "ip6-localhost", "ip6-loopback"}


class BaseUrlError(ValueError):
    """Raised when a base_url fails validation."""


def is_loopback_host(host: str) -> bool:
    if not host:
        return False
    if host.lower() in LOOPBACK_HOSTS:
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return addr.is_loopback


def validate_base_url(url: str, allow_remote: bool = False) -> str:
    """Return the URL if it passes policy, else raise BaseUrlError.

    Policy: scheme must be http/https; host must be loopback unless
    allow_remote is True. Empty / malformed URLs are rejected.
    """
    if not url or not isinstance(url, str):
        raise BaseUrlError("base_url must be a non-empty string.")

    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise BaseUrlError(
            f"base_url scheme {parsed.scheme!r} not allowed; expected http or https."
        )
    if not parsed.hostname:
        raise BaseUrlError(f"base_url {url!r} has no host component.")

    if allow_remote:
        return url

    if is_loopback_host(parsed.hostname):
        return url

    raise BaseUrlError(
        f"Refusing to use non-loopback base_url {url!r}. "
        "ComfyUI defaults to 127.0.0.1; if you genuinely run it on another "
        "host, pass --allow-remote-api to acknowledge the SSRF risk."
    )


def add_base_url_args(
    parser: argparse.ArgumentParser,
    default: str | None = None,
    help_text: str = "ComfyUI API base URL.",
) -> None:
    """Register --base-url and --allow-remote-api on an argparse parser.

    Pass a per-script default if needed; otherwise DEFAULT_BASE_URL (which
    honors COMFYUI_BASE_URL env var) is used.
    """
    parser.add_argument(
        "--base-url",
        default=default or DEFAULT_BASE_URL,
        help=f"{help_text} Defaults to $COMFYUI_BASE_URL or http://127.0.0.1:8188.",
    )
    parser.add_argument(
        "--allow-remote-api",
        action="store_true",
        help=(
            "Allow --base-url to point at a non-loopback host. "
            "Required when ComfyUI runs on a different machine."
        ),
    )


def resolved_base_url(args: argparse.Namespace) -> str:
    """Validate args.base_url against args.allow_remote_api and return it.

    Raises BaseUrlError on policy failure. Designed for argparse-driven
    scripts: call this once after parse_args() to fail fast.
    """
    allow_remote = bool(getattr(args, "allow_remote_api", False))
    return validate_base_url(args.base_url, allow_remote=allow_remote)
