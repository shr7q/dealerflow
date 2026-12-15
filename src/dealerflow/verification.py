"""Decides whether the site acknowledged the inquiry.

Only text that appeared after submitting counts, and it must acknowledge the
inquiry itself. A vanished form, a new page or a bare "Thank you" is not enough.
"""

import re
import time

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from dealerflow.browser import CHALLENGE_TITLES
from dealerflow.config import Contact
from dealerflow.models import StageStop, Status

RECEIPT_WAIT_SECONDS = 20.0
REJECTION_GRACE_SECONDS = 3.0  # a message may flash before the real outcome

THING = r"(inquiry|enquiry|request|message|information|info|submission|form|question|details)"
THANKS = re.compile(r"\b(thank you|thanks)\b", re.I)
THANKS_FOR_INQUIRY = re.compile(
    rf"\b(thank you|thanks)\b.{{0,30}}\bfor\b.{{0,25}}\b({THING[1:-1]}|interest|contacting|reaching out|submitting)\b",
    re.I,
)
RECEIVED = re.compile(
    rf"\b{THING}\b(\W+\w+){{0,4}}?\W+(received|submitted|sent)\b"
    rf"|\b(received|submitted|sent)\b(\W+\w+){{0,2}}?\W+{THING}\b|\bsuccessfully (sent|submitted)\b",
    re.I,
)
FOLLOW_UP = re.compile(
    r"\b(will|'ll|’ll)\b.{0,30}\b(contact|touch|reach|respond|reply|get back|follow)\b", re.I
)
NOT_A_RECEIPT = re.compile(
    r"\b(not|unable|fail\w*|errors?|could ?n[o'’]t|cannot|can['’]t|problem|wrong|once|after|when|if|before|"
    r"until|by|newsletter|subscri\w*|sign(ed|ing) up|how (can|may) (we|i)|chat)\b",
    re.I,
)
REJECTED = re.compile(
    r"\b(please (enter|select|provide|correct|complete|fill)|is required|required field|"
    r"(is )?(invalid|not valid)|must be)\b",
    re.I,
)
# Not the standing "protected by reCAPTCHA" notice, only a failed check.
CAPTCHA_FAILED = re.compile(
    r"captcha\b.{0,60}\b(errors?|fail\w*|invalid|try again|incorrect|expired)\b"
    r"|\b(errors?|fail\w*|invalid|incorrect|expired)\b.{0,60}captcha\b",
    re.I,
)
CHALLENGE_FRAMES = 'iframe[src*="recaptcha"][src*="bframe"], iframe[src*="hcaptcha.com"][src*="challenge"]'


def visible_lines(page: Page) -> list[str]:
    """Visible text of every tab and visible frame, one entry per line."""
    lines = []
    for tab in page.context.pages:
        for frame in tab.frames:
            try:
                if frame != tab.main_frame and not frame.frame_element().is_visible():
                    continue
                text = frame.locator("body").inner_text(timeout=2_000)
            except PlaywrightError:  # navigating or removed; the next read will see it
                continue
            lines += [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    return lines


def receipt_in(lines: list[str]) -> str | None:
    """The acknowledging text, if these lines contain one."""
    sentences = [
        s.strip() for line in lines for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()
    ]
    usable = [s if not NOT_A_RECEIPT.search(s) else "" for s in sentences]
    for i, sentence in enumerate(usable):
        if THANKS_FOR_INQUIRY.search(sentence) or RECEIVED.search(sentence):
            # A question straight after is a chat greeting, not a receipt.
            if not (i + 1 < len(sentences) and sentences[i + 1].endswith("?")):
                return sentence
        if THANKS.search(sentence):
            nearby = " ".join(usable[i : i + 3])
            if FOLLOW_UP.search(nearby):
                return nearby.strip()
    return None


def verify_receipt(page: Page, before: list[str], contact: Contact, timeout_seconds: float) -> str:
    """Return redacted receipt text, or stop with the most specific other outcome."""
    known = set(before)
    started = time.monotonic()
    deadline = started + min(timeout_seconds, RECEIPT_WAIT_SECONDS)
    rejected_at = None
    rejection = None
    while True:
        fresh = [line for line in visible_lines(page) if line not in known]
        if receipt := receipt_in(fresh):
            return redact(receipt, contact)[:300]
        rejection = next(
            (line for line in fresh if CAPTCHA_FAILED.search(line) or REJECTED.search(line)), None
        )
        now = time.monotonic()
        rejected_at = (rejected_at or now) if rejection else None
        if now >= deadline or (rejected_at and now - rejected_at >= REJECTION_GRACE_SECONDS):
            break
        page.wait_for_timeout(300)
    if _challenged(page):
        raise StageStop(Status.BLOCKED, "site answered the submission with a challenge")
    if rejection:
        blocked = "captcha" in rejection.lower()
        raise StageStop(
            Status.BLOCKED if blocked else Status.VALIDATION_FAILED,
            f"site rejected the form: {redact(rejection, contact)[:200]}",
        )
    raise StageStop(
        Status.SUBMITTED_UNCONFIRMED, "submit was pressed but the site showed no acknowledgement"
    )


def _challenged(page: Page) -> bool:
    try:
        title = page.title().lower()
        return any(marker in title for marker in CHALLENGE_TITLES) or any(
            frame.is_visible() for frame in page.locator(CHALLENGE_FRAMES).all()
        )
    except PlaywrightError:
        return False


def redact(text: str, contact: Contact) -> str:
    digits = re.sub(r"\D", "", contact.phone)
    text = re.sub(r"\D{0,2}".join(digits), "[phone]", text) if digits else text
    text = re.sub(re.escape(contact.email), "[email]", text, flags=re.I)
    for name in (contact.first_name, contact.last_name):
        text = re.sub(rf"\b{re.escape(name)}\b", "[name]", text, flags=re.I)
    return text
