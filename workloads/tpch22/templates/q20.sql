-- Potential part promotion.
SELECT s_name, s_address
FROM {{supplier}} AS supplier, {{nation}} AS nation
WHERE s_suppkey IN (
      SELECT ps_suppkey
      FROM {{partsupp}} AS partsupp
      WHERE ps_partkey IN (
            SELECT p_partkey
            FROM {{part}}
            WHERE p_name LIKE concat({color:String}, '%')
        )
        AND ps_availqty > (
            SELECT 0.5 * sum(l_quantity)
            FROM {{lineitem}} AS lineitem
            WHERE l_partkey = ps_partkey
              AND l_suppkey = ps_suppkey
              AND l_shipdate >= {date:Date}
              AND l_shipdate < {date:Date} + INTERVAL 1 YEAR
        )
  )
  AND s_nationkey = n_nationkey
  AND n_name = {nation:String}
ORDER BY s_name
