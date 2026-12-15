import json
from pathlib import Path

import pytest

from dealerflow.cli import main
from dealerflow.config import ConfigError, build_settings, validate_url
from dealerflow.models import Mode

LIVE = {
    "authorized": True,
    "authorized_by": "Synthetic Approver",
    "approved_hosts": ["www.dealer.example"],
    "contact": {
        "first_name": "Synthetic",
        "last_name": "Person",
        "phone": "555-0100",
        "email": "synthetic@example.test",
    },
}


@pytest.fixture
def live_file(tmp_path):
    def write(**changes):
        path = tmp_path / "live.json"
        path.write_text(json.dumps(LIVE | changes))
        return path

    return write


@pytest.mark.parametrize(
    "url",
    ["", "dealer", "ftp://dealer.example", "file:///etc/hosts", "https://", "https://nodots",
     "https://a b.example", "https://dealer.example:99999", "https://[bad", "https://u:secret@dealer.example"],
)
def test_bad_urls_exit_1_without_echoing_input(url, capsys):
    assert main([url]) == 1
    assert "secret" not in capsys.readouterr().err


@pytest.mark.parametrize("url", ["https://dealer.example", "http://www.dealer.example:8080/a?b=c", "http://localhost:1"])
def test_good_urls(url):
    assert validate_url(f" {url} ") == url


def test_scheme_is_optional():
    assert validate_url("www.dealer.example") == "https://www.dealer.example"


def test_shipped_example_is_ready_to_copy():
    example = Path(__file__).parents[1] / "dealerflow.live.example.json"
    settings = build_settings("https://any.example", live_config_path=example)
    assert settings.mode is Mode.AUTHORIZED_LIVE and settings.live.accept_required_consent


@pytest.mark.parametrize("argv", [[], ["https://dealer.example", "--timeout", "0"], ["https://dealer.example", "--timeout", "nan"]])
def test_usage_errors_exit_1_not_2(argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 1


def test_mode_selection(tmp_path, live_file):
    def mode(url, path, **kwargs):
        return build_settings(url, live_config_path=path, **kwargs).mode

    live = live_file()
    assert mode("https://dealer.example", tmp_path / "absent.json") is Mode.DRY_RUN
    assert mode("https://dealer.example", live) is Mode.AUTHORIZED_LIVE
    assert mode("https://dealer.example", live, dry_run=True) is Mode.DRY_RUN
    assert mode("https://other.example", live) is Mode.DRY_RUN
    assert mode("https://other.example", live_file(approved_hosts=["*"])) is Mode.AUTHORIZED_LIVE
    # Loopback can never be live, even with a wildcard.
    assert mode("http://127.0.0.1:1", live) is Mode.FIXTURE


@pytest.mark.parametrize(
    "changes",
    [{"authorized": False}, {"authorized": "true"}, {"approved_hosts": []}, {"authorized_by": ""}, {"contact": {}}],
)
def test_invalid_live_config_is_rejected(live_file, changes):
    with pytest.raises(ConfigError):
        build_settings("https://dealer.example", live_config_path=live_file(**changes))


def test_contact_values_are_hidden_in_repr(live_file):
    settings = build_settings("https://dealer.example", live_config_path=live_file())
    assert "synthetic@example.test" not in repr(settings)
