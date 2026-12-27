"""Step 6: reproduce 2 real query problems, fix them, and measure both.

Dataset: UK property prices paid (28 million sales, 1995 to 2023), a public
ClickHouse example dataset. Every number comes from system.query_log, the
same table a support engineer reads to investigate a customer's query.
"""

import json
import time
import urllib.request

from clickhouse_connect.driver.exceptions import DatabaseError

from triage.db import ROOT, get_client, run_sql_file

DATA_URL = ("https://datasets-documentation.s3.eu-west-3.amazonaws.com/"
            "uk-house-prices/parquet/house_prices_all.parquet")
DATA_PATH = ROOT / "data/public/house_prices_all.parquet"
RESULTS_PATH = ROOT / "docs/results/benchmark.json"

# Problem 1: "monthly sales, median price and distinct homes in Cambridge since 2022"
SLOW_QUERY = """
SELECT toStartOfMonth(date) AS month, count() AS sales, median(price) AS median_price,
       uniq(postcode1, postcode2, addr1, addr2) AS homes
FROM {table}
WHERE town = 'CAMBRIDGE' AND date >= '2022-01-01'
GROUP BY month ORDER BY month"""

# Problem 2: "which homes were sold most often?" There are 15 million groups.
BIG_GROUP_BY = """
SELECT postcode1, postcode2, street, addr1, addr2, count() AS sales
FROM {table}
GROUP BY postcode1, postcode2, street, addr1, addr2
ORDER BY sales DESC LIMIT 10"""

GIB = 1024 ** 3
# The query condition cache remembers which granules matched a filter. We turn
# it off, otherwise runs 2 to 5 would not measure the table design.
NO_CACHE = {"use_query_condition_cache": 0}
# Recent versions spill to disk automatically at 50 % of the memory limit.
# Ratio 0 switches that off, which was the behaviour of older versions.
NO_SPILL = {"max_memory_usage": 2 * GIB, "max_bytes_ratio_before_external_group_by": 0}

# name: (query, table, settings, number of runs)
VARIANTS = {
    "slow_no_prewhere": (SLOW_QUERY, "uk_by_address",
                         {**NO_CACHE, "optimize_move_to_prewhere": 0}, 5),
    "slow_before": (SLOW_QUERY, "uk_by_address", NO_CACHE, 5),
    "slow_after": (SLOW_QUERY, "uk_by_town", NO_CACHE, 5),
    "memory_before": (BIG_GROUP_BY, "uk_by_address", NO_SPILL, 3),
    "memory_after": (BIG_GROUP_BY, "uk_by_address",
                     {**NO_SPILL, "max_bytes_before_external_group_by": GIB}, 3),
    # The group columns start with the ORDER BY key, so rows arrive sorted and
    # ClickHouse can finish one group before it starts the next.
    "memory_in_order": (BIG_GROUP_BY, "uk_by_address",
                        {**NO_SPILL, "optimize_aggregation_in_order": 1}, 1),
    "memory_no_limit": (BIG_GROUP_BY, "uk_by_address",
                        {"max_bytes_ratio_before_external_group_by": 0}, 3),
}


def prepare_tables(client):
    """Load the dataset once. Later runs reuse it."""
    if not DATA_PATH.exists():
        print("Downloading the public dataset (196 MB)...")
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        # Download to a temporary name: an interrupted download is not reused.
        partial = DATA_PATH.with_suffix(".part")
        urllib.request.urlretrieve(DATA_URL, partial)
        partial.rename(DATA_PATH)

    run_sql_file(client, ROOT / "sql/04_uk_prices.sql")
    expected = 28_113_076
    if client.command("SELECT count() FROM uk_by_address") != expected:
        print("Loading 28 million rows...")
        client.command("TRUNCATE TABLE uk_by_address")
        with DATA_PATH.open("rb") as file:
            client.raw_insert("uk_by_address", insert_block=file, fmt="Parquet")
    if client.command("SELECT count() FROM uk_by_town") != expected:
        # Same rows, new sorting key: a key cannot be replaced in place.
        client.command("TRUNCATE TABLE uk_by_town")
        client.command("INSERT INTO uk_by_town SELECT * FROM uk_by_address")


def run(client, label, query, table, settings, runs):
    """Run one variant. log_comment lets us find it again in system.query_log."""
    for _ in range(runs):
        try:
            client.query(query.format(table=table), settings={**settings, "log_comment": label})
        except DatabaseError as error:
            # Only the failure we want to reproduce is expected.
            if "MEMORY_LIMIT_EXCEEDED" not in str(error):
                raise


def measure(client, label):
    """Read the median duration and memory of one variant from the query log."""
    row = client.query("""
        SELECT count() AS runs,
               round(median(query_duration_ms)) AS ms,
               round(median(memory_usage) / 1024 / 1024) AS memory_mib,
               round(median(read_rows)) AS read_rows,
               max(exception_code) AS error_code,
               countIf(exception_code != 0) AS failed_runs
        FROM system.query_log
        WHERE log_comment = {label:String}
          AND type != 'QueryStart'      -- keep only finished or failed runs
        """, parameters={"label": label}).first_row
    names = ["runs", "ms", "memory_mib", "read_rows", "error_code", "failed_runs"]
    return {name: int(value) for name, value in zip(names, row)}


def main():
    client = get_client()
    prepare_tables(client)

    prefix = f"benchmark-{int(time.time())}-"  # unique, so old runs are ignored
    for name, (query, table, settings, runs) in VARIANTS.items():
        print("Running", name)
        run(client, prefix + name, query, table, settings, runs)

    client.command("SYSTEM FLUSH LOGS")  # the log is written every few seconds
    results = {name: measure(client, prefix + name) for name in VARIANTS}
    results["clickhouse_version"] = client.command("SELECT version()")
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n")

    print(f"\n{'variant':18}{'ms':>8}{'MiB':>8}{'rows read':>13}  error")
    for name in VARIANTS:
        r = results[name]
        print(f"{name:18}{r['ms']:>8}{r['memory_mib']:>8}{r['read_rows']:>13,}  {r['error_code'] or '-'}")


if __name__ == "__main__":
    main()
