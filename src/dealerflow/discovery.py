"""Read-only discovery of the new-vehicle inventory and one vehicle page.

Links are ranked by what they say and where they point. The best few are opened
and checked, because a promising link can still lead to the wrong page. Only
links found on the site are opened; no URL is ever constructed.
"""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import unquote_plus, urldefrag, urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from dealerflow.browser import first_line, goto
from dealerflow.config import host_of
from dealerflow.models import Rejection, Stage, StageStop, Status

log = logging.getLogger(__name__)

MAX_CANDIDATES = 4  # pages opened per search
CONTENT_WAIT_SECONDS = 12.0  # for links that appear after the DOM loads
OVERVIEW_WAIT_SECONDS = 3.0  # when a page already offers narrower listings
SETTLE_MS = 750

USED = re.compile(r"\b(used|pre ?owned|certified|cpo)\b")
NEW = re.compile(r"\b(new|searchnew|newinventory|newvehicles|newcars)\b")
INVENTORY = re.compile(
    r"\b(inventory|vehicles?|cars|trucks|suvs|searchnew|newinventory|newvehicles|newcars)\b"
)
# Pages that mention new vehicles but are not listings of them.
UNRELATED = re.compile(
    r"\b(services?|parts|financ\w*|credit|payments?|specials?|offers?|incentives?|lease|"
    r"trade|sell|careers|about|blog|news|reviews?|reserve|order|compare|research|"
    r"schedule|test drive|bargain|like new|checkout|warranty|recalls?|login|account)\b"
)
YEAR = re.compile(r"\b20[2-3]\d\b")
VIN = re.compile(r"(?<![A-Z0-9])(?=[A-Z]*\d)(?=\d*[A-Z])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])", re.I)
DETAIL = re.compile(r"\b(view ?details?|vehicle ?details?|details|vdp)\b")
STOCK_OR_VIN_LABEL = re.compile(r"\b(stock|vin)\b\s*(#|:|no\b|number\b)", re.I)
LISTING_TEXT = re.compile(
    r"\b\d[\d,]*\s+(new\s+)?(vehicles|results|matches|cars)\b|\bno (vehicles|results|matches)\b", re.I
)
PRICE = re.compile(r"\$\s?\d{2,3},\d{3}\b")


@dataclass(frozen=True)
class Link:
    url: str
    text: str


@dataclass(frozen=True)
class PageFacts:
    url: str
    title: str
    heading: str
    body: str
    links: list[Link]


def words(value: str) -> str:
    """Lower-case words separated by single spaces, so regexes can use \\b."""
    return " ".join(re.findall(r"[a-z0-9]+", unquote_plus(value).lower()))


def url_words(url: str) -> str:
    parts = urlsplit(url)
    return words(f"{parts.path} {parts.query}")


def site_of(url: str) -> str:
    """Last two host labels. Enough for US dealers and their subdomains."""
    host = host_of(url)
    return host if re.fullmatch(r"[\d.]+", host) else ".".join(host.split(".")[-2:])


def read_links(page: Page) -> list[Link]:
    # A locator, unlike document.querySelectorAll, also sees open shadow roots.
    # Hidden links are kept: most navigation menus are collapsed.
    raw = page.locator("a[href]").evaluate_all(
        """els => els.map(a => [a.href, [a.textContent, a.getAttribute('aria-label'), a.title]
            .filter(Boolean).join(' ').slice(0, 300)])"""
    )
    here = urldefrag(page.url).url
    links: dict[Link, None] = {}  # ordered and unique
    for href, text in raw:
        url = urldefrag(str(href)).url
        if not url.startswith(("http://", "https://")) or url == here:
            continue
        # One URL can have several labels; each is judged on its own.
        links[Link(url, " ".join(text.split()))] = None
    return list(links)


def read_page(page: Page) -> PageFacts:
    heading = page.locator("h1").all_inner_texts()
    return PageFacts(
        url=page.url,
        title=page.title(),
        heading=" ".join(heading),
        body=page.locator("body").inner_text(),
        links=read_links(page),
    )


def wait_for_content(page: Page, ready: Callable[[PageFacts], bool], limit: float) -> PageFacts:
    """Re-read the page until it is ready or the limit passes; return the last read."""
    deadline = time.monotonic() + min(limit, CONTENT_WAIT_SECONDS)
    facts = None
    while True:
        try:
            facts = read_page(page)
            if ready(facts):
                page.wait_for_timeout(SETTLE_MS)  # let the rest of a menu or grid arrive
                return read_page(page)
        except PlaywrightError as exc:
            # A script-driven redirect can replace the page while it is being read.
            if page.is_closed() or time.monotonic() >= deadline:
                raise
            log.debug("page changed while reading: %s", first_line(exc))
        if time.monotonic() >= deadline and facts is not None:
            return facts
        page.wait_for_timeout(250)


# --- Ranking ---------------------------------------------------------------


def inventory_score(link: Link) -> int:
    """Zero means not a candidate."""
    text, url = words(link.text), url_words(link.url)
    both = f"{text} {url}"
    if USED.search(both) or UNRELATED.search(both) or VIN.search(link.url):
        return 0
    if not NEW.search(both) or not INVENTORY.search(both):
        return 0
    score = 10
    score += 30 if NEW.search(url) else 0
    score += 15 if INVENTORY.search(url) else 0
    score += 15 if NEW.search(text) else 0
    score += 10 if INVENTORY.search(text) else 0
    # Prefer the whole inventory over one model, make or body style.
    score -= 10 if YEAR.search(both) else 0
    score -= 5 * min(urlsplit(link.url).query.count("=") + max(len(text.split()) - 4, 0), 4)
    return max(score, 1)


def vehicle_score(link: Link, inventory_url: str) -> int:
    """Zero means not a candidate."""
    text, url = words(link.text), url_words(link.url)
    path = words(urlsplit(link.url).path)
    # Vehicle cards can hold payment text, and queries payment display settings,
    # so only the path and short labels can mark a link as unrelated.
    label = text if len(text.split()) <= 6 else ""
    if USED.search(url) or UNRELATED.search(path) or UNRELATED.search(label) or USED.search(label):
        return 0
    score = 0
    if VIN.search(link.url):
        score += 50
    if YEAR.search(path) and (NEW.search(path) or INVENTORY.search(path)):
        score += 30
    if score == 0:
        return 0
    score += 10 if DETAIL.search(path) else 0
    score += 10 if YEAR.search(text) else 0
    # Payment and checkout tools often sit on a sibling host.
    score -= 25 if host_of(link.url) != host_of(inventory_url) else 0
    return max(score, 1)


def ranked(links: list[Link], score: Callable[[Link], int], site: str) -> list[Link]:
    """Same-site candidates, best first, one per URL; ties keep page order."""
    scored = [(score(link), link) for link in links if site_of(link.url) == site]
    best: dict[str, Link] = {}
    for points, link in sorted(scored, key=lambda s: -s[0]):
        if points > 0:
            best.setdefault(link.url, link)
    return list(best.values())


def narrower_inventory_links(facts: PageFacts) -> list[Link]:
    """Links from an inventory overview to one model's listing, one step deeper."""
    here = urlsplit(facts.url)
    found: dict[str, Link] = {}
    for link in facts.links:
        parts = urlsplit(link.url)
        both = f"{words(link.text)} {url_words(link.url)}"
        if (
            parts.netloc == here.netloc
            and parts.path.startswith(here.path.rstrip("/") + "/")
            and here.path.strip("/")
            and not USED.search(both)
            and not UNRELATED.search(words(parts.path))
        ):
            found.setdefault(link.url, link)
    return list(found.values())


# --- Checking opened pages -------------------------------------------------


def has_vehicles(facts: PageFacts) -> bool:
    return any(
        vehicle_score(link, facts.url) and site_of(link.url) == site_of(facts.url)
        for link in facts.links
    )


def inventory_problem(facts: PageFacts) -> str | None:
    """Why this page is not a new-vehicle inventory, or None if it is."""
    headline = words(f"{facts.title} {facts.heading}")
    address = url_words(facts.url)
    if USED.search(address) or (USED.search(headline) and not NEW.search(headline)):
        return "page is for used vehicles"
    if not NEW.search(f"{headline} {address}"):
        return "page does not say it lists new vehicles"
    lists_something = (
        has_vehicles(facts)
        or narrower_inventory_links(facts)
        or LISTING_TEXT.search(facts.body)
        or len(PRICE.findall(facts.body)) >= 2
    )
    return None if lists_something else "page has no vehicle listings"


def vehicle_problem(facts: PageFacts, inventory_url: str) -> str | None:
    """Why this page is not one new vehicle's details page, or None if it is."""
    headline = words(f"{facts.title} {facts.heading}")
    address = url_words(facts.url)
    if urldefrag(facts.url).url == urldefrag(inventory_url).url:
        return "link led back to the inventory"
    if USED.search(address) or (USED.search(headline) and not NEW.search(headline)):
        return "page is for a used vehicle"
    if not YEAR.search(f"{headline} {address}"):
        return "page does not name a model year"
    vin = VIN.search(facts.url)
    identified = STOCK_OR_VIN_LABEL.search(facts.body) or (
        vin and vin.group().lower() in facts.body.lower()
    )
    return None if identified else "page shows no VIN or stock number"


# --- Searches --------------------------------------------------------------


class Discovery:
    def __init__(self, page: Page, timeout_seconds: float, rejections: list[Rejection]):
        self._page = page
        self._limit = timeout_seconds
        self._rejections = rejections
        self._site = site_of(page.url)

    def find_inventory(self) -> str:
        """Open the new-vehicle inventory from the current homepage."""
        home = wait_for_content(
            self._page, lambda f: bool(ranked(f.links, inventory_score, self._site)), self._limit
        )
        candidates = ranked(home.links, inventory_score, self._site)
        for link in candidates[:MAX_CANDIDATES]:
            facts = self._open(link, Stage.INVENTORY, lambda f: inventory_problem(f) is None)
            if facts and not self._rejected(Stage.INVENTORY, link, inventory_problem(facts)):
                return facts.url
        raise StageStop(
            Status.INVENTORY_NOT_FOUND,
            f"none of {len(candidates)} candidate links led to a new-vehicle inventory",
        )

    def find_vehicle(self) -> str:
        """Open one vehicle from the current inventory page."""
        listing = wait_for_content(
            self._page,
            lambda f: has_vehicles(f) or bool(narrower_inventory_links(f)),
            self._limit,
        )
        if not has_vehicles(listing) and narrower_inventory_links(listing):
            listing = wait_for_content(
                self._page, has_vehicles, min(self._limit, OVERVIEW_WAIT_SECONDS)
            )
        if not has_vehicles(listing):
            listing = self._open_narrower(listing) or listing
        candidates = ranked(
            listing.links, lambda link: vehicle_score(link, listing.url), self._site
        )
        for link in candidates[:MAX_CANDIDATES]:
            facts = self._open(
                link, Stage.VEHICLE, lambda f: vehicle_problem(f, listing.url) is None
            )
            if facts and not self._rejected(
                Stage.VEHICLE, link, vehicle_problem(facts, listing.url)
            ):
                return facts.url
        raise StageStop(
            Status.VEHICLE_NOT_FOUND,
            f"none of {len(candidates)} candidate links led to a vehicle details page",
        )

    def _open_narrower(self, overview: PageFacts) -> PageFacts | None:
        for link in narrower_inventory_links(overview)[:MAX_CANDIDATES]:
            facts = self._open(link, Stage.VEHICLE, has_vehicles)
            problem = None if facts and has_vehicles(facts) else "listing has no vehicle links"
            if facts and not self._rejected(Stage.VEHICLE, link, problem):
                return facts
        return None

    def _open(
        self, link: Link, stage: Stage, ready: Callable[[PageFacts], bool]
    ) -> PageFacts | None:
        """Open a link. A broken one is recorded and skipped; a block ends the run."""
        try:
            goto(self._page, link.url)
            facts = wait_for_content(self._page, ready, self._limit)
        except StageStop as stop:
            if stop.status is Status.BLOCKED:
                raise
            self._rejected(stage, link, stop.reason)
            return None
        except PlaywrightError as exc:
            if self._page.is_closed():
                raise
            self._rejected(stage, link, first_line(exc))
            return None
        if site_of(facts.url) != self._site:
            self._rejected(stage, link, "redirected to another site")
            return None
        return facts

    def _rejected(self, stage: Stage, link: Link, problem: str | None) -> bool:
        if problem is None:
            return False
        log.info("  rejected %s: %s", link.url, problem)
        self._rejections.append(Rejection(stage, link.url, problem))
        return True
