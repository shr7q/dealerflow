# DealerFlow

A command-line tool that takes a dealership's homepage URL, finds its new-vehicle
inventory, opens one vehicle, sends one test inquiry and reports whether the site
confirmed receipt. It is rule-based and makes no LLM calls.

## Set up once

Requires Python 3.11+ and a desktop session, because a browser window opens.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e '.[dev]'
    python -m playwright install chromium
    cp dealerflow.live.example.json dealerflow.live.json

The last step turns on live inquiries with the assessment's test details. Without
it, the tool warns you and sends nothing.

## Run

    dealerflow https://www.dealer.example

**This sends a real inquiry.** Nothing else is needed after entering the URL. Add
`--dry-run` to stop before anything is typed. A dry run still presses the button
that opens the form, and on some sites that button starts a chat.

Progress goes to stderr and a JSON result to stdout. Each run also saves
`result.json` and screenshots in `artifacts/<run id>/`.

| Status | Meaning | Exit code |
|---|---|---|
| `CONFIRMED` | The site acknowledged the inquiry; see `receipt_evidence` | 0 |
| `DRY_RUN_COMPLETE` | Found a usable form; nothing sent | 0 |
| `SUBMITTED_UNCONFIRMED` | Submit was pressed, but no acknowledgement appeared | 2 |
| `BLOCKED` | The site refused access or required a CAPTCHA | 2 |
| `INVENTORY_NOT_FOUND`, `VEHICLE_NOT_FOUND`, `FORM_NOT_FOUND` | That step failed | 2 |
| `VALIDATION_FAILED` | The form needed something the tool will not guess, or was rejected | 2 |
| `AUTHORIZATION_REQUIRED` | Live inquiries are not turned on for this site | 2 |
| `TIMEOUT` | A page took too long | 2 |
| `ERROR` | Setup problem or unexpected failure | 1 |

Only a `CONFIRMED` run with `"counts_toward_live_target": true` is a live success.
Submit is never pressed twice in a run.

Other options: `--no-headed`, `--timeout SECONDS`, `--output-dir DIR`, `--trace`,
`--live-config FILE`.

## Results so far

**No live inquiry has been sent yet, so there are no confirmed submissions.**

In dry runs, 7 of 10 dealerships the tool had never seen reached a usable inquiry
form on the first try. Among the 23 sites used during development, 15 did. Every
site and outcome is in [docs/evaluation.md](docs/evaluation.md).

## A blocker, and what we did

With a headless browser, 16 of 23 sites refused access (HTTP 403). We reopened
three of them with the same code in an ordinary visible window, and all three
loaded. We then checked the other 13: every homepage loaded, though one site
refused a later page. A visible window is now the default. More problems and
fixes are in [docs/troubleshooting.md](docs/troubleshooting.md).

## Assumptions and limits

See [docs/assumptions.md](docs/assumptions.md). Not supported: chat-only contact,
multi-step questionnaires, inquiry forms on a separate checkout site, and forms
with a visible CAPTCHA.

## Test

    python -m pytest

Tests use a synthetic dealership on this machine and contact nobody.
