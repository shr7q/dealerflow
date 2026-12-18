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

## Sites tested live

On December 15, 2026 we sent one test inquiry to each of 10 dealerships.
**7 of 10 confirmed receipt.**

| Site | Result | What the site showed |
|---|---|---|
| nissanofbowie.com | `CONFIRMED` | "Thank you! An experienced Internet Manager will contact you shortly" |
| hyundaiofelpaso.com | `CONFIRMED` | "We have received your information" |
| courtesychev.com | `CONFIRMED` | "Thank you for submitting your information" |
| sewellford.com | `CONFIRMED` | "Your information has been received" |
| subaruofportland.com | `CONFIRMED` | "We have received your information" |
| jimclicknissan.com | `CONFIRMED` | "Thank you! An experienced Internet Manager will contact you shortly" |
| mikecalverttoyota.com | `CONFIRMED` | "Thank you! An experienced Internet Manager will contact you shortly" |
| galpinford.com | `SUBMITTED_UNCONFIRMED` | Opened a payment calculator, with no acknowledgement |
| tustintoyota.com | Refused (now reported as `BLOCKED`) | "There is an error with the reCAPTCHA" |
| capitolhonda.com | `BLOCKED` | "There is an error with the reCAPTCHA" |

These sites were chosen because an earlier dry run had reached a form on each, so
7 of 10 is not a forecast for unseen sites. In a separate dry run on 10 unseen
sites, 7 reached a usable form. Full log: [docs/evaluation.md](docs/evaluation.md).

## Blockers, and what we did

### 1. Most sites refused the browser

The first version ran Chromium headless, the usual default for automation. On 16
of the first 23 dealership sites, the homepage or a later page returned HTTP 403.

- **What we tried next:** the refusal pages differed, so the cause could have been
  the network, the sites' policies or headless mode. We changed one thing only:
  three refused sites were opened once each, with the same machine, network and
  code, in an ordinary visible browser window.
- **How we checked it:** all three loaded and reached a vehicle page, which points
  to headless mode. We then opened the other 13 the same way, and every homepage
  loaded; one site still refused a later page. A visible window is now the
  default (`--no-headed` turns it off). Nothing is disguised and no CAPTCHA is
  solved: a site that still refuses is reported as `BLOCKED`.

### 2. A promotion covered the submit button

On subaruofportland.com the form was filled in, but the tool stopped with "submit
button cannot be pressed". The saved screenshot showed that a gift-card promotion
had opened over the form.

- **What we tried next:** if something covers an enabled submit button, the tool
  now presses the button directly. It still stops if the button is disabled or a
  CAPTCHA is showing.
- **How we checked it:** tests cover all three cases. The stopped run had sent
  nothing, so we ran the site again: it hit the same cover, pressed submit once,
  and the site replied "We have received your information and a representative
  will contact you shortly."

More problems and fixes are in [docs/troubleshooting.md](docs/troubleshooting.md).

## Assumptions and limits

See [docs/assumptions.md](docs/assumptions.md). Not supported: chat-only contact,
multi-step questionnaires, inquiry forms on a separate checkout site, and forms
with a visible CAPTCHA.

## Test

    python -m pytest

Tests use a synthetic dealership on this machine and contact nobody.
