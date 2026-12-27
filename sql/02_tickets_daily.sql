-- Pre-aggregated statistics per day and category.
-- A median cannot be computed from other medians, so we store the *state* of
-- the aggregation (-State) and finish it when reading (-Merge).
CREATE TABLE IF NOT EXISTS tickets_daily
(
    day                    Date,
    category               LowCardinality(String),
    tickets                SimpleAggregateFunction(sum, UInt64),
    first_response_minutes AggregateFunction(median, Nullable(Int64))
)
ENGINE = AggregatingMergeTree
ORDER BY (category, day);

-- The materialized view is an insert trigger: it sees only the new block of rows.
CREATE MATERIALIZED VIEW IF NOT EXISTS tickets_daily_mv TO tickets_daily AS
SELECT
    toDate(created_at) AS day,
    category,
    count() AS tickets,
    medianState(dateDiff('minute', created_at, first_response_at)) AS first_response_minutes
FROM tickets
GROUP BY day, category
