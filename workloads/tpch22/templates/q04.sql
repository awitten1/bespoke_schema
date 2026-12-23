-- Order priority checking.
SELECT o_orderpriority, count() AS order_count
FROM {{orders}} AS orders
WHERE o_orderdate >= {date:Date}
  AND o_orderdate < {date:Date} + INTERVAL 3 MONTH
  AND EXISTS (
      SELECT 1
      FROM {{lineitem}} AS lineitem
      WHERE l_orderkey = o_orderkey AND l_commitdate < l_receiptdate
  )
GROUP BY o_orderpriority
ORDER BY o_orderpriority
