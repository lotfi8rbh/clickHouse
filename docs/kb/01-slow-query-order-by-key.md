# 1. My query is slow although I filter on one value

## Symptom

A `SELECT` with a selective `WHERE` returns few rows but gets slower as the table grows.

## Cause

ClickHouse does not index every row. It sorts the table by the `ORDER BY` key and keeps one index mark per granule (8,192 rows by default). If the filter column is not at the start of that key, matching rows can be in any granule, so all of them are read.

Example with 28 million UK property sales, sorted by `(postcode1, postcode2, addr1, addr2)`:

```sql
SELECT toStartOfMonth(date) AS month, count(), median(price)
FROM uk_by_address
WHERE town = 'CAMBRIDGE' AND date >= '2022-01-01'
GROUP BY month;
```

This reads all 28,113,076 rows.

## Fix

Create a table whose key starts with the columns you filter on, then copy the data. The key of an existing table cannot be replaced in place.

```sql
CREATE TABLE uk_by_town AS uk_by_address
ENGINE = MergeTree
ORDER BY (town, date);

INSERT INTO uk_by_town SELECT * FROM uk_by_address;
```

How to choose the key:

- Put the columns you filter on most often first.
- Among those, put columns with few distinct values before columns with many.
- If two important queries need different keys, keep the first table and add a [projection](https://clickhouse.com/docs/sql-reference/statements/alter/projection) or a materialized view for the second one. Both cost extra storage.

`PREWHERE` helps in another way: it reads the filter column first, then the other columns only where rows match. ClickHouse already moves suitable `WHERE` conditions to `PREWHERE` by default. It reduces the data read per row, but it does not replace a good key.

## How to check

Run your query with `EXPLAIN indexes = 1` in front. The line `Granules: 8/3435` means that 8 of 3,435 granules are read. If both numbers are equal, the key does not help.

Then find the queries that read far more rows than they return:

```sql
SELECT
    query_duration_ms,
    read_rows,
    result_rows,
    formatReadableSize(memory_usage) AS memory,
    substring(query, 1, 100) AS query_start
FROM system.query_log
WHERE type = 'QueryFinish'
  AND query_kind = 'Select'
  AND event_time > now() - INTERVAL 1 HOUR
ORDER BY read_rows DESC
LIMIT 10;
```

After the fix, `read_rows` for the same query should drop sharply.
