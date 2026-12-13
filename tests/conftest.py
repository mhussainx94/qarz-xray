"""Shared pytest helpers (docs/TEST_PLAN.md §4)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    """Folder holding the fictional test data from TEST_PLAN §4.1."""
    return FIXTURES_DIR


@pytest.fixture
def load_fixture():
    """Load a JSON fixture by file name, e.g. load_fixture("perms_clean.json")."""

    def _load(name: str) -> Any:
        return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))

    return _load
