SELECT
    region,
    channel,
    sum(order_count)                                   AS orders,
    sum(net_revenue)                                   AS net_revenue,
    sum(units_sold)                                    AS units_sold,
    round(sum(gross_revenue) / nullif(sum(order_count), 0), 2) AS avg_order_value
FROM omniretail_aggregated.daily_sales_by_region_channel
WHERE sale_date BETWEEN date '2026-07-01' AND date '2026-07-31'
GROUP BY region, channel
ORDER BY net_revenue DESC;
