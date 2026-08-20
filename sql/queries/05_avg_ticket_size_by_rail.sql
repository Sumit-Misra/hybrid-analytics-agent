-- Question: What is the average and median transaction value by rail?
--
-- Uses the generated amount column (rupees), not amount_minor (paise).
-- Median is reported alongside the mean because payment amounts are
-- heavily right-skewed and the mean alone is misleading.
SELECT rail,
       COUNT(*)                                                     AS transactions,
       ROUND(AVG(amount), 2)                                        AS mean_amount,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY amount)::NUMERIC, 2)
                                                                    AS median_amount,
       ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY amount)::NUMERIC, 2)
                                                                    AS p95_amount,
       ROUND(SUM(amount), 2)                                        AS total_value
FROM transactions
GROUP BY rail
ORDER BY mean_amount DESC;
