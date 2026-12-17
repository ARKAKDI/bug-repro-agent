import pytest

from bugrepro.ticket import Check, Step, TicketError, load_ticket, parse_ticket


def minimal(**kw):
    raw = {
        "id": "t1",
        "title": "x",
        "steps": [{"action": "click", "selector": '[data-testid="add-mug"]'}],
        "checks": [{"type": "text", "selector": '[data-testid="cart-total"]', "equals": "$12.00"}],
    }
    raw.update(kw)
    return raw


def test_all_example_tickets_are_valid(tickets_dir):
    files = sorted(tickets_dir.glob("*.json"))
    assert len(files) >= 5
    for f in files:
        assert load_ticket(f).id == f.stem


def test_unknown_action_is_rejected():
    with pytest.raises(TicketError, match="unknown action"):
        parse_ticket(minimal(steps=[{"action": "teleport", "selector": "#x"}]))


def test_fill_needs_value():
    with pytest.raises(TicketError, match="needs a value"):
        parse_ticket(minimal(steps=[{"action": "fill", "selector": "#email"}]))


def test_ticket_needs_checks():
    with pytest.raises(TicketError, match="no checks"):
        parse_ticket(minimal(checks=[]))


def test_text_check_needs_expectation():
    with pytest.raises(TicketError, match="equals"):
        parse_ticket(minimal(checks=[{"type": "text", "selector": "#total"}]))


def test_steps_read_like_a_bug_report():
    assert Step("click", '[data-testid="add-mug"]').describe() == "Click `add-mug`"
    assert Step("fill", "#email", "a@b.co").describe() == "Type `a@b.co` into `#email`"
    assert Step("click", "#x", note="Click the big red button").describe() == "Click the big red button"
    assert Check("text", '[data-testid="cart-total"]', equals="$1.00").describe() == "`cart-total` shows `$1.00`"
    assert Check("no_page_errors").describe() == "No JavaScript errors on the page"
