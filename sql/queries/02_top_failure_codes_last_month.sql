-- Question: Which failure codes were most common last month, and what do
-- they mean?
--
-- This is the SQL half of the headline hybrid question. It joins to
-- response_codes on BOTH rail and code, because codes are namespaced per
-- scheme: card 91 and IMPS 91 are different rows.
WITH bounds AS (
    SELECT date_trunc(
               'month',
               MAX(occurred_at AT TIME ZONE 'Asia/Kolkata')
           ) AS month_start
    FROM transactions
)
SELECT t.rail,
       t.response_code,
       r.short_description,
       r.category,
       r.is_retriable,
       COUNT(*) AS failure_count
FROM transactions t
JOIN response_codes r
  ON t.rail = r.rail
 AND t.response_code = r.code
CROSS JOIN bounds b
WHERE t.status = 'FAILED'
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' >= b.month_start
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' <  b.month_start + INTERVAL '1 month'
GROUP BY t.rail, t.response_code, r.short_description, r.category, r.is_retriable
ORDER BY failure_count DESC
LIMIT 10;
