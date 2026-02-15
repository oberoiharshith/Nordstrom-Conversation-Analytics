-- staging: customers
SELECT
  customer_id,
  created_at AS customer_created_at,
  loyalty_tier,
  region
FROM raw_customers;
