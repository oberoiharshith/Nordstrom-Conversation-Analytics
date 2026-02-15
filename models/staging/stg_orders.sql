-- staging: orders
SELECT
  order_id,
  customer_id,
  order_date,
  product_category,
  order_revenue,
  delivery_days,
  returned_flag
FROM raw_orders;
