-- staging: conversations
SELECT
  conversation_id,
  customer_id,
  order_id,
  created_at,
  channel,
  agent_id,
  handle_time_min,
  transcript
FROM raw_conversations;
