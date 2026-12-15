# DealerFlow

A deterministic command-line tool that walks a dealership website from its
homepage to a new vehicle's details page, sends one authorized test inquiry and
reports whether the site confirmed receipt. It makes no LLM calls.

**Status: Phases 0 to 5.** The whole flow works against the local test site. No
inquiry form has been sent to a real dealership yet.

A run is `CONFIRMED` only when text that appeared after submitting acknowledges
the inquiry. A vanished form, a new page or a bare "Thank you" is reported as
`SUBMITTED_UNCONFIRMED`. Submit is never pressed twice in a run.

See [docs/evaluation.md](docs/evaluation.md) for sites tried and
[docs/troubleshooting.md](docs/troubleshooting.md) for problems and fixes.

## Install

Requires Python 3.11+.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e '.[dev]'
    python -m playwright install chromium

## Run

    dealerflow https://dealer.example [--dry-run] [--no-headed] [--timeout 30]
               [--output-dir artifacts] [--trace] [--live-config FILE]

A browser window opens by default, because many sites refuse a headless browser.
Contact details are typed only after authorization passes, so a dry run never
types anything. It does press buttons that open a form, and on some sites such a
button starts a chat.

JSON goes to stdout and progress to stderr. Each run also saves `result.json`
and a screenshot in `artifacts/<run id>/`. Review artifacts before sharing them.

| Mode | When |
|---|---|
| `fixture` | The URL is loopback. Never counts as live. |
| `dry_run` | Any public URL without an approving live configuration, or with `--dry-run`. |
| `authorized_live` | A live configuration approves the host. |

For live runs, copy `dealerflow.live.example.json` to `dealerflow.live.json`
(ignored by Git) and fill it in. `approved_hosts` takes host names, or `"*"` when
whoever runs the tool is authorized for every URL they enter.

Exit codes: `0` confirmed or dry run complete; `1` configuration or unexpected
error; `2` any other outcome, such as blocked, not found, timeout or unconfirmed.

## Test

    python -m pytest

Tests use a synthetic dealership on loopback. To browse it, run
`python tests/fixture_site.py`.
