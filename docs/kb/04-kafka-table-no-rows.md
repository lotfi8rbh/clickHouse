# 4. My Kafka table returns no rows

## Symptom

You created a table with the Kafka engine and the producer is sending messages, but the target table stays empty. Or you run `SELECT * FROM my_kafka_table` and get an error that direct select is not allowed.

## Cause

A Kafka engine table is a consumer. It does not store data. The usual reasons for an empty target table are:

- There is no materialized view, so nothing moves the messages.
- ClickHouse cannot reach the broker. A frequent case with Docker: the broker advertises `localhost`, which means the ClickHouse container itself.
- The messages do not match the table format, so parsing fails.
- Another consumer already uses the same `kafka_group_name` and receives the messages.

## Fix

Use three objects: consumer, storage, and a view between them.

```sql
CREATE TABLE events (id UInt32, message String)
ENGINE = MergeTree ORDER BY id;

CREATE TABLE events_kafka (id UInt32, message String)
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'events',
         kafka_group_name = 'clickhouse_events',
         kafka_format = 'JSONEachRow';

CREATE MATERIALIZED VIEW events_mv TO events AS
SELECT id, message FROM events_kafka;
```

Then query `events`, not `events_kafka`.

If some messages are broken, set `kafka_handle_error_mode = 'stream'`. The columns `_error` and `_raw_message` then let a second view store the bad messages, and the good ones keep flowing.

Delivery is at least once: after a crash, some messages can arrive twice. See [article 5](05-duplicate-rows-replacingmergetree.md).

In ClickHouse Cloud, ClickPipes is the managed way to do this.

## How to check

```sql
SELECT
    database,
    table,
    num_messages_read,
    last_poll_time,
    last_commit_time,
    exceptions.time AS error_times,
    exceptions.text AS error_messages
FROM system.kafka_consumers;
```

- No row: the consumer has not started. Check that the materialized view exists.
- `error_messages` is filled: read the last one, it names the broker or parsing problem.
- `num_messages_read` grows: the consumer works. If the target table is still empty, check the `SELECT` of the view.
