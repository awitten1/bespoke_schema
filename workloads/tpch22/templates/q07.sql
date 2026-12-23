-- Volume shipping.
SELECT supp_nation, cust_nation, l_year, sum(volume) AS revenue
FROM (
    SELECT
        n1.n_name AS supp_nation,
        n2.n_name AS cust_nation,
        toYear(l_shipdate) AS l_year,
        l_extendedprice * (1 - l_discount) AS volume
    FROM {{supplier}} AS supplier, {{lineitem}} AS lineitem, {{orders}} AS orders, {{customer}} AS customer, {{nation}} AS n1, {{nation}} AS n2
    WHERE s_suppkey = l_suppkey
      AND o_orderkey = l_orderkey
      AND c_custkey = o_custkey
      AND s_nationkey = n1.n_nationkey
      AND c_nationkey = n2.n_nationkey
      AND (
          (n1.n_name = {nation1:String} AND n2.n_name = {nation2:String})
          OR (n1.n_name = {nation2:String} AND n2.n_name = {nation1:String})
      )
      AND l_shipdate BETWEEN toDate('1995-01-01') AND toDate('1996-12-31')
) AS shipping
GROUP BY supp_nation, cust_nation, l_year
ORDER BY supp_nation, cust_nation, l_year
