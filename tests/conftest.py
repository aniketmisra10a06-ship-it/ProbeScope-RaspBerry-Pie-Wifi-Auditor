import time

import pytest

from probescope.demo import populate_store
from probescope.privacy import Anonymizer
from probescope.storage import Store


@pytest.fixture()
def anon():
    return Anonymizer(b"unit-test-secret-0123456789abcdef", ssid_mode="full")


@pytest.fixture()
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


@pytest.fixture(scope="session")
def demo_rows(tmp_path_factory):
    s = Store(tmp_path_factory.mktemp("demo") / "demo.db")
    populate_store(s, days=3, seed=3, scale=0.15, now=time.time())
    rows = s.query()
    s.close()
    return rows
