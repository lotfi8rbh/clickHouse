"""Steps 3 and 4: create the tables and load the synthetic CSV."""

from triage.db import ROOT, get_client, run_sql_file
from triage.generate_tickets import CSV_PATH


def load(client):
    run_sql_file(client, ROOT / "sql/01_tickets.sql")
    # The view must exist BEFORE the insert: it does not see older rows.
    run_sql_file(client, ROOT / "sql/02_tickets_daily.sql")

    # Empty both tables first, so running the script twice does not duplicate rows.
    client.command("TRUNCATE TABLE tickets")
    client.command("TRUNCATE TABLE tickets_daily")

    # ClickHouse parses the CSV itself. Empty date fields become NULL.
    client.raw_insert("tickets", insert_block=CSV_PATH.read_bytes(), fmt="CSVWithNames")
    return client.command("SELECT count() FROM tickets")


if __name__ == "__main__":
    print("Loaded", load(get_client()), "synthetic tickets")
