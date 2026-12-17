(
    o_orderkey      Int64,
    o_custkey       Int32,
    o_orderstatus   String,
    o_totalprice    Decimal(15, 2),
    o_orderdate     Date,
    o_orderpriority String,
    o_clerk         String,
    o_shippriority  Int32,
    o_comment       String
)
ENGINE = MergeTree
ORDER BY o_orderkey
