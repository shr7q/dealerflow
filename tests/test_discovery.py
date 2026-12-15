import pytest

from dealerflow import discovery
from dealerflow.config import build_settings
from dealerflow.discovery import Link, inventory_score, vehicle_score
from dealerflow.models import Stage, Status
from dealerflow.workflow import HANDLERS, run

VIN = "1EXAMP1E0TA000001"
DISCOVERY_STAGES = (Stage.INITIALIZE, Stage.HOMEPAGE, Stage.INVENTORY, Stage.VEHICLE)
INVENTORY = "https://dealer.example/inventory/new"


def html(title, body):
    return (200, {}, f"<!doctype html><title>{title}</title><h1>{title}</h1>{body}")


def late(markup, ms=1200):
    """Content that a script adds after the page has loaded."""
    return f"<div id=x></div><script>setTimeout(()=>x.innerHTML=`{markup}`,{ms})</script>"


CAR_LINK = '<a href="/new/2026-example-roadster-1">New 2026 Example Roadster</a>'


@pytest.fixture
def discover(site, tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "CONTENT_WAIT_SECONDS", 2.5)

    def go(**pages):
        site.overrides.update({"/" + k.replace("__", "/").replace("_", "-"): v for k, v in pages.items()})
        settings = build_settings(site.url, output_dir=tmp_path, timeout_seconds=5)
        return run(settings, {s: h for s, h in HANDLERS.items() if s in DISCOVERY_STAGES})

    return go


def home(body):
    return html("Example Motors", body)


@pytest.mark.parametrize(
    "text, url",
    [
        ("New Toyota Inventory", "/searchnew.aspx"),
        ("Search New Vehicles", "/inventory/new"),
        ("New", "/new-inventory/index.htm"),
        ("View All", "/new-vehicles/"),
        ("Shop New", "/inventory?condition=new"),
    ],
)
def test_inventory_links_are_candidates(text, url):
    assert inventory_score(Link("https://dealer.example" + url, text)) > 0


@pytest.mark.parametrize(
    "text, url",
    [
        ("Used Car Inventory", "/searchused.aspx"),
        ("New to us: pre-owned vehicles", "/inventory"),
        ("New Vehicle Specials", "/new-vehicle-specials"),
        ("Like New Toyota", "/like-new-vehicles"),
        ("Newsletter", "/newsletter-inventory"),
        ("Sell Your Vehicle", "/new/sell-vehicle"),
        ("View details", f"/viewdetails/new/{VIN}/2026-example"),
    ],
)
def test_other_links_are_not_inventory(text, url):
    assert inventory_score(Link("https://dealer.example" + url, text)) == 0


def test_whole_inventory_outranks_one_model():
    everything = Link("https://dealer.example/searchnew.aspx", "New Inventory")
    one_make = Link("https://dealer.example/searchnew.aspx?Make=Example", "New Example Vehicles")
    assert inventory_score(everything) > inventory_score(one_make) > 0


def test_vehicle_link_ranking():
    def score(path, text="", host="dealer.example"):
        return vehicle_score(Link(f"https://{host}{path}", text), INVENTORY)

    image_only = score(f"/new-City-2026-Example-Roadster-{VIN}")
    sibling_tool = score(f"/inventory/details?type=new&vin={VIN}", host="tools.dealer.example")
    assert image_only > sibling_tool > 0
    assert score(f"/inventory/details?vin={VIN}", "Customize my payments") == 0
    assert score(f"/used/2023-example-{VIN}") == 0
    assert score("/2026-example-roadster.html", "2026 Example Roadster") == 0  # model brochure
    assert score("/inventory/new/example/roadster?years=2026") == 0  # search page


def test_standard_site(site, discover):
    result = discover()
    assert result.inventory_url == site.url + "/new-inventory"
    assert result.vehicle_url == site.url + "/new/2026-example-roadster-1"
    assert result.rejected_candidates == []
    assert site.submissions == []


def test_relative_links_resolve_against_current_page(site, discover):
    result = discover(
        **{
            "": home('<a href="shop/new-inventory">New Inventory</a>'),
            "shop__new_inventory": html("New Inventory", '<a href="../new/2026-example-wagon-2">2026 Wagon</a>'),
        }
    )
    assert result.vehicle_url == site.url + "/new/2026-example-wagon-2"


def test_late_links_in_a_collapsed_menu(site, discover):
    menu = '<ul style="display:none"><li><a href="/new-inventory">New Vehicles</a></li></ul>'
    result = discover(**{"": home(late(menu)), "new_inventory": html("New Inventory", late(CAR_LINK))})
    assert result.vehicle_url == site.url + "/new/2026-example-roadster-1"


def test_shadow_dom_links(site, discover):
    shadow = (
        "<div id=h></div><script>h.attachShadow({mode:'open'}).innerHTML="
        "'<a href=\"/new-inventory\">New Vehicles</a>'</script>"
    )
    assert discover(**{"": home(shadow)}).vehicle_url


def test_overview_page_needs_one_more_step(site, discover):
    result = discover(
        **{
            "": home('<a href="/inventory/new">Search New Vehicles</a>'),
            "inventory__new": html("New Vehicles", '<a href="/inventory/new/roadster">12 Roadster</a>'),
            "inventory__new__roadster": html("New Roadster", CAR_LINK),
        }
    )
    assert result.inventory_url == site.url + "/inventory/new"
    assert result.vehicle_url == site.url + "/new/2026-example-roadster-1"


def test_payment_display_settings_in_queries_are_not_finance_pages(site, discover):
    # Seen on a public site: every model and vehicle link carried ?paymenttype=lease.
    car = '<a href="/new/2026-example-roadster-1?paymenttype=lease">2026 Roadster</a>'
    site.overrides["/new/2026-example-roadster-1?paymenttype=lease"] = html(
        "New 2026 Roadster", "Stock #: EX0001"
    )
    site.overrides["/inventory/new/roadster?paymenttype=lease"] = html("New Roadster", car)
    result = discover(
        **{
            "": home('<a href="/inventory/new">Search New Vehicles</a>'),
            "inventory__new": html(
                "New Vehicles", '<a href="/inventory/new/roadster?paymenttype=lease">12 Roadster</a>'
            ),
        }
    )
    assert result.vehicle_url == site.url + "/new/2026-example-roadster-1?paymenttype=lease"


def test_one_bad_label_does_not_veto_a_shared_url(site, discover):
    # Seen on a public site: "Research" and "Search New" both opened the full inventory.
    result = discover(
        **{
            "": home(
                '<a href="/new-inventory?model=wagon">New Wagon</a>'
                '<a href="/new-inventory">Research</a><a href="/new-inventory">Search New</a>'
            )
        }
    )
    assert result.inventory_url == site.url + "/new-inventory"


def test_wrong_and_broken_candidates_are_recorded_then_skipped(site, discover):
    result = discover(
        **{
            "": home(
                '<a href="/inventory/new">New Inventory</a>'
                '<a href="/new-vehicles">New Vehicles</a>'
                '<a href="/new-inventory">New</a>'
            ),
            "new_vehicles": html("New Vehicles", "<p>Discover what makes us different.</p>"),
        }
    )
    assert result.inventory_url == site.url + "/new-inventory"
    reasons = {r.url.removeprefix(site.url): r.reason for r in result.rejected_candidates}
    assert reasons == {
        "/inventory/new": "navigation failed (HTTP 404)",
        "/new-vehicles": "page has no vehicle listings",
    }


def test_redirect_to_used_inventory_is_rejected(discover):
    result = discover(
        new_inventory=(302, {"Location": "/used-inventory"}, ""),
        used_inventory=html("Used Vehicles", "12 vehicles"),
    )
    assert result.status is Status.INVENTORY_NOT_FOUND
    assert result.rejected_candidates[0].reason == "page is for used vehicles"


@pytest.mark.parametrize(
    "links", ["", '<a href="/used-inventory">Used Inventory</a>', '<a href="https://other.example/new-inventory">New Inventory</a>']
)
def test_no_new_inventory(discover, links):
    result = discover(**{"": home(links)})
    assert (result.stage, result.status) == (Stage.INVENTORY, Status.INVENTORY_NOT_FOUND)


@pytest.mark.parametrize("body", ["<p>No vehicles found</p>", "<p>Roadster $30,000</p><p>Wagon $35,000</p>"])
def test_inventory_without_vehicle_links(discover, body):
    result = discover(new_inventory=html("New Inventory", body))
    assert (result.stage, result.status) == (Stage.VEHICLE, Status.VEHICLE_NOT_FOUND)


def test_vehicle_page_must_be_one_identified_vehicle(site, discover):
    result = discover(**{"new__2026_example_roadster_1": html("2026 Example Roadster", "<p>Brochure</p>")})
    assert result.vehicle_url == site.url + "/new/2026-example-wagon-2"
    assert result.rejected_candidates[0].reason == "page shows no VIN or stock number"


def test_blocked_inventory_stops_without_trying_others(discover):
    result = discover(
        **{
            "": home('<a href="/inventory/new">New Inventory</a><a href="/new-inventory">New</a>'),
            "inventory__new": (403, {}, "denied"),
        }
    )
    assert (result.stage, result.status) == (Stage.INVENTORY, Status.BLOCKED)
