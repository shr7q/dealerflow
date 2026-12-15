import pytest

from dealerflow import verification
from dealerflow.config import FIXTURE_CONTACT, build_settings
from dealerflow.models import Status
from dealerflow.verification import receipt_in, redact
from dealerflow.workflow import run

CAR = "/new/2026-example-roadster-1"


@pytest.mark.parametrize(
    "text",
    [
        "We have received your inquiry and will contact you shortly.",
        "Thank you for your interest!",
        "Thanks for contacting Example Motors.",
        "Thank you! A representative will be in touch soon.",
        "Your request has been successfully submitted.",
        "Message sent",
    ],
)
def test_receipts(text):
    assert receipt_in([text])


@pytest.mark.parametrize(
    "text",
    [
        "Thank you",
        "Success!",
        "Thank you for visiting our site",
        "Thank you for subscribing to our newsletter",
        "Your message could not be sent.",
        "We were unable to process your request. It was not submitted.",
        "Once your request is received we will contact you",
        "By submitting this form you agree that a dealer will contact you",
        "Thanks for reaching out! How can we help?",
        "A representative will contact you",
    ],
)
def test_not_receipts(text):
    assert receipt_in([text]) is None


def test_redaction():
    text = redact("Thanks Synthetic! We will call (555) 555-0100 or write synthetic@example.test", FIXTURE_CONTACT)
    assert text == "Thanks [name]! We will call ([phone] or write [email]"


@pytest.fixture
def outcome(site, tmp_path, monkeypatch):
    """Sends a script-driven form; `script` is what the page does afterwards."""
    monkeypatch.setattr(verification, "RECEIPT_WAIT_SECONDS", 3.0)

    def go(script, before="", status=200):
        page = f"""<!doctype html><title>New 2026 Example Roadster</title>
            <h1>New 2026 Example Roadster</h1>Stock #: EX0001 {before}
            <form id="f"><h2>Ask about this vehicle</h2>
            <input aria-label="First name"><input aria-label="Last name"><input type="email" aria-label="Email">
            <button>Send inquiry</button></form><div id="out"></div>
            <script>f.onsubmit = async e => {{ e.preventDefault();
              await fetch('/inquiry', {{method: 'POST', body: 'x=1', redirect: 'manual'}}); {script} }}</script>"""
        site.overrides[CAR] = (200, {}, page)
        result = run(build_settings(site.url, output_dir=tmp_path, timeout_seconds=5))
        # Whatever the outcome, exactly one inquiry was sent.
        assert len(site.submissions) == 1 and result.submission_attempted
        return result

    return go


def test_delayed_receipt(outcome):
    result = outcome("setTimeout(() => out.textContent = 'Thank you for your inquiry.', 1500)")
    assert result.status is Status.CONFIRMED
    assert result.receipt_evidence == "Thank you for your inquiry."


def test_receipt_in_iframe(site, outcome):
    site.overrides["/done"] = (200, {}, "<p>Your request has been received.</p>")
    assert outcome("out.innerHTML = '<iframe src=/done></iframe>'").status is Status.CONFIRMED


@pytest.mark.parametrize(
    "script",
    [
        "",  # HTTP 200 and nothing else
        "f.remove()",
        "out.textContent = 'Success!'",
        "out.textContent = 'Thank you for subscribing to our newsletter'",
        "out.textContent = 'Something went wrong. Your request was not sent.'",
    ],
)
def test_no_acknowledgement_is_unconfirmed(outcome, script):
    result = outcome(script)
    assert result.status is Status.SUBMITTED_UNCONFIRMED
    assert result.receipt_evidence is None


def test_text_present_before_submitting_is_not_a_receipt(outcome):
    result = outcome("f.remove()", before="<p>Thank you for your inquiry.</p>")
    assert result.status is Status.SUBMITTED_UNCONFIRMED


def test_site_rejection(outcome):
    result = outcome("out.textContent = 'Please enter a valid phone number'")
    assert result.status is Status.VALIDATION_FAILED
    assert "valid phone number" in result.failure_reason


def test_challenge_after_sending(site, outcome):
    site.overrides["/check"] = (403, {}, "<title>Just a moment...</title>")
    assert outcome("location = '/check'").status is Status.BLOCKED


def test_failed_captcha_check_is_blocked(outcome):
    result = outcome("out.textContent = 'There is an error with the reCAPTCHA. Please try again.'")
    assert result.status is Status.BLOCKED
    assert "reCAPTCHA" in result.failure_reason


def test_standing_captcha_notice_is_not_a_block(outcome):
    result = outcome("out.textContent = 'This site is protected by reCAPTCHA.'")
    assert result.status is Status.SUBMITTED_UNCONFIRMED
