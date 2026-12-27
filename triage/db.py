"""Connection helper shared by every script."""

import os
from pathlib import Path

import clickhouse_connect

ROOT = Path(__file__).resolve().parent.parent
DATABASE = os.getenv("CLICKHOUSE_DATABASE", "triage")


def get_client(database=DATABASE):
    """Connect over HTTP. The defaults match docker-compose.yml."""
    return clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.getenv("CLICKHOUSE_USER", "triage"),
        password=os.getenv("CLICKHOUSE_PASSWORD", "triage"),
        database=database,
    )


def run_sql_file(client, path):
    """Run each statement of a .sql file. HTTP accepts one statement per call.

    Splitting on ';' is enough here because our files never use ';' in a
    string or a comment.
    """
    for statement in Path(path).read_text().split(";"):
        if statement.strip():
            client.command(statement)
