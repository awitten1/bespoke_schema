-- Small-quantity-order revenue.
SELECT sum(l_extendedprice) / 7.0 AS avg_yearly
FROM {{lineitem}} AS lineitem, {{part}} AS part
WHERE p_partkey = l_partkey
  AND p_brand = {brand:String}
  AND p_container = {container:String}
  AND l_quantity < (
      SELECT 0.2 * avg(l2.l_quantity)
      FROM {{lineitem}} AS l2
      WHERE l2.l_partkey = p_partkey
  )
