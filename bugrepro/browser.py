"""Browser launch and a tiny static server for the demo shop."""

from __future__ import annotations

import functools
import os
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator

DEMO_SHOP = Path(__file__).resolve().parent.parent / "demo_shop"


def launch_chromium(playwright, headless: bool = True):
    """Launch Chromium. ``CHROMIUM_PATH`` points at a custom binary when
    ``playwright install chromium`` is not an option (locked-down CI, containers)."""
    path = os.environ.get("CHROMIUM_PATH")
    if path:
        return playwright.chromium.launch(
            executable_path=path,
            headless=headless,
            args=["--no-sandbox"],
        )
    return playwright.chromium.launch(headless=headless)


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep test output clean
        pass


@contextmanager
def serve_folder(folder: Path = DEMO_SHOP, port: int = 0) -> Iterator[str]:
    """Serve ``folder`` on localhost and yield its base URL."""
    handler = functools.partial(_QuietHandler, directory=str(folder))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
