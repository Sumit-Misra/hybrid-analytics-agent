-- Question: What share of failures are retriable, broken down by rail?
--
-- Only answerable by joining the reference table, since retriability is a
-- scheme property rather than a transaction property. This is the shape of
-- question that pushes the router toward the SQL path even though it uses
-- documentation-like vocabulary.
SELECT t.rail,
       COUNT(*)                                            AS total_failures,
       COUNT(*) FILTER (WHERE r.is_retriable)              AS retriable_failures,
       ROUND(100.0 * COUNT(*) FILTER (WHERE r.is_retriable)
             / NULLIF(COUNT(*), 0), 2)                     AS retriable_pct,
       ROUND(SUM(t.amount) FILTER (WHERE r.is_retriable), 2)
                                                           AS retriable_value
FROM transactions t
JOIN response_codes r
  ON t.rail = r.rail
 AND t.response_code = r.code
WHERE t.status = 'FAILED'
GROUP BY t.rail
ORDER BY total_failures DESC;
