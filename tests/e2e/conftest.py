"""E2E fixtures: a live Qarz X-Ray server (fictional whitelist) and browser pages.

Run with:  pytest -m e2e
Needs:     pip install -e ".[e2e]" && python -m playwright install chromium
The default `pytest` run skips these tests (addopts: -m 'not e2e').
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def live_server(tmp_path_factory) -> Iterator[str]:
    """Start the real app (API + web) on a free port with the fictional test whitelist."""
    import uvicorn

    from api.main import create_app
    from qarzxray import config, scanner

    patcher = pytest.MonkeyPatch()
    patcher.setattr(config, "WHITELIST_PATH", FIXTURES / "whitelist_fake.json")
    scanner.clear_cache()
    port = _free_port()
    app = create_app(tmp_path_factory.mktemp("uploads"))
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("the test server did not start")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        patcher.undo()
        scanner.clear_cache()


class PageProblems:
    """Console errors, uncaught exceptions and dialogs seen by one page."""

    def __init__(self) -> None:
        self.console_errors: list[str] = []
        self.page_errors: list[str] = []
        self.dialogs: list[str] = []


@pytest.fixture
def app_page(browser, live_server):
    """A fresh 360×800 context (service workers blocked) on the home screen, plus problems."""
    context = browser.new_context(viewport={"width": 360, "height": 800}, service_workers="block")
    page = context.new_page()
    problems = PageProblems()
    page.on(
        "console",
        lambda msg: msg.type == "error" and problems.console_errors.append(msg.text),
    )
    page.on("pageerror", lambda exc: problems.page_errors.append(str(exc)))

    def on_dialog(dialog) -> None:
        problems.dialogs.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", on_dialog)
    page.goto(f"{live_server}/#/")
    page.wait_for_selector("html[data-ready]")
    yield page, problems
    context.close()
