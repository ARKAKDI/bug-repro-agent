"""bug-repro-agent command line.

  python -m bugrepro run tickets/*.json              # reproduce tickets against the demo shop
  python -m bugrepro run tickets/x.json --base-url https://staging.example.com
  python -m bugrepro plan "Total doesn't update when I change quantity" --model openai/gpt-4o-mini
  python -m bugrepro serve                           # open the demo shop in your browser
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .browser import serve_folder
from .report import write_report
from .reproduce import reproduce
from .ticket import load_ticket


def _load_env(path: str = ".env") -> None:
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


@contextlib.contextmanager
def _target(base_url: str | None):
    if base_url:
        yield base_url
    else:
        with serve_folder() as url:
            yield url


def cmd_run(args) -> int:
    worst = 0
    with _target(args.base_url) as base_url:
        for path in args.tickets:
            ticket = load_ticket(path)
            out = Path(args.out) / ticket.id
            result = reproduce(ticket, base_url, out, runs=args.runs, headless=not args.headed)
            report = write_report(result, out)
            print(f"{ticket.id:<28} {result.status:<15} {result.reproduced_count}/{len(result.attempts)}  {report}")
            if result.status == "blocked":
                worst = max(worst, 2)
    return worst


def cmd_plan(args) -> int:
    from .planner import openrouter_complete, page_inventory, plan_ticket

    with _target(args.base_url) as base_url:
        inventory = page_inventory(base_url)
        ticket = plan_ticket(args.text, inventory, openrouter_complete(args.model))
    data = asdict(ticket)
    text = json.dumps(data, indent=2)
    if args.save:
        Path(args.save).write_text(text + "\n", encoding="utf-8")
        print(f"Saved {args.save}", file=sys.stderr)
    print(text)
    return 0


def cmd_serve(args) -> int:
    with serve_folder(port=args.port) as url:
        print(f"Demo shop at {url} (Ctrl+C to stop)")
        with contextlib.suppress(KeyboardInterrupt):
            while True:
                time.sleep(1)
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_env()
    parser = argparse.ArgumentParser(prog="bugrepro", description="Reproduce bug reports in a real browser.")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="reproduce one or more ticket files")
    run.add_argument("tickets", nargs="+")
    run.add_argument("--base-url", help="site to test (default: built-in demo shop)")
    run.add_argument("--runs", type=int, default=3, help="runs per ticket, to spot flaky bugs")
    run.add_argument("--out", default="out")
    run.add_argument("--headed", action="store_true")
    run.set_defaults(func=cmd_run)

    plan = sub.add_parser("plan", help="turn a free-text report into a ticket with an LLM")
    plan.add_argument("text")
    plan.add_argument("--model", default="openai/gpt-4o-mini")
    plan.add_argument("--base-url")
    plan.add_argument("--save", help="write the ticket JSON to this file")
    plan.set_defaults(func=cmd_plan)

    serve = sub.add_parser("serve", help="serve the demo shop")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)
