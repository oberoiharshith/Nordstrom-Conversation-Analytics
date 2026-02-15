-- mart: customer dimension
SELECT
  customer_id,
  customer_created_at,
  loyalty_tier,
  region
FROM stg_customers;
