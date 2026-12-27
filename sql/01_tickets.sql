-- One row per support ticket.
-- LowCardinality: dictionary encoding for columns with few distinct values.
-- Enum8 for priority: stored as a number, so ORDER BY priority DESC sorts by urgency.
CREATE TABLE IF NOT EXISTS tickets
(
    id                UInt32,
    created_at        DateTime('UTC'),
    customer_tier     LowCardinality(String),
    channel           LowCardinality(String),
    language          LowCardinality(String),
    subject           String,
    body              String,
    category          LowCardinality(String),
    priority          Enum8('low' = 1, 'normal' = 2, 'high' = 3, 'urgent' = 4),
    first_response_at Nullable(DateTime('UTC')),  -- NULL = nobody answered yet
    resolved_at       Nullable(DateTime('UTC'))   -- NULL = still open
)
ENGINE = MergeTree
-- Low-cardinality column first, then time: fits "category X during period Y".
ORDER BY (category, created_at)
