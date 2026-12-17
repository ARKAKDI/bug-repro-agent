"""Run a ticket in a real browser and collect evidence."""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

from .browser import launch_chromium
from .ticket import Check, Step, Ticket

STEP_TIMEOUT_MS = 5_000
VIEWPORT = {"width": 1280, "height": 800}


@dataclass
class CheckResult:
    check: Check
    passed: bool
    actual: str


@dataclass
class Attempt:
    number: int
    checks: list[CheckResult] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    failed_requests: list[str] = field(default_factory=list)
    step_error: str | None = None
    screenshot: Path | None = None
    trace: Path | None = None
    duration_s: float = 0.0

    @property
    def reproduced(self) -> bool:
        return any(not c.passed for c in self.checks)


@dataclass
class Environment:
    browser: str
    viewport: str
    os: str
    base_url: str


@dataclass
class ReproResult:
    ticket: Ticket
    attempts: list[Attempt]
    environment: Environment

    @property
    def reproduced_count(self) -> int:
        return sum(a.reproduced for a in self.attempts)

    @property
    def status(self) -> str:
        if any(a.step_error for a in self.attempts):
            return "blocked"
        if self.reproduced_count == len(self.attempts):
            return "reproduced"
        if self.reproduced_count:
            return "flaky"
        return "not_reproduced"


def _run_step(page: Page, base_url: str, step: Step) -> None:
    if step.action == "goto":
        page.goto(base_url.rstrip("/") + (step.value or "/"))
    elif step.action == "click":
        page.locator(step.selector).click()
    elif step.action == "fill":
        page.locator(step.selector).fill(step.value or "")
    elif step.action == "press":
        page.locator(step.selector).press(step.value or "Enter")
    elif step.action == "select":
        page.locator(step.selector).select_option(step.value)
    elif step.action == "wait":
        page.wait_for_timeout(int(step.value or 0))


def _evaluate(page: Page, check: Check, page_errors: list[str], console_errors: list[str]) -> CheckResult:
    if check.type == "no_page_errors":
        errors = page_errors + console_errors
        return CheckResult(check, not errors, "; ".join(errors) or "no errors")

    loc = page.locator(check.selector)
    if check.type == "visible":
        visible = loc.count() > 0 and loc.first.is_visible()
        return CheckResult(check, visible, "visible" if visible else "not visible")
    if check.type == "hidden":
        hidden = loc.count() == 0 or not loc.first.is_visible()
        return CheckResult(check, hidden, "hidden" if hidden else "visible")

    if loc.count() == 0:
        return CheckResult(check, False, "element not found")
    text = loc.first.inner_text().strip()
    if check.equals is not None:
        return CheckResult(check, text == check.equals, text)
    return CheckResult(check, (check.contains or "") in text, text)


def reproduce(ticket: Ticket, base_url: str, out_dir: str | Path, runs: int = 3, headless: bool = True) -> ReproResult:
    """Run the ticket ``runs`` times in fresh browser contexts.

    Several runs separate a real bug from a flaky one. The last attempt that
    reproduced the bug keeps a screenshot and a Playwright trace.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    attempts: list[Attempt] = []

    with sync_playwright() as pw:
        browser = launch_chromium(pw, headless=headless)
        env = Environment(
            browser=f"Chromium {browser.version} (headless)" if headless else f"Chromium {browser.version}",
            viewport=f"{VIEWPORT['width']}x{VIEWPORT['height']}",
            os=f"{platform.system()} {platform.release()}",
            base_url=base_url,
        )
        try:
            for n in range(1, runs + 1):
                attempts.append(_attempt(browser, ticket, base_url, out, n))
        finally:
            browser.close()

    return ReproResult(ticket, attempts, env)


def _attempt(browser, ticket: Ticket, base_url: str, out: Path, n: int) -> Attempt:
    attempt = Attempt(number=n)
    context = browser.new_context(viewport=VIEWPORT)
    context.set_default_timeout(STEP_TIMEOUT_MS)
    context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    page.on("pageerror", lambda err: attempt.page_errors.append(str(err)))
    page.on("console", lambda msg: msg.type == "error" and attempt.console_errors.append(msg.text))
    page.on("requestfailed", lambda req: attempt.failed_requests.append(f"{req.method} {req.url}: {req.failure}"))

    started = time.perf_counter()
    try:
        page.goto(base_url.rstrip("/") + ticket.start_path)
        for i, step in enumerate(ticket.steps, 1):
            try:
                _run_step(page, base_url, step)
            except PlaywrightError as exc:
                attempt.step_error = f"step {i} ({step.describe()}) failed: {exc.message.splitlines()[0]}"
                break
        page.wait_for_timeout(100)  # let event handlers settle
        if not attempt.step_error:
            attempt.checks = [_evaluate(page, c, attempt.page_errors, attempt.console_errors) for c in ticket.checks]
    finally:
        attempt.duration_s = time.perf_counter() - started
        keep = attempt.reproduced or attempt.step_error
        if keep:
            attempt.screenshot = out / "screenshot.png"
            page.screenshot(path=str(attempt.screenshot), full_page=True)
            attempt.trace = out / "trace.zip"
            context.tracing.stop(path=str(attempt.trace))
        else:
            context.tracing.stop()
        context.close()
    return attempt
