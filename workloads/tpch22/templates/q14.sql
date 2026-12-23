-- Promotion effect.
SELECT
    100.00 * sum(if(p_type LIKE 'PROMO%', l_extendedprice * (1 - l_discount), 0))
        / sum(l_extendedprice * (1 - l_discount)) AS promo_revenue
FROM {{lineitem}} AS lineitem, {{part}} AS part
WHERE l_partkey = p_partkey
  AND l_shipdate >= {date:Date}
  AND l_shipdate < {date:Date} + INTERVAL 1 MONTH
