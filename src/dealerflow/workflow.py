"""Runs the stages in order and turns every outcome into one RunResult."""

import logging
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from dealerflow.browser import BrowserSession, first_line, goto
from dealerflow.config import FIXTURE_CONTACT, Contact, Settings, is_loopback
from dealerflow.discovery import Discovery
from dealerflow.forms import InquiryForm, fill_form, find_form, send_once
from dealerflow.models import Mode, Rejection, RunResult, Stage, StageRecord, StageStop, Status
from dealerflow.reporting import write_report
from dealerflow.verification import verify_receipt, visible_lines

log = logging.getLogger(__name__)


@dataclass
class RunContext:
    settings: Settings
    result: RunResult
    session: BrowserSession
    run_dir: Path
    form: InquiryForm | None = None
    text_before: list[str] = field(default_factory=list)

    @property
    def contact(self) -> Contact:
        live = self.settings.mode is Mode.AUTHORIZED_LIVE
        return self.settings.live.contact if live else FIXTURE_CONTACT


# Returns a short detail to record, or raises StageStop to end the run.
StageHandler = Callable[[RunContext], str]


def initialize(ctx: RunContext) -> str:
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    ctx.session.open()
    return "browser ready"


def www_variant(url: str) -> str | None:
    """The same address with www. added, or None where that makes no sense."""
    parts = urlsplit(url)
    if is_loopback(url) or (parts.hostname or "").startswith("www."):
        return None
    return parts._replace(netloc=f"www.{parts.netloc}").geturl()


def open_homepage(ctx: RunContext) -> str:
    page = ctx.session.page
    url = ctx.settings.homepage_url
    try:
        goto(page, url)
    except PlaywrightError as exc:
        # Some dealers only answer on www. Only a failed connection gets here:
        # a site that answers with a refusal raises StageStop instead.
        fallback = www_variant(url)
        if "net::ERR_" not in str(exc) or fallback is None:
            raise
        log.info("  %s; trying the www address", first_line(exc))
        goto(page, fallback)
    # Dealers do redirect to other domains, so that alone is recorded, not fatal.
    # Crossing between the local fixture and the internet always is.
    if is_loopback(page.url) != is_loopback(ctx.settings.homepage_url):
        raise StageStop(Status.ERROR, "redirect crossed the local/public boundary")
    return f"opened {page.url}"


def _discovery(ctx: RunContext) -> Discovery:
    return Discovery(
        ctx.session.page, ctx.settings.timeout_seconds, ctx.result.rejected_candidates
    )


def open_inventory(ctx: RunContext) -> str:
    ctx.result.inventory_url = _discovery(ctx).find_inventory()
    return f"opened {ctx.result.inventory_url}"


def open_vehicle(ctx: RunContext) -> str:
    ctx.result.vehicle_url = _discovery(ctx).find_vehicle()
    return f"opened {ctx.result.vehicle_url}"


def inspect_form(ctx: RunContext) -> str:
    page = ctx.session.page

    def on_miss(reason: str) -> None:
        log.info("  no form %s", reason)
        ctx.result.rejected_candidates.append(Rejection(Stage.FORM, page.url, reason))
        path = ctx.run_dir / f"form-miss-{len(ctx.result.artifacts) + 1}.png"
        if ctx.session.screenshot(path):
            ctx.result.artifacts.append(str(path))

    ctx.form = find_form(page, ctx.settings.timeout_seconds, on_miss)
    kinds = ", ".join(field.kind for field in ctx.form.fields)
    terms = "; sending implies agreeing to its terms" if ctx.form.implied_terms else ""
    boxes = f"; {len(ctx.form.consents)} required consent box(es)" if ctx.form.consents else ""
    return f"found {ctx.form.purpose!r} ({kinds}){terms}{boxes}"


def authorize(ctx: RunContext) -> str:
    """The only gate to SUBMISSION."""
    settings = ctx.settings
    if settings.dry_run:
        raise StageStop(Status.DRY_RUN_COMPLETE, "dry run: stopped before submission")
    url = ctx.session.page.url
    if settings.mode is Mode.FIXTURE and is_loopback(url):
        return "local fixture"
    # Re-checked here because redirects may have changed the host.
    if settings.mode is Mode.AUTHORIZED_LIVE and settings.live and settings.live.approves(url):
        return f"approved by {settings.live.authorized_by}"
    raise StageStop(
        Status.AUTHORIZATION_REQUIRED, "no live configuration approves this host; nothing was sent"
    )


def submit(ctx: RunContext) -> str:
    live = ctx.settings.live
    if ctx.form.consents and live and not live.accept_required_consent:
        raise StageStop(
            Status.VALIDATION_FAILED, f"form requires consent: {ctx.form.consents[0][1]}"
        )
    fill_form(ctx.form, ctx.contact)
    ctx.result.consents_given = [wording for _, wording in ctx.form.consents]
    ctx.text_before = visible_lines(ctx.session.page)
    send_once(ctx.form, ctx.result)
    return "submit pressed once"


def verify(ctx: RunContext) -> str:
    page = ctx.session.page
    evidence = verify_receipt(page, ctx.text_before, ctx.contact, ctx.settings.timeout_seconds)
    ctx.result.receipt_evidence = evidence
    raise StageStop(Status.CONFIRMED, f"site acknowledged: {evidence}")


HANDLERS: dict[Stage, StageHandler] = {
    Stage.INITIALIZE: initialize,
    Stage.HOMEPAGE: open_homepage,
    Stage.INVENTORY: open_inventory,
    Stage.VEHICLE: open_vehicle,
    Stage.FORM: inspect_form,
    Stage.AUTHORIZATION: authorize,
    Stage.SUBMISSION: submit,
    Stage.VERIFICATION: verify,
}


def run(settings: Settings, handlers: Mapping[Stage, StageHandler] = HANDLERS) -> RunResult:
    started = time.monotonic()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
    result = RunResult(run_id=run_id, mode=settings.mode, homepage_url=settings.homepage_url)
    ctx = RunContext(settings, result, BrowserSession(settings), settings.output_dir / run_id)
    try:
        for stage in Stage:
            if stage is Stage.REPORT or not _run_stage(stage, handlers.get(stage), ctx):
                break
        result.artifacts += ctx.session.save_artifacts(ctx.run_dir)
    finally:
        ctx.session.close()
    result.elapsed_seconds = round(time.monotonic() - started, 3)
    write_report(result, ctx.run_dir)
    return result


def _run_stage(stage: Stage, handler: StageHandler | None, ctx: RunContext) -> bool:
    """Run one stage, record it, and return whether the run should continue."""
    result = ctx.result
    result.stage = stage
    started = time.monotonic()
    try:
        if handler is None:
            raise StageStop(Status.ERROR, f"{stage} stage is not implemented yet")
        detail = handler(ctx)
        if stage is Stage.VERIFICATION:
            raise StageStop(Status.ERROR, "verification ended without a verdict")
    except StageStop as stop:
        result.status, detail = stop.status, stop.reason
    except PlaywrightTimeout as exc:
        result.status, detail = Status.TIMEOUT, first_line(exc)
    except Exception as exc:
        log.debug("stage %s failed", stage, exc_info=True)
        result.status, detail = Status.ERROR, f"{type(exc).__name__}: {first_line(exc)}"
    else:
        _record(result, stage, True, started, detail)
        return True
    if result.submission_attempted and result.status in (Status.ERROR, Status.TIMEOUT):
        # The inquiry may have arrived, so this must never read as "not sent".
        result.status = Status.SUBMITTED_UNCONFIRMED
    completed = result.status.exit_code == 0  # e.g. a dry run stopping on purpose
    if not completed:
        result.failure_reason = detail
    _record(result, stage, completed, started, detail)
    return False


def _record(result: RunResult, stage: Stage, completed: bool, started: float, detail: str) -> None:
    elapsed = round(time.monotonic() - started, 3)
    result.stages.append(StageRecord(stage, completed, elapsed, detail))
    log.info("%-13s %s (%.2fs) %s", stage, "ok  " if completed else "stop", elapsed, detail)
