import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bugrepro.browser import serve_folder  # noqa: E402


@pytest.fixture(scope="session")
def base_url():
    with serve_folder() as url:
        yield url


@pytest.fixture(scope="session")
def tickets_dir():
    return ROOT / "tickets"
