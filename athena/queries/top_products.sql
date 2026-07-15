SELECT
    sku,
    product_name,
    category,
    sum(quantity)      AS units_sold,
    sum(line_revenue)  AS revenue
FROM omniretail_curated.order_items
WHERE year = '2026'
  AND month = '07'
  AND region = 'US-WEST'
GROUP BY sku, product_name, category
ORDER BY revenue DESC
LIMIT 10;
