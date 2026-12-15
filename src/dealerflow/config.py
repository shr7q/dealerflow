"""Input validation and run settings. Decides the mode before a browser opens."""

import ipaddress
import json
import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from urllib.parse import urlsplit

from dealerflow.models import Mode

LIVE_CONFIG_NAME = "dealerflow.live.json"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Contact:
    # repr=False keeps contact values out of logs and tracebacks.
    first_name: str = field(repr=False)
    last_name: str = field(repr=False)
    phone: str = field(repr=False)
    email: str = field(repr=False)


FIXTURE_CONTACT = Contact("Synthetic", "Person", "555-555-0100", "synthetic@example.test")


@dataclass(frozen=True)
class LiveConfig:
    authorized_by: str
    approved_hosts: frozenset[str]
    contact: Contact
    accept_required_consent: bool = False

    def approves(self, url: str) -> bool:
        return "*" in self.approved_hosts or host_of(url) in self.approved_hosts


@dataclass(frozen=True)
class Settings:
    homepage_url: str
    mode: Mode
    dry_run: bool = False
    headed: bool = False
    timeout_seconds: float = 30.0
    output_dir: Path = Path("artifacts")
    trace: bool = False
    live: LiveConfig | None = None


def _normalize_host(host: str) -> str:
    return host.lower().rstrip(".").removeprefix("www.")


def host_of(url: str) -> str:
    return _normalize_host(urlsplit(url).hostname or "")


def is_loopback(url: str) -> bool:
    host = host_of(url)
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_url(raw: str) -> str:
    # Messages never echo the input: it could contain credentials.
    url = raw.strip()
    if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", url):  # typed without a scheme
        url = f"https://{url}"
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError when out of range
    except ValueError:
        raise ConfigError("malformed URL") from None
    if parts.scheme not in ("http", "https"):
        raise ConfigError("URL must start with http:// or https://")
    if parts.username is not None or parts.password is not None:
        raise ConfigError("URL must not contain credentials")
    host = parts.hostname or ""
    if any(c.isspace() for c in url) or not (
        is_loopback(url) or "." in host.strip(".")
    ):
        raise ConfigError("URL has no valid host name")
    return url


def load_live_config(path: Path) -> LiveConfig | None:
    """Return None when absent. A present but invalid file is always an error."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        raise ConfigError(f"{path} is not readable JSON") from None
    if not isinstance(data, dict) or data.get("authorized") is not True:
        raise ConfigError(f'{path} must contain "authorized": true')

    def text(source: dict, key: str) -> str:
        value = source.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{path}: {key} must be a non-empty string")
        return value.strip()

    hosts = data.get("approved_hosts")
    if not isinstance(hosts, list) or not hosts or not all(
        isinstance(h, str) and h.strip() for h in hosts
    ):
        raise ConfigError(f"{path}: approved_hosts must be a non-empty list of host names")
    contact = data.get("contact")
    if not isinstance(contact, dict):
        raise ConfigError(f"{path}: contact must be an object")
    consent = data.get("accept_required_consent", False)
    if not isinstance(consent, bool):
        raise ConfigError(f"{path}: accept_required_consent must be true or false")
    return LiveConfig(
        authorized_by=text(data, "authorized_by"),
        approved_hosts=frozenset(_normalize_host(h.strip()) for h in hosts),
        contact=Contact(**{f.name: text(contact, f.name) for f in fields(Contact)}),
        accept_required_consent=consent,
    )


def build_settings(
    raw_url: str,
    *,
    dry_run: bool = False,
    headed: bool = False,
    timeout_seconds: float = 30.0,
    output_dir: Path = Path("artifacts"),
    trace: bool = False,
    live_config_path: Path = Path(LIVE_CONFIG_NAME),
) -> Settings:
    url = validate_url(raw_url)
    live = None
    if is_loopback(url):
        mode = Mode.FIXTURE
    else:
        if not dry_run:
            live = load_live_config(live_config_path)
        mode = Mode.AUTHORIZED_LIVE if live and live.approves(url) else Mode.DRY_RUN
    return Settings(url, mode, dry_run, headed, timeout_seconds, output_dir, trace, live)
