-- Question: How has the UPI failure rate changed month over month?
--
-- Trend query. The July 2026 row should stand out, which is the planted
-- remitter-bank outage recorded in eval/planted_anomalies.json.
SELECT to_char(occurred_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM') AS month,
       COUNT(*)                                            AS total_transactions,
       COUNT(*) FILTER (WHERE status = 'FAILED')           AS failed_transactions,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')
             / NULLIF(COUNT(*), 0), 2)                     AS failure_rate_pct
FROM transactions
WHERE rail = 'UPI'
GROUP BY 1
ORDER BY 1;
