-- Customer distribution.
SELECT c_count, count() AS custdist
FROM (
    SELECT c_custkey, count(o_orderkey) AS c_count
    FROM {{customer}} AS customer
    LEFT JOIN (
        SELECT toNullable(o_orderkey) AS o_orderkey, o_custkey
        FROM {{orders}}
        WHERE o_comment NOT LIKE concat('%', {word1:String}, '%', {word2:String}, '%')
    ) AS orders ON c_custkey = o_custkey
    GROUP BY c_custkey
) AS c_orders
GROUP BY c_count
ORDER BY custdist DESC, c_count DESC
