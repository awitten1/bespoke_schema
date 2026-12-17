(
    n_nationkey Int32,
    n_name      String,
    n_regionkey Int32,
    n_comment   String
)
ENGINE = MergeTree
ORDER BY n_nationkey
