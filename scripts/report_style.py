#!/usr/bin/env python3
"""Small helpers for readable text reports."""

from __future__ import annotations

from typing import Iterable


def title(text: str) -> None:
    print(text)
    print("=" * len(text))


def section(text: str) -> None:
    print()
    print(text)
    print("-" * len(text))


def kv(label: str, value: object | None) -> None:
    print(f"{label:<16} {value if value not in (None, '') else 'not provided'}")


def bullet(text: str, indent: int = 0) -> None:
    print(f"{' ' * indent}- {text}")


def bullets(items: Iterable[object], empty: str = "none", indent: int = 0) -> None:
    rendered = [str(item) for item in items]
    if not rendered:
        bullet(empty, indent=indent)
        return
    for item in rendered:
        bullet(item, indent=indent)


def state(value: bool, yes: str, no: str) -> str:
    return yes if value else no
