-- Question: What was the failure rate for each rail last month?
--
-- Time windows are anchored to MAX(occurred_at) in the table, not to
-- now(), so this query returns the same answer whenever it is run.
-- Months are grouped in IST: occurred_at is TIMESTAMPTZ stored in UTC,
-- and naive grouping would misfile every transaction before 05:30 IST.
WITH bounds AS (
    SELECT date_trunc(
               'month',
               MAX(occurred_at AT TIME ZONE 'Asia/Kolkata')
           ) AS month_start
    FROM transactions
)
SELECT t.rail,
       COUNT(*)                                             AS total_transactions,
       COUNT(*) FILTER (WHERE t.status = 'FAILED')          AS failed_transactions,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')
             / NULLIF(COUNT(*), 0), 2)                      AS failure_rate_pct
FROM transactions t, bounds b
WHERE t.occurred_at AT TIME ZONE 'Asia/Kolkata' >= b.month_start
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' <  b.month_start + INTERVAL '1 month'
GROUP BY t.rail
ORDER BY failure_rate_pct DESC;
