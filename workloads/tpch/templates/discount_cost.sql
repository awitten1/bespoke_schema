-- Easy to precompute: few distinct parameter values, and sums combine freely.
SELECT sum(l_extendedprice * l_discount) AS discount_cost
FROM {{lineitem}}
WHERE toYear(l_shipdate) = {year:UInt16}
  AND l_discount = {discount:Decimal(15, 2)}
  AND l_quantity < {max_quantity:UInt8}
