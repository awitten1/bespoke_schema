-- Discounted revenue.
SELECT sum(l_extendedprice * (1 - l_discount)) AS revenue
FROM {{lineitem}} AS lineitem, {{part}} AS part
WHERE p_partkey = l_partkey
  AND l_shipmode IN ('AIR', 'AIR REG')
  AND l_shipinstruct = 'DELIVER IN PERSON'
  AND (
      (
          p_brand = {brand1:String}
          AND p_container IN ('SM CASE', 'SM BOX', 'SM PACK', 'SM PKG')
          AND l_quantity >= {quantity1:UInt8} AND l_quantity <= {quantity1:UInt8} + 10
          AND p_size BETWEEN 1 AND 5
      )
      OR (
          p_brand = {brand2:String}
          AND p_container IN ('MED BAG', 'MED BOX', 'MED PKG', 'MED PACK')
          AND l_quantity >= {quantity2:UInt8} AND l_quantity <= {quantity2:UInt8} + 10
          AND p_size BETWEEN 1 AND 10
      )
      OR (
          p_brand = {brand3:String}
          AND p_container IN ('LG CASE', 'LG BOX', 'LG PACK', 'LG PKG')
          AND l_quantity >= {quantity3:UInt8} AND l_quantity <= {quantity3:UInt8} + 10
          AND p_size BETWEEN 1 AND 15
      )
  )
