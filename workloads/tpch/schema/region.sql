(
    r_regionkey Int32,
    r_name      String,
    r_comment   String
)
ENGINE = MergeTree
ORDER BY r_regionkey
