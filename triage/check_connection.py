"""Step 1: prove that Python can talk to ClickHouse."""

from triage.db import get_client

if __name__ == "__main__":
    print("Connected to ClickHouse", get_client().command("SELECT version()"))
