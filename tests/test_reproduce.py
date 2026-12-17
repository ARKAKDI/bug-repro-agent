import json

import pytest

from bugrepro import reproduce as repro_mod
from bugrepro.report import render, suggest_severity, write_report
from bugrepro.reproduce import reproduce
from bugrepro.ticket import load_ticket, parse_ticket

SEEDED_BUGS = ["cart-total-stale", "coupon-stacks", "remove-last-item", "plus-email-rejected"]


@pytest.mark.parametrize("name", SEEDED_BUGS)
def test_seeded_bugs_are_reproduced(name, base_url, tickets_dir, tmp_path):
    result = reproduce(load_ticket(tickets_dir / f"{name}.json"), base_url, tmp_path, runs=2)
    assert result.status == "reproduced"
    assert (tmp_path / "screenshot.png").exists()
    assert (tmp_path / "trace.zip").exists()


def test_working_feature_is_not_reproduced(base_url, tickets_dir, tmp_path):
    result = reproduce(load_ticket(tickets_dir / "coupon-single-apply.json"), base_url, tmp_path, runs=1)
    assert result.status == "not_reproduced"
    assert not (tmp_path / "trace.zip").exists()
    assert "Could not reproduce" in render(result, tmp_path)


def test_js_error_is_captured_and_raises_severity(base_url, tickets_dir, tmp_path):
    result = reproduce(load_ticket(tickets_dir / "remove-last-item.json"), base_url, tmp_path, runs=1)
    assert any("reading 'id'" in e for e in result.attempts[0].page_errors)
    assert suggest_severity(result).startswith("High")


def test_missing_element_blocks_the_run(base_url, tmp_path, monkeypatch):
    monkeypatch.setattr(repro_mod, "STEP_TIMEOUT_MS", 800)
    ticket = parse_ticket(
        {
            "id": "ghost",
            "title": "Button that does not exist",
            "steps": [{"action": "click", "selector": '[data-testid="no-such-button"]'}],
            "checks": [{"type": "no_page_errors"}],
        }
    )
    result = reproduce(ticket, base_url, tmp_path, runs=1)
    assert result.status == "blocked"
    assert "step 1" in result.attempts[0].step_error


def test_report_files(base_url, tickets_dir, tmp_path):
    result = reproduce(load_ticket(tickets_dir / "coupon-stacks.json"), base_url, tmp_path, runs=1)
    report = write_report(result, tmp_path).read_text()
    assert "## Steps to reproduce" in report and "**FAIL**" in report
    summary = json.loads((tmp_path / "result.json").read_text())
    assert summary["status"] == "reproduced"
    assert {"check": "`cart-total` shows `$22.05`", "actual": "$19.60"} in summary["failed_checks"]
