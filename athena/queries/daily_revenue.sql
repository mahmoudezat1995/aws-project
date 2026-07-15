SELECT
    date(transaction_ts)               AS sale_date,
    count(DISTINCT order_id)           AS orders,
    sum(net_revenue)                   AS net_revenue,
    round(avg(order_total), 2)         AS avg_order_value,
    sum(item_count)                    AS units_sold
FROM omniretail_curated.transactions
WHERE year = '2026'
  AND month = '07'
GROUP BY date(transaction_ts)
ORDER BY sale_date;
