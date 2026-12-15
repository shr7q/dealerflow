"""Finds the vehicle inquiry form, then (separately) fills and sends it once.

Finding never types anything. Some pages capture fields as they are filled, so
contact details are only typed after the AUTHORIZATION stage has passed.
"""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Frame, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from dealerflow.browser import first_line, goto
from dealerflow.config import Contact
from dealerflow.discovery import CONTENT_WAIT_SECONDS, words
from dealerflow.models import RunResult, StageStop, Status

log = logging.getLogger(__name__)

MAX_OPENERS = 4  # buttons tried to reveal a form
FORM_WAIT_SECONDS = 5.0
LOAD_WAIT_SECONDS = 10.0
SCRIPT_SETTLE_MS = 2_500  # buttons can be visible before their scripts respond
CLICK_TIMEOUT_MS = 5_000
CONTAINERS = "form, dialog, [role=dialog]"
FIELDS = "input:not([type=hidden]), select, textarea"
BUTTONS = "button, input[type=submit], [role=button]"
OPENERS = "a, button, [role=button]"

INQUIRY = re.compile(
    r"\b(availab\w*|inquir\w*|enquir\w*|interested|question|quote|e ?price|best price|"
    r"more info\w*|information|details|about this|contact|message|lead)\b"
)
OTHER_PURPOSE = re.compile(
    r"\b(share|friends?|newsletter|subscribe|sign ?up|sign in|log ?in|password|test ?drive|"
    r"schedule|appointment|service|parts|financ\w*|credit|pre ?qualif\w*|pre ?approv\w*|"
    r"trade|apprais\w*|cash offer|sell|careers?|employment|text me|search|track|alerts?)\b"
)
# "Ask a question" ranks low because on some sites it starts a chat instead.
OPENER_SCORES = (
    (re.compile(r"\b(confirm|check|verify) availability\b"), 50),
    (re.compile(r"\binterested\b|\b[ei]nquir\w*\b"), 45),
    (re.compile(r"\b(request|get|more) (more )?(info|information)\b"), 45),
    (re.compile(r"\b(quote|e ?price|(best|internet|lowest|door|sale|today s) price)\b"), 35),
    (re.compile(r"\b(ask|have) (us )?(a |any )?questions?\b"), 30),
    (re.compile(r"\bget details\b"), 25),
    (re.compile(r"\b(contact|email|message) (us|dealer|seller)\b"), 15),
)
NOT_AN_OPENER = re.compile(r"\b(payments?|lease|call|chat|text|directions|drop|save|60 second)\b")
SEND = re.compile(
    r"\b(submit|send|get|request|confirm|check|ask|contact|inquire|interested)\b"
)
NOT_SEND = re.compile(r"\b(close|cancel|reset|clear|back|next|continue|upload|call)\b")
CONSENT = re.compile(r"\b(agree|consent|receive|opt in|subscribe|offers|marketing|text messages?)\b")
EMAIL_CHOICE = re.compile(r"^(by )?e ?mail( me)?$")  # preferred contact method
IMPLIED_TERMS = re.compile(r"\bby (submitting|clicking|providing|pressing)\b(?! this box)", re.I)
DECLINE_COOKIES = re.compile(r"^\s*(deny|reject|decline)\b|necessary (cookies )?only", re.I)
STATE_ZIP = re.compile(
    r"\b(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|"
    r"S[CD]|T[NX]|UT|V[AT]|W[AIVY])\.?,?\s+(\d{5})(?:-\d{4})?\b"
)

DESCRIBE = """(els, [FIELDS, BUTTONS]) => els.map((el, index) => {
  const shown = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const text = e => (e.innerText || e.value || '').replace(/\\s+/g, ' ').trim();
  const modal = el.closest('dialog, [role=dialog], .modal') || el;
  const byId = id => id ? (el.getRootNode().getElementById?.(id)?.innerText || '') : '';
  return {
    index, is_form: el.tagName === 'FORM', shown: shown(el),
    names: [el.id, el.className, el.getAttribute('name'), modal.id].filter(x => typeof x === 'string').join(' '),
    headings: [...modal.querySelectorAll('h1,h2,h3,h4,h5,legend,.modal-title')].filter(shown).map(text)
      .concat([el, modal].map(e => (e.getAttribute('aria-label') || '') + ' ' + byId(e.getAttribute('aria-labelledby'))))
      .join(' '),
    text: text(el),
    fields: [...el.querySelectorAll(FIELDS)].map((f, i) => ({
      index: i, tag: f.tagName.toLowerCase(), type: f.type || '', value: f.value || '', checked: !!f.checked,
      group: f.name || '',
      options: f.tagName === 'SELECT' ? [...f.options].map(o => [o.value, o.text]) : [],
      label: [...(f.labels || [])].map(text).join(' ') || f.getAttribute('aria-label') || byId(f.getAttribute('aria-labelledby')) || f.placeholder || '',
      hints: [f.name, f.id, f.autocomplete, f.placeholder].filter(Boolean).join(' '),
      required: f.required || f.getAttribute('aria-required') === 'true',
      // Styled checkboxes often hide the input and show only its label.
      shown: !f.disabled && (shown(f) || (['checkbox', 'radio'].includes(f.type) && [...(f.labels || [])].some(shown))),
    })),
    buttons: [...el.querySelectorAll(BUTTONS)].map((b, i) => (
      {index: i, text: text(b) || b.getAttribute('aria-label') || '', submit: b.type === 'submit', shown: shown(b)})),
  };
})"""


@dataclass(frozen=True)
class Field:
    index: int
    kind: str
    required: bool


@dataclass(frozen=True)
class InquiryForm:
    frame: Frame
    index: int
    purpose: str
    fields: tuple[Field, ...]
    submit_index: int
    choices: tuple[tuple[int, str | None], ...]  # "contact me by email"; option for a select
    consents: tuple[tuple[int, str], ...]  # required consent boxes and their wording
    opt_outs: tuple[int, ...]  # pre-ticked marketing boxes to untick
    zip_code: str | None
    implied_terms: bool

    @property
    def container(self) -> Locator:
        return self.frame.locator(CONTAINERS).nth(self.index)


def split_words(value: str) -> str:
    return words(re.sub(r"([a-z])([A-Z])", r"\1 \2", value))


def field_kind(field: dict) -> str | None:
    """Map a field to contact data by what it is called, not only by its type."""
    if field["type"] in ("checkbox", "radio", "file", "password", "submit", "button", "image"):
        return None
    if field["tag"] == "select":  # its label can include every option, such as "Email"
        return None
    name = split_words(f"{field['label']} {field['hints']}")
    if re.search(r"\b(zip|zipcode|postal)\b", name):  # some sites type this as "tel"
        return "zip"
    if field["type"] == "email" or re.search(r"\be ?mail\b", name):
        return "email"
    if field["type"] == "tel" or re.search(r"\b(phone|telephone|mobile|cell)\b", name):
        return "phone"
    if field["tag"] == "textarea":
        return "comments"
    if re.search(r"\b(first|fname|firstname|given)\b", name):
        return "first_name"
    if re.search(r"\b(last|lname|lastname|surname|family)\b", name):
        return "last_name"
    if re.search(r"\b(full |your )?name\b", name) and not re.search(r"\b(company|user)\b", name):
        return "full_name"
    return None


def is_required(field: dict) -> bool:
    return field["required"] or "*" in field["label"]


def form_problem(raw: dict) -> str | None:
    """Why this is not a usable vehicle inquiry form, or None if it is."""
    shown = [f for f in raw["fields"] if f["shown"]]
    kinds = {field_kind(f) for f in shown}
    submit = pick_submit(raw["buttons"])
    if not raw["shown"]:
        return "not visible"
    if any(f["type"] == "password" for f in shown):
        return "asks for a password"
    if not kinds & {"email", "phone"} or not kinds & {"first_name", "full_name"}:
        return "does not ask for a name and an email or phone"
    if submit is None:
        return f"no send button among {[b['text'][:30] for b in raw['buttons'] if b['shown']]}"
    said = split_words(f"{raw['headings']} {submit['text']} {raw['names']}")
    if other := OTHER_PURPOSE.search(said):
        return f"has another purpose ({other.group()!r})"
    if not INQUIRY.search(said):
        return "does not say it is an inquiry"
    return None


def form_score(raw: dict) -> int:
    """How clearly this is a vehicle inquiry. Zero means it is not one."""
    if form_problem(raw):
        return 0
    said = split_words(f"{raw['headings']} {pick_submit(raw['buttons'])['text']}")
    evidence = {m.group() for m in INQUIRY.finditer(said)}
    comments = any(f["shown"] and field_kind(f) == "comments" for f in raw["fields"])
    return 10 + 10 * len(evidence) + 5 * raw["is_form"] + 5 * comments


def pick_submit(buttons: list[dict]) -> dict | None:
    usable = [
        b for b in buttons
        if b["shown"] and SEND.search(words(b["text"])) and not NOT_SEND.search(words(b["text"]))
    ]
    return max(usable, key=lambda b: b["submit"], default=None)


def opener_score(text: str) -> int:
    label = words(text)
    if not label or len(label.split()) > 7:
        return 0
    if OTHER_PURPOSE.search(label) or NOT_AN_OPENER.search(label):
        return 0
    return max((score for pattern, score in OPENER_SCORES if pattern.search(label)), default=0)


def dealer_zip(page: Page) -> str | None:
    """The dealership's ZIP if the page states exactly one; never a guess."""
    structured = page.locator('script[type="application/ld+json"]').all_text_contents()
    found = set(re.findall(r'"postalCode"\s*:\s*"?(\d{5})', " ".join(structured)))
    if not found:
        found = set(STATE_ZIP.findall(page.locator("body").inner_text()))
    return found.pop() if len(found) == 1 else None


# --- Finding ---------------------------------------------------------------


def find_form(
    page: Page, timeout_seconds: float, on_miss: Callable[[str], None] = lambda reason: None
) -> InquiryForm:
    """Return the visible inquiry form, opening it first if a button hides it.

    on_miss is told why each attempt failed, while the page still shows it.
    """
    vehicle_url = page.url
    _decline_cookies(page)
    best = _wait_for_form(page, min(timeout_seconds, CONTENT_WAIT_SECONDS), or_opener=True)
    tried: set[str] = set()
    if best is None:
        _let_scripts_start(page)
    while best is None and len(tried) < MAX_OPENERS:
        opener = _next_opener(page, tried)
        if opener is None:
            break
        text, button = opener
        tried.add(text)
        log.info("  opening %r", text)
        _click_opener(button)
        best = _wait_for_form(page, min(timeout_seconds, FORM_WAIT_SECONDS))
        if best is None:
            on_miss(f"after {text!r}: {_explain(page)}")
        for extra in page.context.pages:
            if extra != page:
                extra.close()
        if best is None:
            goto(page, vehicle_url)  # clear whatever that button opened
            _wait_for_form(page, min(timeout_seconds, FORM_WAIT_SECONDS), or_opener=True)
            _let_scripts_start(page)
    if best is None:
        if not tried:
            on_miss(f"no button to open a form: {_explain(page)}")
        tried_text = ", ".join(sorted(tried)) or "none"
        raise StageStop(
            Status.FORM_NOT_FOUND, f"no vehicle inquiry form (buttons tried: {tried_text})"
        )
    return _plan(page, *best)


def _explain(page: Page) -> str:
    """What was on the page instead of a usable form."""
    forms = [
        f"{' '.join(raw['headings'].split())[:50] or 'untitled'!r} {form_problem(raw)}"
        for _, raw in _visible_forms(page)
        if raw["shown"] and any(f["shown"] for f in raw["fields"])
    ]
    frames = sorted({urlsplit(f.url).netloc for f in page.frames[1:]} - {""})
    links = page.locator("a[href]").evaluate_all(
        "els => els.filter(e => e.getClientRects().length).map(e => [e.innerText.trim(), e.href])"
    )
    away = [f"{text!r} -> {url[:100]}" for text, url in links if opener_score(text)]
    return (
        f"page {page.url[:100]}; tabs {len(page.context.pages)}; forms: {forms[:6]}; "
        f"frames: {frames[:12]}; inquiry links: {away[:4]}"
    )


def _visible_forms(page: Page) -> list[tuple[Frame, dict]]:
    found = []
    for frame in page.frames:
        try:
            if frame != page.main_frame and not frame.frame_element().is_visible():
                continue
            raws = frame.locator(CONTAINERS).evaluate_all(DESCRIBE, [FIELDS, BUTTONS])
        except PlaywrightError as exc:  # frames come and go while a page loads
            log.debug("frame skipped: %s", first_line(exc))
            continue
        found += [(frame, raw) for raw in raws]
    return found


def _best_form(page: Page) -> tuple[Frame, dict] | None:
    best = max(_visible_forms(page), key=lambda f: form_score(f[1]), default=None)
    return best if best and form_score(best[1]) else None


def _wait_for_form(page: Page, limit: float, or_opener: bool = False):
    deadline = time.monotonic() + limit
    while True:
        if _best_form(page):
            page.wait_for_timeout(500)  # let a dialog finish rendering
            if best := _best_form(page):
                return best
        if time.monotonic() >= deadline or (or_opener and _next_opener(page, set())):
            return None
        page.wait_for_timeout(250)


def _let_scripts_start(page: Page) -> None:
    try:
        page.wait_for_load_state("load", timeout=LOAD_WAIT_SECONDS * 1000)
    except PlaywrightTimeout:
        log.debug("page still loading; continuing")
    page.wait_for_timeout(SCRIPT_SETTLE_MS)


def _next_opener(page: Page, tried: set[str]) -> tuple[str, Locator] | None:
    buttons = page.locator(OPENERS)
    raw = buttons.evaluate_all(
        """els => els.map((e, i) => {
          const href = e.getAttribute('href') || '';
          // Only buttons that act on this page; the inquiry must come from here.
          // Links that leave are skipped, but a <button> never navigates by its href;
          // some sites use one there to name the form it opens.
          const local = e.tagName === 'BUTTON' || !href || href.startsWith('#') || href.toLowerCase().startsWith('javascript:');
          return [i, (e.innerText || e.getAttribute('aria-label') || '').trim(),
                  local && e.getClientRects().length > 0, /form/i.test(href)];
        })"""
    )
    options = [
        (opener_score(text) + (30 if names_form else 0), -i, words(text))
        for i, text, usable, names_form in raw
        if usable and opener_score(text) and words(text) not in tried
    ]
    score, position, text = max(options, default=(0, 0, ""))
    return (text, buttons.nth(-position)) if score else None


def _click_opener(button: Locator) -> None:
    try:
        button.click(timeout=CLICK_TIMEOUT_MS)
    except PlaywrightError as exc:
        # Usually a banner lying over the button. This click sends nothing.
        log.debug("plain click failed: %s", first_line(exc))
        try:
            button.dispatch_event("click", timeout=CLICK_TIMEOUT_MS)
        except PlaywrightError as again:
            log.debug("button not usable: %s", first_line(again))


def _decline_cookies(page: Page) -> None:
    button = page.get_by_role("button", name=DECLINE_COOKIES).first
    try:
        if button.is_visible():
            button.click(timeout=CLICK_TIMEOUT_MS)
    except PlaywrightError as exc:
        log.debug("cookie banner left alone: %s", first_line(exc))


def _plan(page: Page, frame: Frame, raw: dict) -> InquiryForm:
    """Decide every value now, so problems surface before anything is typed."""
    fields, kinds, opt_outs, consents = [], set(), [], []
    choices: dict[int, str | None] = {}
    zip_code = None
    shown = [f for f in raw["fields"] if f["shown"]]
    for field in shown:
        kind, required = field_kind(field), is_required(field)
        label = " ".join((field["label"] or field["hints"]).split())[:80]
        if field["type"] == "checkbox":
            if required and not field["checked"]:
                # Only consent may be given, never another declaration.
                if not CONSENT.search(words(field["label"])):
                    raise StageStop(Status.VALIDATION_FAILED, f"form requires ticking: {label}")
                consents.append((field["index"], " ".join(field["label"].split())[:300]))
            if field["checked"] and not required and CONSENT.search(words(label)):
                opt_outs.append(field["index"])
        elif field["type"] == "radio":
            group = [f for f in shown if f["type"] == "radio" and f["group"] == field["group"]]
            if not any(is_required(f) for f in group) or any(f["checked"] for f in group):
                continue
            by_email = next((f["index"] for f in group if EMAIL_CHOICE.match(words(f["label"]))), None)
            if by_email is not None:
                choices[by_email] = None
            else:
                raise StageStop(Status.VALIDATION_FAILED, f"form requires a choice: {label}")
        elif kind == "zip":
            if required:
                zip_code = dealer_zip(page)
                if zip_code is None:
                    raise StageStop(
                        Status.VALIDATION_FAILED,
                        "ZIP is required but the dealership's ZIP is not clear from the page",
                    )
                fields.append(Field(field["index"], kind, True))
        elif kind and (required or (kind not in kinds and kind != "comments")):
            fields.append(Field(field["index"], kind, required))
            kinds.add(kind)
        elif kind is None and required and not field["value"]:
            by_email = next((v for v, t in field["options"] if EMAIL_CHOICE.match(words(t))), None)
            if by_email is not None:
                choices[field["index"]] = by_email
                continue
            raise StageStop(Status.VALIDATION_FAILED, f"required field not understood: {label}")
    submit = pick_submit(raw["buttons"])
    return InquiryForm(
        frame=frame,
        index=raw["index"],
        purpose=" ".join(f"{raw['headings']} [{submit['text']}]".split())[:120],
        fields=tuple(fields),
        submit_index=submit["index"],
        choices=tuple(choices.items()),
        consents=tuple(consents),
        opt_outs=tuple(opt_outs),
        zip_code=zip_code,
        implied_terms=bool(IMPLIED_TERMS.search(raw["text"])),
    )


# --- Sending ---------------------------------------------------------------


def fill_form(form: InquiryForm, contact: Contact) -> None:
    values = {
        "first_name": contact.first_name,
        "last_name": contact.last_name,
        "full_name": f"{contact.first_name} {contact.last_name}",
        "phone": contact.phone,
        "email": contact.email,
        "zip": form.zip_code or "",
        "comments": "Is this vehicle available?",
    }
    inputs = form.container.locator(FIELDS)
    for field in form.fields:
        _type(inputs.nth(field.index), field.kind, values[field.kind])
    for index, option in form.choices:
        if option is None:
            inputs.nth(index).evaluate("e => e.click()")  # the real radio is often hidden
        else:
            inputs.nth(index).select_option(option)
    for index, _ in form.consents:
        inputs.nth(index).evaluate("e => { if (!e.checked) e.click(); }")
        if not inputs.nth(index).is_checked():
            raise StageStop(Status.VALIDATION_FAILED, "required consent box did not stay ticked")
    for index in form.opt_outs:
        inputs.nth(index).evaluate("e => { if (e.checked) e.click(); }")


def _type(box: Locator, kind: str, value: str) -> None:
    def accepted() -> bool:
        actual = box.input_value()
        if kind == "phone":  # sites reformat numbers as they are typed
            return re.sub(r"\D", "", actual)[-10:] == re.sub(r"\D", "", value)[-10:]
        return actual.strip() == value

    box.fill(value)
    if not accepted():
        box.fill("")
        box.press_sequentially(re.sub(r"\D", "", value) if kind == "phone" else value, delay=30)
        if not accepted():
            raise StageStop(Status.VALIDATION_FAILED, f"{kind} field did not keep its value")


def send_once(form: InquiryForm, result: RunResult) -> None:
    """Press submit at most once per run. Nothing here is ever retried."""
    if result.submission_attempted:
        raise RuntimeError("a submission was already attempted in this run")
    if _visible_captcha(form.container):
        raise StageStop(Status.BLOCKED, "form requires a CAPTCHA")
    valid = form.container.evaluate("e => e.tagName !== 'FORM' || e.noValidate || e.checkValidity()")
    if not valid:
        raise StageStop(Status.VALIDATION_FAILED, "form reports invalid or missing values")
    button = form.container.locator(BUTTONS).nth(form.submit_index)
    covered = False
    try:
        button.click(trial=True, timeout=CLICK_TIMEOUT_MS)  # checks only; does not click
    except PlaywrightError:
        # A promotion may have opened over the form. A CAPTCHA is never worked around.
        if _visible_captcha(form.frame.page):
            raise StageStop(Status.BLOCKED, "a CAPTCHA is in the way of the form") from None
        covered = button.is_visible() and button.is_enabled()
        if not covered:
            raise StageStop(Status.VALIDATION_FAILED, "submit button cannot be pressed") from None
        log.info("  something covers the submit button; pressing it directly")
    result.submission_attempted = True  # set first: a failed click may still have sent
    if covered:
        button.dispatch_event("click", timeout=CLICK_TIMEOUT_MS)
    else:
        button.click(timeout=CLICK_TIMEOUT_MS, no_wait_after=True)


def _visible_captcha(where: Locator | Page) -> bool:
    """A checkbox or puzzle the visitor must solve; invisible widgets do not count."""
    widgets = where.locator(
        'iframe[src*="recaptcha"]:not([src*="size=invisible"]), iframe[src*="hcaptcha.com"]:not([src*="size=invisible"]), '
        'iframe[src*="challenges.cloudflare.com"]'
    )
    return any(widget.is_visible() for widget in widgets.all())
