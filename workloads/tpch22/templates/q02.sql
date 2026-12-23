-- Minimum cost supplier.
SELECT s_acctbal, s_name, n_name, p_partkey, p_mfgr, s_address, s_phone, s_comment
FROM {{part}} AS part, {{supplier}} AS supplier, {{partsupp}} AS partsupp, {{nation}} AS nation, {{region}} AS region
WHERE p_partkey = ps_partkey
  AND s_suppkey = ps_suppkey
  AND p_size = {size:Int32}
  AND p_type LIKE concat('%', {type:String})
  AND s_nationkey = n_nationkey
  AND n_regionkey = r_regionkey
  AND r_name = {region:String}
  AND ps_supplycost = (
      SELECT min(ps2.ps_supplycost)
      FROM {{partsupp}} AS ps2, {{supplier}} AS s2, {{nation}} AS n2, {{region}} AS r2
      WHERE p_partkey = ps2.ps_partkey
        AND s2.s_suppkey = ps2.ps_suppkey
        AND s2.s_nationkey = n2.n_nationkey
        AND n2.n_regionkey = r2.r_regionkey
        AND r2.r_name = {region:String}
  )
ORDER BY s_acctbal DESC, n_name, s_name, p_partkey
LIMIT 100
