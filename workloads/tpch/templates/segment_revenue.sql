-- Medium: a free date range and five joined tables, but sums still combine.
SELECT r_name, sum(l_extendedprice * (1 - l_discount)) AS revenue
FROM {{lineitem}} AS lineitem
JOIN {{orders}} AS orders ON o_orderkey = l_orderkey
JOIN {{customer}} AS customer ON c_custkey = o_custkey
JOIN {{nation}} AS nation ON n_nationkey = c_nationkey
JOIN {{region}} AS region ON r_regionkey = n_regionkey
WHERE o_orderdate BETWEEN {start:Date} AND {end:Date}
  AND c_mktsegment = {segment:String}
GROUP BY r_name
ORDER BY r_name
