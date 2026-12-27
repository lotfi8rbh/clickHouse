-- UK property prices, sorted by address. Good to look up one home,
-- bad for a filter on town: the primary index cannot skip anything.
CREATE TABLE IF NOT EXISTS uk_by_address
(
    price     UInt32,
    date      Date,
    postcode1 LowCardinality(String),
    postcode2 LowCardinality(String),
    type      Enum8('other' = 0, 'terraced' = 1, 'semi-detached' = 2, 'detached' = 3, 'flat' = 4),
    is_new    UInt8,
    addr1     String,
    addr2     String,
    street    LowCardinality(String),
    town      LowCardinality(String),
    district  LowCardinality(String),
    county    LowCardinality(String)
)
ENGINE = MergeTree
ORDER BY (postcode1, postcode2, addr1, addr2);

-- Same columns, but the key starts with the column we filter on.
CREATE TABLE IF NOT EXISTS uk_by_town AS uk_by_address
ENGINE = MergeTree
ORDER BY (town, date)
