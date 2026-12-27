# 3. Inserts fail with "Too many parts"

## Symptom

Inserts become slow, then fail with code 252:

```
DB::Exception: Too many parts (3001 with average size of 2.10 KiB) in table 'default.events'.
Merges are processing significantly slower than inserts. (TOO_MANY_PARTS)
```

## Cause

Each `INSERT` creates at least one new part on disk, and one per partition it touches. ClickHouse merges parts in the background. When an application inserts row by row, parts arrive faster than they can be merged. To protect the server, ClickHouse first delays inserts and then rejects them.

A partition key with too many values, for example `PARTITION BY user_id`, has the same effect.

## Fix

1. **Batch on the client.** Send at least 1,000 rows per insert, ideally 10,000 to 100,000, about once per second.
2. **If you cannot batch, use asynchronous inserts.** The server collects small inserts and writes them together:

   ```sql
   ALTER USER my_app MODIFY SETTINGS async_insert = 1, wait_for_async_insert = 1;
   ```

   Do not leave out `MODIFY`: without it, the user's other settings and profiles are removed.

   Keep `wait_for_async_insert = 1`. With 0, the client gets an OK before the data is on disk and may never see an error.
3. **Partition by month or not at all**, unless you delete data by partition.

Do not only raise `parts_to_throw_insert`. That hides the problem and makes `SELECT` queries slower.

## How to check

Tables with the most active parts per partition:

```sql
SELECT
    database,
    table,
    partition,
    count() AS active_parts,
    round(avg(rows)) AS average_rows_per_part
FROM system.parts
WHERE active
GROUP BY database, table, partition
ORDER BY active_parts DESC
LIMIT 10;
```

Many parts with few rows each means that the inserts are too small. After the fix, `active_parts` should go down and stay stable.
