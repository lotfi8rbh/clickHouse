# 2. "Memory limit exceeded" on a big GROUP BY

*[Version française](02-memory-limit-group-by.fr.md)*

## Symptom

An aggregation fails with code 241:

```
Code: 241. DB::Exception: Query memory limit exceeded: would use 2.00 GiB ...
maximum: 2.00 GiB: While executing AggregatingTransform. (MEMORY_LIMIT_EXCEEDED)
```

It often works on a small customer and fails on the biggest one.

## Cause

`GROUP BY` keeps one entry per group in a hash table in memory. Memory depends on the **number of groups**, not on the number of rows returned. `LIMIT 10` does not help, because all groups must be counted before the top 10 is known.

Our example groups 28 million sales by full address. That makes about 15 million groups.

## Fix

Try these in order:

1. **Aggregate less.** Filter earlier with `WHERE`, and remove columns you do not need from `GROUP BY`.
2. **Accept an approximate result** when you only need a count of distinct values: `uniq(user_id)` uses far less memory than `uniqExact(user_id)`.
3. **Let the aggregation spill to disk.** Start with about half of the memory limit:

   ```sql
   SELECT postcode1, postcode2, street, addr1, addr2, count() AS sales
   FROM uk_by_address
   GROUP BY postcode1, postcode2, street, addr1, addr2
   ORDER BY sales DESC
   LIMIT 10
   SETTINGS max_memory_usage = 2147483648,
            max_bytes_before_external_group_by = 1073741824;
   ```

   In our test the query finished in about 4 seconds with 1.1 GiB. Without spilling it failed at 2 GiB.
4. **Aggregate in key order** if the `GROUP BY` columns include the start of the table's `ORDER BY` key: `optimize_aggregation_in_order = 1`. Our test needed only about 0.3 GiB, but took about 14 seconds.
5. **Pre-aggregate** with a materialized view if the same report runs often.

Recent versions already spill by default, at 50 % of the memory limit (`max_bytes_ratio_before_external_group_by = 0.5`). Check the value on your server first.

**Spilling is on and it still fails?** Two things we saw with a 1 GiB limit:

- The query failed almost at once, before it could spill. ClickHouse remembers the hash table size of earlier runs and reserves that memory at the start. `max_size_to_preallocate_for_aggregation = 0` turns this off.
- The query then read all rows but failed while merging the spilled data. Spilling lowers memory use, it does not remove the need for memory. Option 4 worked with the same 1 GiB limit.

## How to check

Is spilling configured?

```sql
SELECT name, value
FROM system.settings
WHERE name IN ('max_memory_usage',
               'max_bytes_before_external_group_by',
               'max_bytes_ratio_before_external_group_by');
```

Which queries used the most memory, did they fail, and did they spill?

```sql
SELECT
    event_time,
    exception_code,
    formatReadableSize(memory_usage) AS peak_memory,
    ProfileEvents['ExternalAggregationWritePart'] AS parts_written_to_disk,
    substring(query, 1, 100) AS query_start
FROM system.query_log
WHERE type != 'QueryStart'
  AND event_time > now() - INTERVAL 1 DAY
ORDER BY memory_usage DESC
LIMIT 10;
```

After the fix, `exception_code` is 0. If the query spilled, `parts_written_to_disk` is above 0.
