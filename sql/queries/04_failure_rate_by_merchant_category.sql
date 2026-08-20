-- Question: Which merchant categories have the highest failure rates?
--
-- Excludes categories with thin volume, because a 100% failure rate over
-- four transactions is noise, not a finding. Stating the threshold in the
-- query is more honest than silently ranking small samples.
SELECT merchant_category,
       COUNT(*)                                            AS total_transactions,
       COUNT(*) FILTER (WHERE status = 'FAILED')           AS failed_transactions,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')
             / NULLIF(COUNT(*), 0), 2)                     AS failure_rate_pct
FROM transactions
GROUP BY merchant_category
HAVING COUNT(*) >= 1000
ORDER BY failure_rate_pct DESC;
