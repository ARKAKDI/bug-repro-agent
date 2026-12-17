# bug-repro-agent

Turns a customer's bug report into a reproduction in a real browser and a draft
bug report for developers: steps, expected vs actual, how many runs reproduced
it, JavaScript errors, a screenshot and a Playwright trace.

It is built for the moment a support agent gets "the total doesn't update" in a
chat and has to decide whether it is a real bug, a flaky one or a misunderstanding,
then write it up so a developer can start without asking questions.

```
free-text report ──(LLM, optional)──> ticket.json ──> Playwright, N fresh runs ──> report.md
                                       steps +           console & page errors      screenshot.png
                                       checks            failed requests            trace.zip
                                                         check results              result.json
```

The LLM only writes the plan. It sees the customer's words and the list of
elements on the page, may use only those selectors, and its plan is validated
before anything runs. The browser decides whether the bug is real, and every
line of the report comes from what the browser observed.

## What's inside

- [`demo_shop/`](demo_shop): a small shop page with four seeded bugs (stale
  cart total, stacking coupon, a JavaScript error when removing the last item,
  an email check that rejects `+` addresses), so everything runs offline.
- [`tickets/`](tickets): five tickets for it, including one control ticket for a
  feature that works, to show the "could not reproduce" path.
- [`bugrepro/`](bugrepro): the tool.
- [`examples/`](examples): reports produced by the tool (traces left out to keep the repo small).

## Quick start

```bash
git clone https://github.com/ARKAKDI/bug-repro-agent.git
cd bug-repro-agent
python -m pip install -r requirements-dev.txt
python -m playwright install chromium

python -m bugrepro run tickets/*.json      # starts the demo shop and reproduces every ticket
python -m pytest -q                        # 18 tests, about 15 seconds
```

Point it at your own site with `--base-url https://staging.example.com`.
`--runs 5` repeats each ticket in fresh browser contexts to tell a real bug from a flaky one.

## Example run

```
$ python -m bugrepro run tickets/*.json
cart-total-stale             reproduced      3/3  out/cart-total-stale/report.md
coupon-single-apply          not_reproduced  0/3  out/coupon-single-apply/report.md
coupon-stacks                reproduced      3/3  out/coupon-stacks/report.md
plus-email-rejected          reproduced      3/3  out/plus-email-rejected/report.md
remove-last-item             reproduced      3/3  out/remove-last-item/report.md
```

One of the draft reports ([full file](examples/remove-last-item/report.md)):

> **Removing the last cart item throws and leaves the cart stuck**
>
> **Status:** Reproduced (3/3 runs) · **Suggested severity:** High (uncaught JavaScript error)
>
> Steps to reproduce: 1. Open `/` 2. Click `add-socks` 3. Click `remove-socks`
>
> | Check | Expected | Actual | Result |
> |---|---|---|---|
> | visible | `cart-empty` is visible | `not visible` | **FAIL** |
> | text | `cart-total` shows `$0.00` | `$9.00` | **FAIL** |
> | no_page_errors | No JavaScript errors on the page | `Cannot read properties of undefined (reading 'id')` | **FAIL** |
>
> Evidence: uncaught error, [screenshot](examples/remove-last-item/screenshot.png), Playwright trace

## Ticket format

```json
{
  "id": "cart-total-stale",
  "title": "Cart total does not update after changing quantity",
  "area": "cart",
  "description": "I changed the mug to 3 but the total still says $12.",
  "steps": [
    {"action": "click", "selector": "[data-testid=\"add-mug\"]"},
    {"action": "fill",  "selector": "[data-testid=\"qty-mug\"]", "value": "3"},
    {"action": "press", "selector": "[data-testid=\"qty-mug\"]", "value": "Tab"}
  ],
  "checks": [
    {"type": "text", "selector": "[data-testid=\"cart-total\"]", "equals": "$36.00"}
  ]
}
```

Checks describe the behaviour the customer expected, so they fail while the bug
exists. Actions: `goto`, `click`, `fill`, `press`, `select`, `wait`. Checks:
`text` (`equals` / `contains`), `visible`, `hidden`, `no_page_errors`.

Status is `reproduced` (every run), `flaky` (some runs), `not_reproduced` or
`blocked` (a step could not run, for example the button is gone).

## From free text to a ticket (LLM)

```bash
cp .env.example .env            # add OPENROUTER_API_KEY
python -m bugrepro plan "I set the mug quantity to 2 but the total still shows 12 dollars" \
  --model openai/gpt-4o-mini --save tickets/my-report.json
python -m bugrepro run tickets/my-report.json
```

`plan` opens the page, lists its interactive elements, and asks the model for a
ticket that uses only those selectors. An invented selector or broken JSON is
sent back to the model with the error for one more try; after that it fails
loudly rather than run a guessed plan. The validation and retry logic is covered
by tests with a fake model, so CI needs no API key.

## CI

[`ci.yml`](.github/workflows/ci.yml) installs Chromium, runs the test suite and
reproduces every ticket against the demo shop. The draft reports, screenshots and
traces are uploaded as a build artifact, and the summary table goes to the job summary.

## License

MIT
