import pytest

from vinted_bot.models import Listing
from vinted_bot.profile import load_config


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture
def make():
    def _make(**fields):
        data = {"titre": "Annonce de test", **fields}
        return Listing.from_dict(data)
    return _make
