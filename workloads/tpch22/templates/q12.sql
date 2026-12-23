-- Shipping modes and order priority.
SELECT
    l_shipmode,
    sum(if(o_orderpriority = '1-URGENT' OR o_orderpriority = '2-HIGH', 1, 0)) AS high_line_count,
    sum(if(o_orderpriority <> '1-URGENT' AND o_orderpriority <> '2-HIGH', 1, 0)) AS low_line_count
FROM {{orders}} AS orders, {{lineitem}} AS lineitem
WHERE o_orderkey = l_orderkey
  AND l_shipmode IN ({shipmode1:String}, {shipmode2:String})
  AND l_commitdate < l_receiptdate
  AND l_shipdate < l_commitdate
  AND l_receiptdate >= {date:Date}
  AND l_receiptdate < {date:Date} + INTERVAL 1 YEAR
GROUP BY l_shipmode
ORDER BY l_shipmode
