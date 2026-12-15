import json
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error as PlaywrightError

from dealerflow import workflow
from dealerflow.browser import BrowserSession
from dealerflow.cli import main
from dealerflow.config import Contact, LiveConfig, Settings, build_settings
from dealerflow.models import Mode, Stage, StageStop, Status
from dealerflow.workflow import HANDLERS, run


@pytest.fixture
def settings(site, tmp_path):
    def make(path="/", **kwargs):
        return build_settings(site.url + path, output_dir=tmp_path, **({"timeout_seconds": 10} | kwargs))

    return make


@pytest.fixture
def closed(monkeypatch):
    """Records whether a live browser was actually shut down."""
    events = []
    original = BrowserSession.close

    def close(self):
        browser = self._browser
        original(self)
        events.append(browser is None or not browser.is_connected())

    monkeypatch.setattr(BrowserSession, "close", close)
    return events


def stubbed(**overrides):
    """Real handlers, with no-op stand-ins for stages from later phases."""
    stubs = {stage: lambda ctx: "stub" for stage in Stage if stage not in HANDLERS}
    return stubs | HANDLERS | {Stage[name]: handler for name, handler in overrides.items()}


def stop(status):
    def handler(ctx):
        raise StageStop(status, "stub verdict")

    return handler


def test_unbuilt_stage_is_reported_honestly(site, settings, closed):
    result = run(settings(), {s: h for s, h in HANDLERS.items() if s is not Stage.FORM})
    assert (result.stage, result.status) == (Stage.FORM, Status.ERROR)
    assert "not implemented" in result.failure_reason
    assert [r.stage for r in result.stages] == ["INITIALIZE", "HOMEPAGE", "INVENTORY", "VEHICLE", "FORM", "REPORT"]
    assert closed == [True]
    assert site.submissions == []


def test_cli_writes_matching_report(site, tmp_path, capsys):
    assert main([site.url, "--output-dir", str(tmp_path), "--trace", "--no-headed", "--dry-run"]) == 0
    assert site.submissions == []
    printed = json.loads(capsys.readouterr().out)
    run_dir = tmp_path / printed["run_id"]
    assert json.loads((run_dir / "result.json").read_text()) == printed
    assert {p.name for p in run_dir.iterdir()} == {"result.json", "final.png", "trace.zip"}
    assert printed["mode"] == "fixture"


def test_full_fixture_run_is_confirmed_but_never_counts_as_live(site, settings):
    result = run(settings())
    assert len(site.submissions) == 1
    assert "received your inquiry" in result.receipt_evidence
    assert [r.stage for r in result.stages] == list(Stage)
    assert result.status is Status.CONFIRMED
    assert result.to_dict()["counts_toward_live_target"] is False


def test_dry_run_stops_before_submission(settings):
    result = run(settings(dry_run=True), stubbed(SUBMISSION=lambda ctx: pytest.fail("submitted")))
    assert (result.stage, result.status) == (Stage.AUTHORIZATION, Status.DRY_RUN_COMPLETE)
    assert result.failure_reason is None


@pytest.mark.parametrize("approved", [None, "other.example"])
def test_unapproved_host_never_reaches_submission(site, tmp_path, approved):
    # Mode is forced to a public one; the page itself is still the local fixture.
    contact = Contact("Synthetic", "Person", "555-0100", "synthetic@example.test")
    live = LiveConfig("Synthetic Approver", frozenset({approved}), contact) if approved else None
    mode = Mode.AUTHORIZED_LIVE if live else Mode.DRY_RUN
    forced = Settings(site.url, mode, output_dir=tmp_path, live=live)
    result = run(forced, stubbed(SUBMISSION=lambda ctx: pytest.fail("submitted")))
    assert result.status is Status.AUTHORIZATION_REQUIRED


def test_missing_verdict_is_not_success(settings):
    result = run(settings(), stubbed(SUBMISSION=lambda ctx: "stub", VERIFICATION=lambda ctx: "stub"))
    assert result.status is Status.ERROR
    # Once something was really sent, the same gap must read as unconfirmed.
    assert run(settings(), stubbed(VERIFICATION=lambda ctx: "stub")).status is Status.SUBMITTED_UNCONFIRMED


@pytest.mark.parametrize(
    "response, expected",
    [
        ((403, {}, "no"), Status.BLOCKED),
        ((429, {}, "slow down"), Status.BLOCKED),
        ((200, {}, "<title>Just a moment...</title>"), Status.BLOCKED),
        ((503, {}, "<title>Just a moment...</title>"), Status.BLOCKED),
        ((404, {}, "gone"), Status.ERROR),
        ((500, {}, "oops"), Status.ERROR),
        # An embedded CAPTCHA widget on a normal page is not a block.
        ((200, {}, "<title>Example Motors</title><div class='g-recaptcha'></div>"), None),
    ],
)
def test_homepage_classification(site, settings, response, expected):
    site.overrides["/page"] = response
    result = run(settings("/page"))
    if expected is None:
        assert result.stage is Stage.INVENTORY
    else:
        assert (result.stage, result.status) == (Stage.HOMEPAGE, expected)


def test_hanging_site_times_out(settings, closed):
    result = run(settings("/hang", timeout_seconds=1))
    assert (result.stage, result.status) == (Stage.HOMEPAGE, Status.TIMEOUT)
    assert result.elapsed_seconds < 10
    assert closed == [True]


def test_browser_dying_mid_run_is_classified(settings, closed):
    def kill_browser(ctx):
        ctx.session._browser.close()
        return ctx.session.page.title()

    result = run(settings(), stubbed(INVENTORY=kill_browser))
    assert (result.stage, result.status) == (Stage.INVENTORY, Status.ERROR)
    assert closed == [True]


def test_interrupt_still_closes_browser(settings, closed):
    def interrupt(ctx):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(settings(), stubbed(INVENTORY=interrupt))
    assert closed == [True]


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://dealer.com/new?a=1", "https://www.dealer.com/new?a=1"),
        ("https://www.dealer.com", None),
        ("http://127.0.0.1:8765/", None),
    ],
)
def test_www_variant(url, expected):
    assert workflow.www_variant(url) == expected


def _open_with(monkeypatch, error):
    """Run open_homepage against a site whose bare address fails with `error`."""
    visited = []

    def goto(page, url):
        visited.append(url)
        if "www." not in url:
            raise error
        page.url = url

    monkeypatch.setattr(workflow, "goto", goto)
    ctx = SimpleNamespace(
        session=SimpleNamespace(page=SimpleNamespace(url="")),
        settings=SimpleNamespace(homepage_url="https://dealer.com"),
    )
    return visited, ctx


def test_failed_connection_falls_back_to_www(monkeypatch):
    visited, ctx = _open_with(monkeypatch, PlaywrightError("net::ERR_CONNECTION_REFUSED at x"))
    assert workflow.open_homepage(ctx) == "opened https://www.dealer.com"
    assert visited == ["https://dealer.com", "https://www.dealer.com"]


def test_refused_access_is_not_retried_on_www(monkeypatch):
    visited, ctx = _open_with(monkeypatch, StageStop(Status.BLOCKED, "HTTP 403"))
    with pytest.raises(StageStop):
        workflow.open_homepage(ctx)
    assert visited == ["https://dealer.com"]
