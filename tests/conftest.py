"""Shared fixtures. Database tests use their own database, never your data."""

import os

import pytest
from clickhouse_connect.driver.exceptions import ClickHouseError

from triage.db import get_client
from triage.load_tickets import load

TEST_DATABASE = "triage_test"


@pytest.fixture(scope="session")
def client():
    """A client connected to an empty test database, dropped at the end."""
    try:
        admin = get_client()
    except ClickHouseError:
        # In CI a missing server is an error. On a laptop it is only a skip.
        if os.getenv("CI"):
            raise
        pytest.skip("ClickHouse is not running, start it with `make up`")
    admin.command(f"DROP DATABASE IF EXISTS {TEST_DATABASE}")
    admin.command(f"CREATE DATABASE {TEST_DATABASE}")
    yield get_client(TEST_DATABASE)
    admin.command(f"DROP DATABASE {TEST_DATABASE}")


@pytest.fixture(scope="session")
def loaded(client):
    """The same client, after loading the tickets."""
    load(client)
    return client
