-- Question: Which failure code increased the most last month compared with
-- the month before?
--
-- The reconciliation anchor for the hybrid path. Ranks by absolute
-- increase; ranking by percentage change would let a code going from 1 to
-- 8 outrank one going from 111 to 399.
WITH bounds AS (
    SELECT date_trunc(
               'month',
               MAX(occurred_at AT TIME ZONE 'Asia/Kolkata')
           ) AS month_start
    FROM transactions
),
windowed AS (
    SELECT t.rail,
           t.response_code,
           CASE
               WHEN t.occurred_at AT TIME ZONE 'Asia/Kolkata' >= b.month_start
                   THEN 'current'
               ELSE 'previous'
           END AS period
    FROM transactions t
    CROSS JOIN bounds b
    WHERE t.status = 'FAILED'
      AND t.occurred_at AT TIME ZONE 'Asia/Kolkata'
              >= b.month_start - INTERVAL '1 month'
      AND t.occurred_at AT TIME ZONE 'Asia/Kolkata'
              <  b.month_start + INTERVAL '1 month'
)
SELECT w.rail,
       w.response_code,
       r.short_description,
       r.category,
       COUNT(*) FILTER (WHERE w.period = 'previous') AS previous_month,
       COUNT(*) FILTER (WHERE w.period = 'current')  AS current_month,
       COUNT(*) FILTER (WHERE w.period = 'current')
           - COUNT(*) FILTER (WHERE w.period = 'previous') AS absolute_increase
FROM windowed w
JOIN response_codes r
  ON w.rail = r.rail
 AND w.response_code = r.code
GROUP BY w.rail, w.response_code, r.short_description, r.category
ORDER BY absolute_increase DESC
LIMIT 10;
