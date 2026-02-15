-- mart: enriched conversation fact (grain: 1 row per conversation)
SELECT
  c.conversation_id,
  c.customer_id,
  c.order_id,
  c.created_at,
  c.channel,
  c.agent_id,
  c.handle_time_min,
  e.contact_reason,
  e.sentiment,
  e.resolution_status,
  e.churn_risk_flag,
  CASE WHEN e.resolution_status = 'resolved' THEN 1 ELSE 0 END AS resolved_flag
FROM stg_conversations c
LEFT JOIN conv_enrichment e
  ON c.conversation_id = e.conversation_id;
