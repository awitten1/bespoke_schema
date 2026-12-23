-- Local supplier volume.
SELECT n_name, sum(l_extendedprice * (1 - l_discount)) AS revenue
FROM {{customer}} AS customer, {{orders}} AS orders, {{lineitem}} AS lineitem, {{supplier}} AS supplier, {{nation}} AS nation, {{region}} AS region
WHERE c_custkey = o_custkey
  AND l_orderkey = o_orderkey
  AND l_suppkey = s_suppkey
  AND c_nationkey = s_nationkey
  AND s_nationkey = n_nationkey
  AND n_regionkey = r_regionkey
  AND r_name = {region:String}
  AND o_orderdate >= {date:Date}
  AND o_orderdate < {date:Date} + INTERVAL 1 YEAR
GROUP BY n_name
ORDER BY revenue DESC, n_name
