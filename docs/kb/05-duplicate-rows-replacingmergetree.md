# 5. ReplacingMergeTree still shows duplicate rows

## Symptom

You use `ReplacingMergeTree` to keep only the latest version of each row, but `count()` is too high and some keys appear twice. The result can change from one day to the next without new data.

## Cause

`ReplacingMergeTree` removes duplicates only when parts are merged. Merges run in the background at a time you do not control, so there can always be some duplicates left. Also:

- Rows are duplicates if they have the same `ORDER BY` key. A `PRIMARY KEY` in ClickHouse does not enforce uniqueness.
- Rows in different partitions are never merged together.

## Fix

Remove duplicates when you read. Either add `FINAL`:

```sql
SELECT count() FROM customers FINAL;
```

or pick the latest version yourself:

```sql
SELECT id, argMax(email, updated_at) AS email
FROM customers
GROUP BY id;
```

`FINAL` does extra work at query time, so filter on the key columns when you can.

Create the table with a version column. Without it, ClickHouse keeps the last inserted row, which may not be the newest one:

```sql
CREATE TABLE customers (id UInt32, email String, updated_at DateTime)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY id;
```

Do not schedule `OPTIMIZE TABLE ... FINAL` as a routine fix. It rewrites whole partitions and is expensive on large tables.

## How to check

Compare the number of rows with and without `FINAL`. For the table above:

`SELECT (SELECT count() FROM customers) - (SELECT count() FROM customers FINAL) AS duplicates`

To see which tables can contain duplicates, list those with several active parts. A partition with one part is fully merged:

```sql
SELECT
    p.database,
    p.table,
    p.partition,
    count() AS active_parts,
    sum(p.rows) AS stored_rows
FROM system.parts AS p
INNER JOIN system.tables AS t ON t.database = p.database AND t.name = p.table
WHERE p.active AND t.engine LIKE '%ReplacingMergeTree'
GROUP BY p.database, p.table, p.partition
HAVING active_parts > 1
ORDER BY active_parts DESC;
```
