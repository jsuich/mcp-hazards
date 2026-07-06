"""Shared respx fixture: every test runs against a mocked network.

`respx.mock(assert_all_mocked=True)` guarantees no test can hit a live API —
any unmocked request raises immediately.
"""

import pytest
import respx


@pytest.fixture
def mock_api():
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router
