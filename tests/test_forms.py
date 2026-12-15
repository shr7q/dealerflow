import pytest

from dealerflow import forms
from dealerflow.config import FIXTURE_CONTACT, LiveConfig, Settings, build_settings
from dealerflow.forms import field_kind, opener_score, send_once
from dealerflow.models import RunResult, Mode, Stage, Status
from dealerflow.workflow import HANDLERS, run

CAR = "/new/2026-example-roadster-1"
NAMES = '<input name="FirstName" aria-label="First name" required><input name="LastName" aria-label="Last name" required>'
EMAIL = '<input type="email" name="Email" aria-label="Email" required>'


def form(extra="", heading="Ask about this vehicle", button="Send inquiry", attrs=""):
    return (
        f'<form method="post" action="/inquiry" {attrs}><h2>{heading}</h2>{NAMES}{EMAIL}{extra}'
        f"<button>{button}</button></form>"
    )


@pytest.fixture
def inquire(site, tmp_path, monkeypatch):
    """Runs the whole flow against a vehicle page with the given body."""
    monkeypatch.setattr(forms, "FORM_WAIT_SECONDS", 1.5)
    monkeypatch.setattr(forms, "SCRIPT_SETTLE_MS", 300)
    monkeypatch.setattr(forms, "CONTENT_WAIT_SECONDS", 2.0)

    def go(body, **kwargs):
        page = f"<!doctype html><title>New 2026 Example Roadster</title><h1>New 2026 Example Roadster</h1>Stock #: EX0001 {body}"
        site.overrides[CAR] = (200, {}, page)
        return run(build_settings(site.url, output_dir=tmp_path, timeout_seconds=5, **kwargs))

    return go


@pytest.mark.parametrize(
    "label, hints, type_, kind",
    [
        ("*First Name:", "FirstName", "text", "first_name"),
        ("", "lname", "text", "last_name"),
        ("Your Name", "", "text", "full_name"),
        ("Zip Code", "Zip", "tel", "zip"),
        ("", "email_address", "text", "email"),
        ("", "(123) 456-7890 phone_number", "text", "phone"),
        ("Company name", "", "text", None),
        ("I agree to receive email", "", "checkbox", None),
    ],
)
def test_field_kinds(label, hints, type_, kind):
    assert field_kind({"label": label, "hints": hints, "type": type_, "tag": "input"}) == kind


def test_opener_ranking():
    assert opener_score("CONFIRM AVAILABILITY") > opener_score("Request Best Price") > 0
    assert opener_score("Ask a Question") > opener_score("Contact Us") > 0
    for other in ("Track Price", "Get Cash Offer Now", "Get Pre-Qualified", "Schedule Test Drive",
                  "RECENT PRICE DROP! Click to Open", "60-SECOND QUOTE", "Text Us", ""):
        assert opener_score(other) == 0


def test_inline_form_is_sent_once(site, inquire):
    result = inquire(form('<input type="tel" name="Phone" aria-label="Phone">'))
    assert site.submissions == [
        {"FirstName": "Synthetic", "LastName": "Person", "Email": "synthetic@example.test", "Phone": "555-555-0100"}
    ]
    assert (result.stage, result.status) == (Stage.VERIFICATION, Status.CONFIRMED)
    assert result.submission_attempted


def test_dry_run_types_and_sends_nothing(site, inquire):
    spy = "<script>addEventListener('input', () => fetch('/inquiry', {method:'POST', body:'typed=1'}), true)</script>"
    result = inquire(form() + spy, dry_run=True)
    assert result.status is Status.DRY_RUN_COMPLETE
    assert site.submissions == [] and not result.submission_attempted


MODAL = (
    "<button onclick=\"m.style.display='block'\">Confirm Availability</button>"
    f'<div id="m" role="dialog" style="display:none"><h3>Confirm Availability</h3>{form(heading="")}</div>'
)


def test_form_in_a_dialog(site, inquire):
    inquire(MODAL)
    assert len(site.submissions) == 1


def test_cookie_banner_is_declined(site, inquire):
    banner = (
        '<div id="b" style="position:fixed;inset:0;background:#fff">'
        "<button onclick=\"fetch('/inquiry',{method:'POST',body:'accepted=1'})\">Allow all cookies</button>"
        '<button onclick="b.remove()">Deny targeting cookies</button></div>'
    )
    inquire(MODAL + banner)
    assert len(site.submissions) == 1 and "accepted" not in site.submissions[0]


def test_opener_works_under_an_overlay(inquire):
    overlay = '<div style="position:fixed;inset:0;background:#fff8"></div>'
    assert inquire(MODAL + overlay, dry_run=True).status is Status.DRY_RUN_COMPLETE


def test_useless_opener_is_followed_by_the_next(site, inquire):
    inquire(
        "<button>Check Availability</button>"
        "<button onclick=\"m.style.display='block'\">Request Best Price</button>"
        f'<div id="m" style="display:none">{form(button="Get Quote")}</div>'
    )
    assert len(site.submissions) == 1


def test_button_that_names_its_form_beats_a_chat_button(site, inquire):
    # Seen on public sites: "Confirm Availability" opened a chat; the form was elsewhere.
    inquire(
        "<a href='#' onclick=\"fetch('/inquiry', {method:'POST', body:'chat=1'})\">Confirm Availability</a>"
        "<button href='/eprice-form.htm?id=1' onclick=\"m.style.display='block'\">Get Today's Price</button>"
        f'<div id="m" style="display:none">{form()}</div>'
    )
    assert len(site.submissions) == 1 and "chat" not in site.submissions[0]


def test_opener_waits_for_slow_scripts(site, inquire):
    # The button is visible at once but does nothing until a slow script has run.
    site.overrides["/slow.js"] = (200, {}, "b.onclick = () => { m.style.display = 'block' }")
    inquire(
        f'<button id="b">Check Availability</button><div id="m" style="display:none">{form()}</div>'
        "<script>addEventListener('load', () => setTimeout(() => {"
        "const s = document.createElement('script'); s.src = '/slow.js'; document.body.append(s)}, 50))</script>"
    )
    assert len(site.submissions) == 1


def test_send_button_can_say_interested(site, inquire):
    inquire(form(heading="", button="I'm Interested"))
    assert len(site.submissions) == 1


def test_form_in_iframe(site, inquire):
    site.overrides["/widget"] = (200, {}, form())
    inquire('<iframe src="/widget" width="600" height="400"></iframe>')
    assert len(site.submissions) == 1


def test_lookalike_forms_are_ignored(site, inquire):
    marker = '<input type="hidden" name="which" value="inquiry">'
    others = (
        form(heading="Join our newsletter", button="Subscribe")
        + form(heading="Schedule a test drive", button="Submit")
        + form(heading="Send to a friend", button="Send")
        + form(heading="Apply for credit", button="Submit")
    )
    inquire(others + form(marker))
    assert [s["which"] for s in site.submissions] == ["inquiry"]


def test_only_lookalikes_means_form_not_found(site, inquire):
    result = inquire(form(heading="Schedule service", button="Submit"))
    assert (result.stage, result.status) == (Stage.FORM, Status.FORM_NOT_FOUND)
    assert site.submissions == []


ZIP = '<input type="tel" name="Zip" aria-label="Zip code" required>'


@pytest.mark.parametrize(
    "address, expected",
    [
        ('<script type="application/ld+json">{"postalCode": "60540"}</script>', "60540"),
        ("<footer>1 Example St, Naperville, IL 60540</footer>", "60540"),
        ("<footer>Naperville, IL 60540 and Elgin, IL 60120</footer>", None),
        ("", None),
    ],
)
def test_required_zip(site, inquire, address, expected):
    result = inquire(form(ZIP) + address)
    if expected:
        assert site.submissions[0]["Zip"] == expected
    else:
        assert (result.stage, result.status) == (Stage.FORM, Status.VALIDATION_FAILED)
        assert site.submissions == []


@pytest.mark.parametrize(
    "extra, reason",
    [
        ('<label><input type="checkbox" name="age" required> I certify that I own a trade-in</label>', "requires ticking"),
        ('<label>*Timeframe <select name="when"><option value="">Pick</option><option>Now</option></select></label>', "not understood"),
        ('<label><input type="radio" name="how" required> Phone</label>', "requires a choice"),
    ],
)
def test_unanswerable_required_fields_stop_the_run(site, inquire, extra, reason):
    result = inquire(form(extra))
    assert result.status is Status.VALIDATION_FAILED
    assert reason in result.failure_reason
    assert site.submissions == []


CONSENT_BOX = '<label><input type="checkbox" name="sms" aria-required="true"> I agree to receive texts</label>'


def test_required_consent_is_ticked_and_reported(site, inquire):
    result = inquire(form(CONSENT_BOX))
    assert site.submissions[0]["sms"] == "on"
    assert result.consents_given == ["I agree to receive texts"]


def test_required_consent_needs_permission_in_live_config(site, tmp_path):
    live = LiveConfig("Synthetic Approver", frozenset({"*"}), FIXTURE_CONTACT)
    page = f"<title>New 2026 Roadster</title><h1>New 2026 Roadster</h1>Stock #: 1 {form(CONSENT_BOX)}"
    site.overrides[CAR] = (200, {}, page)
    # Live mode is forced here, but the page is still the local fixture.
    settings = Settings(site.url, Mode.AUTHORIZED_LIVE, timeout_seconds=5, output_dir=tmp_path, live=live)
    result = run(settings)
    assert result.status is Status.VALIDATION_FAILED and "requires consent" in result.failure_reason
    assert site.submissions == [] and result.consents_given == []


@pytest.mark.parametrize(
    "control",
    [
        '<label><input type="radio" name="how" value="p" required> Phone</label>'
        '<label><input type="radio" name="how" value="e" required> Email</label>',
        '<label>Preferred contact* <select name="how"><option value="">Pick</option>'
        '<option value="p">Phone</option><option value="e">Email</option></select></label>',
    ],
)
def test_required_contact_preference_is_email(site, inquire, control):
    inquire(form(control))
    assert site.submissions[0]["how"] == "e"


def test_missed_forms_are_explained(inquire):
    result = inquire(f"<button>Check Availability</button>{form(heading='Schedule service', button='Submit')}")
    (miss,) = result.rejected_candidates
    assert "after 'check availability'" in miss.reason and "another purpose ('schedule')" in miss.reason
    assert any("form-miss" in path for path in result.artifacts)


def test_optional_marketing_consent_is_unticked(site, inquire):
    inquire(form('<label><input type="checkbox" name="sms" checked> I agree to receive offers</label>'))
    assert len(site.submissions) == 1 and "sms" not in site.submissions[0]


def test_phone_mask(site, inquire):
    mask = (
        '<input type="tel" name="Phone" aria-label="Phone" oninput="let d=this.value.replace(/\\D/g,\'\').slice(0,10);'
        "this.value=d.length>6?`(${d.slice(0,3)}) ${d.slice(3,6)}-${d.slice(6)}`:d\">"
    )
    inquire(form(mask))
    assert site.submissions[0]["Phone"] == "(555) 555-0100"


def test_visible_captcha_blocks_before_sending(site, inquire):
    result = inquire(form('<iframe src="/recaptcha/anchor?size=normal" width="300" height="80"></iframe>'))
    assert (result.stage, result.status) == (Stage.SUBMISSION, Status.BLOCKED)
    assert site.submissions == [] and not result.submission_attempted


def test_invisible_captcha_does_not_block(site, inquire):
    inquire(form('<iframe src="/recaptcha/anchor?size=invisible" width="300" height="80"></iframe>'))
    assert len(site.submissions) == 1


COVER = '<div style="position:fixed;inset:0;background:#fff8">{}</div>'


def test_promotion_over_the_submit_button(site, inquire):
    assert inquire(form() + COVER.format("Win a gift card")).status is Status.CONFIRMED
    assert len(site.submissions) == 1


def test_captcha_over_the_submit_button_is_not_worked_around(site, inquire):
    captcha = '<iframe src="/recaptcha/anchor?size=normal" width="300" height="80"></iframe>'
    result = inquire(form() + COVER.format(captcha))
    assert result.status is Status.BLOCKED
    assert site.submissions == [] and not result.submission_attempted


def test_disabled_submit_button_is_not_forced(site, inquire):
    page = form().replace("<button", "<button disabled")
    result = inquire(page)
    assert result.status is not Status.CONFIRMED
    assert site.submissions == [] and not result.submission_attempted


def test_second_send_is_refused():
    result = RunResult("id", Mode.FIXTURE, "http://localhost", submission_attempted=True)
    with pytest.raises(RuntimeError):
        send_once(None, result)


def test_failure_after_sending_is_unconfirmed_and_not_repeated(site, tmp_path):
    def crash(ctx):
        raise RuntimeError("lost the page")

    settings = build_settings(site.url, output_dir=tmp_path, timeout_seconds=5)
    result = run(settings, HANDLERS | {Stage.VERIFICATION: crash})
    assert result.status is Status.SUBMITTED_UNCONFIRMED
    assert len(site.submissions) == 1


@pytest.mark.parametrize(
    "text, implied",
    [("By submitting this form you agree to our terms", True), ("By clicking this box, I agree to texts", False)],
)
def test_implied_terms_are_not_confused_with_an_opt_in(text, implied):
    assert bool(forms.IMPLIED_TERMS.search(text)) is implied
