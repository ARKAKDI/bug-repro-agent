"""Turn a free-text bug report into an executable ticket with an LLM.

The model only sees the customer's words and a list of the page's interactive
elements, and it may only use selectors from that list. Its output is validated
before anything runs; on a bad plan it gets the error back and one more try.
The browser, not the model, decides whether the bug is real.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Callable

from playwright.sync_api import sync_playwright

from .browser import launch_chromium
from .ticket import ACTIONS, CHECKS, Ticket, TicketError, parse_ticket

Complete = Callable[[list[dict]], str]

INVENTORY_JS = """
() => Array.from(document.querySelectorAll('[data-testid]')).map(el => ({
  selector: `[data-testid="${el.dataset.testid}"]`,
  tag: el.tagName.toLowerCase(),
  type: el.getAttribute('type') || '',
  text: (el.innerText || el.value || el.getAttribute('placeholder') || el.getAttribute('aria-label') || '').trim().slice(0, 60),
}))
"""

SYSTEM = f"""You turn customer bug reports for a web page into a JSON test plan.

Return only JSON with this shape:
{{"id": "short-kebab-id", "title": "one-line bug title", "area": "cart|checkout|coupon|other",
  "steps": [{{"action": "...", "selector": "...", "value": "..."}}],
  "checks": [{{"type": "...", "selector": "...", "equals": "...", "contains": "..."}}]}}

Rules:
- actions: {sorted(ACTIONS)}. "fill" needs a value; use "press" with "Tab" after filling a number
  input so its change event fires. "goto" is not needed for the start page.
- checks describe the CORRECT behaviour the customer expected, so they fail while the bug exists.
  Types: {sorted(CHECKS)}. Use "no_page_errors" when something "does nothing" or "freezes".
- Use only selectors from the element list. Never invent one. Compute expected amounts exactly.
"""


def page_inventory(url: str) -> list[dict]:
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            page = browser.new_page()
            page.goto(url)
            # Elements that appear only after an action (cart rows) are found by adding one item.
            first_add = page.locator('[data-testid^="add-"]').first
            if first_add.count():
                first_add.click()
            return page.evaluate(INVENTORY_JS)
        finally:
            browser.close()


def _extract_json(text: str) -> dict:
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = fenced.group(1) if fenced else text[text.find("{") : text.rfind("}") + 1]
    return json.loads(raw)


def _check_selectors(ticket: Ticket, allowed: set[str]) -> None:
    used = [s.selector for s in ticket.steps if s.selector] + [c.selector for c in ticket.checks if c.selector]
    unknown = sorted(set(used) - allowed)
    if unknown:
        raise TicketError(f"selectors not on the page: {unknown}")


def plan_ticket(report_text: str, inventory: list[dict], complete: Complete, retries: int = 1) -> Ticket:
    allowed = {el["selector"] for el in inventory}
    elements = "\n".join(f"- {e['selector']} <{e['tag']}{' ' + e['type'] if e['type'] else ''}> {e['text']}" for e in inventory)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Elements on the page:\n{elements}\n\nCustomer report:\n{report_text}"},
    ]
    last_error = ""
    for _ in range(retries + 1):
        answer = complete(messages)
        try:
            raw = _extract_json(answer)
            raw.setdefault("description", report_text.strip())
            ticket = parse_ticket(raw)
            _check_selectors(ticket, allowed)
            return ticket
        except (json.JSONDecodeError, TicketError) as exc:
            last_error = str(exc)
            messages += [
                {"role": "assistant", "content": answer},
                {"role": "user", "content": f"That plan is invalid: {last_error}. Return corrected JSON only."},
            ]
    raise TicketError(f"could not build a valid plan: {last_error}")


def openrouter_complete(model: str) -> Complete:
    """Minimal OpenRouter chat call. Needs OPENROUTER_API_KEY."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not set (see .env.example)")

    def complete(messages: list[dict]) -> str:
        body = json.dumps({"model": model, "messages": messages, "temperature": 0}).encode()
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=body,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]

    return complete
