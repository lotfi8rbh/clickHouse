-- Optional: stream new tickets from Kafka.
-- 1. The Kafka engine table is a consumer, it stores nothing.
CREATE TABLE IF NOT EXISTS tickets_kafka
(
    id            UInt32,
    created_at    DateTime('UTC'),
    customer_tier String,
    channel       String,
    language      String,
    subject       String,
    body          String,
    category      String,
    priority      String
)
ENGINE = Kafka
SETTINGS
    kafka_broker_list = 'kafka:9092',
    kafka_topic_list = 'tickets',
    kafka_group_name = 'triage',
    kafka_format = 'JSONEachRow';

-- 2. The materialized view moves each batch into the MergeTree table.
--    first_response_at and resolved_at are left out, so they are NULL (open ticket).
CREATE MATERIALIZED VIEW IF NOT EXISTS tickets_kafka_mv TO tickets AS
SELECT id, created_at, customer_tier, channel, language, subject, body, category, priority
FROM tickets_kafka
