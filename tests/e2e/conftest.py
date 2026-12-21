"""Pytest configuration and opaque-box fixtures for obs-organo-judicial E2E tests.

Registers tier1..tier5 markers independently of pyproject.toml and ensures
``import _helpers`` resolves cleanly from any working directory.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

_E2E_DIR = str(Path(__file__).resolve().parent)
if _E2E_DIR not in sys.path:
    sys.path.insert(0, _E2E_DIR)

import _helpers  # noqa: E402


def pytest_configure(config: pytest.Config) -> None:
    """Register E2E tier markers so collection emits zero unknown-marker warnings."""
    config.addinivalue_line(
        "markers", "tier1: Tier 1 feature coverage tests (F01-F16 happy-path contracts)"
    )
    config.addinivalue_line(
        "markers", "tier2: Tier 2 boundary, data-quality trap, and security edge-case tests"
    )
    config.addinivalue_line(
        "markers", "tier3: Tier 3 pairwise cross-feature combination tests"
    )
    config.addinivalue_line(
        "markers", "tier4: Tier 4 real-world end-user application scenarios"
    )
    config.addinivalue_line(
        "markers", "tier5: Tier 5 white-box adversarial hardening tests (M4)"
    )


@pytest.fixture(scope="session")
def project_root() -> Path:
    return _helpers.PROJECT_ROOT


@pytest.fixture(scope="session")
def odkn_dir() -> Path:
    return _helpers.ODKN_DIR


@pytest.fixture(scope="session")
def raw_dir() -> Path:
    return _helpers.RAW_DIR


@pytest.fixture(scope="session")
def ref_dir() -> Path:
    return _helpers.REF_DIR


@pytest.fixture(scope="session")
def processed_dir() -> Path:
    return _helpers.PROCESSED_DIR


@pytest.fixture(scope="function")
def all_concepts() -> dict[str, dict[str, Any]]:
    """Lazily load all Layer 1 ODKN concept Markdown files inside test bodies."""
    return _helpers.load_all_concepts(_helpers.ODKN_DIR)
