-- Global sales opportunity.
SELECT cntrycode, count() AS numcust, sum(c_acctbal) AS totacctbal
FROM (
    SELECT substring(c_phone, 1, 2) AS cntrycode, c_acctbal
    FROM {{customer}} AS customer
    WHERE substring(c_phone, 1, 2) IN ({i1:String}, {i2:String}, {i3:String}, {i4:String},
                                       {i5:String}, {i6:String}, {i7:String})
      AND c_acctbal > (
          SELECT avg(c2.c_acctbal)
          FROM {{customer}} AS c2
          WHERE c2.c_acctbal > 0.00
            AND substring(c2.c_phone, 1, 2) IN ({i1:String}, {i2:String}, {i3:String}, {i4:String},
                                                {i5:String}, {i6:String}, {i7:String})
      )
      AND NOT EXISTS (
          SELECT 1
          FROM {{orders}} AS orders
          WHERE o_custkey = c_custkey
      )
) AS custsale
GROUP BY cntrycode
ORDER BY cntrycode
