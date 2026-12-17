"""Bug tickets as structured, executable steps.

A ticket lists the steps a customer took and the checks that describe the
*correct* behaviour. The bug is reproduced when at least one check fails.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ACTIONS = {"goto", "click", "fill", "press", "select", "wait"}
CHECKS = {"text", "visible", "hidden", "no_page_errors"}


class TicketError(ValueError):
    pass


@dataclass
class Step:
    action: str
    selector: str | None = None
    value: str | None = None
    note: str | None = None

    def describe(self) -> str:
        """Plain-English version of the step for the bug report."""
        if self.note:
            return self.note
        target = _pretty(self.selector)
        if self.action == "goto":
            return f"Open `{self.value or '/'}`"
        if self.action == "click":
            return f"Click {target}"
        if self.action == "fill":
            return f"Type `{self.value}` into {target}"
        if self.action == "press":
            return f"Press `{self.value}` in {target}"
        if self.action == "select":
            return f"Select `{self.value}` in {target}"
        if self.action == "wait":
            return f"Wait {self.value} ms"
        return f"{self.action} {target}"


@dataclass
class Check:
    type: str
    selector: str | None = None
    equals: str | None = None
    contains: str | None = None
    note: str | None = None

    def describe(self) -> str:
        if self.note:
            return self.note
        target = _pretty(self.selector)
        if self.type == "text" and self.equals is not None:
            return f"{target} shows `{self.equals}`"
        if self.type == "text":
            return f"{target} contains `{self.contains}`"
        if self.type == "visible":
            return f"{target} is visible"
        if self.type == "hidden":
            return f"{target} is hidden"
        return "No JavaScript errors on the page"


@dataclass
class Ticket:
    id: str
    title: str
    steps: list[Step]
    checks: list[Check]
    reported_by: str = ""
    description: str = ""
    area: str = ""
    start_path: str = "/"
    labels: list[str] = field(default_factory=list)


def _pretty(selector: str | None) -> str:
    if not selector:
        return "the page"
    m = re.fullmatch(r'\[data-testid="([^"]+)"\]', selector)
    return f"`{m.group(1)}`" if m else f"`{selector}`"


def parse_ticket(raw: dict) -> Ticket:
    try:
        steps = [Step(**s) for s in raw["steps"]]
        checks = [Check(**c) for c in raw["checks"]]
        ticket = Ticket(
            **{k: v for k, v in raw.items() if k not in {"steps", "checks"}},
            steps=steps,
            checks=checks,
        )
    except (KeyError, TypeError) as exc:
        raise TicketError(f"invalid ticket: {exc}") from exc
    validate(ticket)
    return ticket


def validate(ticket: Ticket) -> None:
    if not ticket.steps:
        raise TicketError(f"{ticket.id}: no steps")
    if not ticket.checks:
        raise TicketError(f"{ticket.id}: no checks, so nothing can be reproduced")
    for s in ticket.steps:
        if s.action not in ACTIONS:
            raise TicketError(f"{ticket.id}: unknown action {s.action!r}")
        if s.action in {"click", "fill", "press", "select"} and not s.selector:
            raise TicketError(f"{ticket.id}: {s.action} needs a selector")
        if s.action in {"fill", "press", "select", "wait"} and s.value is None:
            raise TicketError(f"{ticket.id}: {s.action} needs a value")
    for c in ticket.checks:
        if c.type not in CHECKS:
            raise TicketError(f"{ticket.id}: unknown check {c.type!r}")
        if c.type != "no_page_errors" and not c.selector:
            raise TicketError(f"{ticket.id}: check {c.type} needs a selector")
        if c.type == "text" and c.equals is None and c.contains is None:
            raise TicketError(f"{ticket.id}: text check needs 'equals' or 'contains'")


def load_ticket(path: str | Path) -> Ticket:
    return parse_ticket(json.loads(Path(path).read_text(encoding="utf-8")))
