(
    s_suppkey   Int32,
    s_name      String,
    s_address   String,
    s_nationkey Int32,
    s_phone     String,
    s_acctbal   Decimal(15, 2),
    s_comment   String
)
ENGINE = MergeTree
ORDER BY s_suppkey
