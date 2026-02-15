-- mart: daily KPI table (grain: date)
SELECT
  DATE(created_at) AS dt,
  COUNT(*) AS total_contacts,
  SUM(resolved_flag) * 1.0 / COUNT(*) AS resolution_rate,
  AVG(handle_time_min) AS avg_handle_time_min,
  SUM(CASE WHEN repeat_contact_flag = 1 THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS repeat_contact_rate,
  SUM(CASE WHEN churn_risk_flag = 1 THEN COALESCE(order_revenue,0) ELSE 0 END) AS revenue_at_risk
FROM fct_conversations_enriched;
