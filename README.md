# DealerFlow

A deterministic command-line tool that walks a dealership website from its
homepage to a new vehicle's details page, sends one authorized test inquiry and
reports whether the site confirmed receipt. It makes no LLM calls.

**Status: Phases 0 to 2.** The tool finds the new-vehicle inventory and opens one
vehicle page. Inquiry forms are not built yet, so a run that gets that far ends
with `ERROR` at the FORM stage and says so.

See [docs/evaluation.md](docs/evaluation.md) for sites tried and
[docs/troubleshooting.md](docs/troubleshooting.md) for problems and fixes.

## Install

Requires Python 3.11+.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e '.[dev]'
    python -m playwright install chromium

## Run

    dealerflow https://dealer.example [--dry-run] [--headed] [--timeout 30]
               [--output-dir artifacts] [--trace] [--live-config FILE]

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
