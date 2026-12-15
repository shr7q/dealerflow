"""Browser lifecycle, bounded navigation and access-challenge detection."""

import logging
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

from dealerflow.config import Settings
from dealerflow.models import StageStop, Status

log = logging.getLogger(__name__)

ARTIFACT_TIMEOUT_MS = 5_000
BLOCKED_HTTP = {401, 403, 429}
# Titles of full-page challenges. A CAPTCHA script on an otherwise normal page
# is not a block: many ordinary dealer forms load one.
CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
    "pardon our interruption",
    "verify you are human",
    "are you a robot",
)


class BrowserSession:
    """One fresh browser and context per run."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._playwright = None
        self._browser = None
        self._context = None
        self._page: Page | None = None

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("browser is not open")
        return self._page

    def open(self) -> None:
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=not self._settings.headed)
        self._context = self._browser.new_context(viewport={"width": 1366, "height": 900})
        self._context.set_default_timeout(self._settings.timeout_seconds * 1000)
        if self._settings.trace:
            self._context.tracing.start(screenshots=True, snapshots=True)
        self._page = self._context.new_page()

    def screenshot(self, path: Path) -> bool:
        """Best effort: a failed screenshot must not change the run's outcome."""
        try:
            self.page.screenshot(path=path, timeout=ARTIFACT_TIMEOUT_MS)
            return True
        except PlaywrightError as exc:
            log.warning("screenshot failed: %s", first_line(exc))
            return False

    def save_artifacts(self, directory: Path) -> list[str]:
        saved = []
        if self._page is not None:
            path = directory / "final.png"
            if self.screenshot(path):
                saved.append(str(path))
        if self._context is not None and self._settings.trace:
            path = directory / "trace.zip"
            try:
                self._context.tracing.stop(path=path)
                saved.append(str(path))
            except PlaywrightError as exc:
                log.warning("trace failed: %s", first_line(exc))
        return saved

    def close(self) -> None:
        # Independent steps, so one failure cannot leak the rest.
        for resource, method in (
            (self._context, "close"),
            (self._browser, "close"),
            (self._playwright, "stop"),
        ):
            if resource is None:
                continue
            try:
                getattr(resource, method)()
            except Exception as exc:
                log.warning("cleanup failed: %s", first_line(exc))
        self._playwright = self._browser = self._context = self._page = None


def first_line(exc: BaseException) -> str:
    return (str(exc).splitlines() or [type(exc).__name__])[0]


def goto(page: Page, url: str) -> None:
    """Navigate, then stop on a block or HTTP error.

    Waits for the DOM only: chat and analytics traffic can keep a page from
    ever going network-idle. Later stages wait for the content they need.
    """
    response = page.goto(url, wait_until="domcontentloaded")
    status = response.status if response else None
    title = page.title().strip().lower()
    if status in BLOCKED_HTTP:
        raise StageStop(Status.BLOCKED, f"site refused access (HTTP {status})")
    if any(marker in title for marker in CHALLENGE_TITLES):
        raise StageStop(Status.BLOCKED, "site presented an access challenge")
    if status is not None and status >= 400:
        raise StageStop(Status.ERROR, f"navigation failed (HTTP {status})")
