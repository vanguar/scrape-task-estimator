from __future__ import annotations

from pathlib import Path
import sys


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "external: hits live external demo endpoints and may be skipped in offline CI",
    )


# Allow running the tests from the project root without installing the package.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
