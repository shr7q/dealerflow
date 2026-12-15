import pytest

from fixture_site import FixtureSite


@pytest.fixture
def site():
    with FixtureSite() as running:
        yield running
