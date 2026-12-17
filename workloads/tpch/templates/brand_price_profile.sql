-- Hard: four range filters, plus an exact median and distinct count that do not combine.
SELECT
    p_brand,
    quantileExact(0.5)(l_extendedprice) AS median_price,
    uniqExact(l_orderkey) AS orders
FROM {{lineitem}} AS lineitem
JOIN {{part}} AS part ON p_partkey = l_partkey
WHERE l_shipdate BETWEEN {start:Date} AND {end:Date}
  AND l_quantity BETWEEN {min_quantity:UInt8} AND {max_quantity:UInt8}
  AND p_size BETWEEN {min_size:UInt8} AND {max_size:UInt8}
  AND l_discount >= {min_discount:Decimal(15, 2)}
GROUP BY p_brand
ORDER BY p_brand
