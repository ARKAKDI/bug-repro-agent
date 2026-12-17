import json

import pytest

from bugrepro.planner import page_inventory, plan_ticket
from bugrepro.ticket import TicketError

INVENTORY = [
    {"selector": '[data-testid="add-mug"]', "tag": "button", "type": "", "text": "Add to cart"},
    {"selector": '[data-testid="qty-mug"]', "tag": "input", "type": "number", "text": ""},
    {"selector": '[data-testid="cart-total"]', "tag": "span", "type": "", "text": "$12.00"},
]

GOOD_PLAN = {
    "id": "qty-total",
    "title": "Total ignores quantity",
    "steps": [
        {"action": "click", "selector": '[data-testid="add-mug"]'},
        {"action": "fill", "selector": '[data-testid="qty-mug"]', "value": "2"},
        {"action": "press", "selector": '[data-testid="qty-mug"]', "value": "Tab"},
    ],
    "checks": [{"type": "text", "selector": '[data-testid="cart-total"]', "equals": "$24.00"}],
}


class FakeLLM:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.answers.pop(0)


def test_plan_from_fenced_json():
    llm = FakeLLM("Here you go:\n```json\n" + json.dumps(GOOD_PLAN) + "\n```")
    ticket = plan_ticket("total stays $12 when I set 2 mugs", INVENTORY, llm)
    assert ticket.id == "qty-total"
    assert ticket.description.startswith("total stays")
    assert '[data-testid="add-mug"]' in llm.calls[0][1]["content"]


def test_invented_selector_gets_one_retry():
    bad = dict(GOOD_PLAN, checks=[{"type": "text", "selector": "#grand-total", "equals": "$24.00"}])
    llm = FakeLLM(json.dumps(bad), json.dumps(GOOD_PLAN))
    ticket = plan_ticket("...", INVENTORY, llm)
    assert ticket.checks[0].selector == '[data-testid="cart-total"]'
    feedback = llm.calls[1][-1]["content"]
    assert "#grand-total" in feedback


def test_gives_up_after_retries():
    llm = FakeLLM("not json at all", "still not json")
    with pytest.raises(TicketError, match="could not build"):
        plan_ticket("...", INVENTORY, llm)


def test_inventory_lists_cart_controls(base_url):
    selectors = {el["selector"] for el in page_inventory(base_url)}
    assert '[data-testid="apply-coupon"]' in selectors
    assert '[data-testid="qty-mug"]' in selectors  # appears after the first add
