"""Integration tests need the Compose database and broker; skip by default."""

from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip DB-backed tests unless REGISTRY_RUN_INTEGRATION=1 is set."""
    if os.getenv("REGISTRY_RUN_INTEGRATION") == "1":
        return
    skip = pytest.mark.skip(
        reason="requires the Compose database; set REGISTRY_RUN_INTEGRATION=1"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)
