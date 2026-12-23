-- Shipping priority.
SELECT
    l_orderkey,
    sum(l_extendedprice * (1 - l_discount)) AS revenue,
    o_orderdate,
    o_shippriority
FROM {{customer}} AS customer, {{orders}} AS orders, {{lineitem}} AS lineitem
WHERE c_mktsegment = {segment:String}
  AND c_custkey = o_custkey
  AND l_orderkey = o_orderkey
  AND o_orderdate < {date:Date}
  AND l_shipdate > {date:Date}
GROUP BY l_orderkey, o_orderdate, o_shippriority
ORDER BY revenue DESC, o_orderdate, l_orderkey
LIMIT 10
