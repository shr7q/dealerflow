"""Proves Chromium and the fixture work end to end, without any DealerFlow code."""

from playwright.sync_api import sync_playwright


def test_fixture_journey(site):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(site.url)
        page.get_by_role("link", name="New Vehicles").click()
        page.get_by_role("link", name="Example Roadster").click()
        page.get_by_label("First name").fill("Synthetic")
        page.get_by_label("Last name").fill("Person")
        page.get_by_label("Email").fill("synthetic@example.test")
        page.get_by_role("button", name="Send inquiry").click()
        assert "received your inquiry" in page.locator("#receipt").inner_text()
        browser.close()
    assert len(site.submissions) == 1
    assert site.submissions[0]["email"] == "synthetic@example.test"
