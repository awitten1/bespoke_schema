-- Important stock identification.
SELECT ps_partkey, sum(ps_supplycost * ps_availqty) AS value
FROM {{partsupp}} AS partsupp, {{supplier}} AS supplier, {{nation}} AS nation
WHERE ps_suppkey = s_suppkey
  AND s_nationkey = n_nationkey
  AND n_name = {nation:String}
GROUP BY ps_partkey
HAVING value > (
    SELECT sum(ps2.ps_supplycost * ps2.ps_availqty) * {fraction:Float64}
    FROM {{partsupp}} AS ps2, {{supplier}} AS s2, {{nation}} AS n2
    WHERE ps2.ps_suppkey = s2.s_suppkey
      AND s2.s_nationkey = n2.n_nationkey
      AND n2.n_name = {nation:String}
)
ORDER BY value DESC, ps_partkey
