"""
Conversation enrichment: transcript -> structured attributes.

Default uses a lightweight rule-based classifier so the repo runs offline.
Optional LLM hook is shown but disabled.

Outputs schema:
conversation_id, contact_reason, sentiment, resolution_status, churn_risk_flag
"""
from __future__ import annotations
import re
import pandas as pd

REASONS = {
    "late_delivery": [r"late", r"delayed", r"where is my package", r"not delivered"],
    "return_refund": [r"return", r"refund", r"chargeback", r"money back"],
    "damaged_item": [r"damaged", r"broken", r"defect", r"scratched"],
    "wrong_item": [r"wrong item", r"incorrect", r"not what i ordered"],
    "payment_issue": [r"payment", r"card", r"charged", r"billing"],
    "account_access": [r"login", r"account", r"password", r"locked"],
}

NEG = [r"angry", r"upset", r"terrible", r"worst", r"hate", r"cancel", r"unacceptable", r"frustrat"]
POS = [r"thanks", r"thank you", r"great", r"appreciate", r"awesome", r"love"]
RESOLVED = [r"resolved", r"fixed", r"taken care", r"issue is closed", r"all set"]
UNRESOLVED = [r"still not", r"hasn't", r"no response", r"unresolved", r"not fixed", r"won't work"]
CHURN = [r"cancel", r"never again", r"stop shopping", r"closing my account", r"switching"]

def _match_any(patterns, text: str) -> bool:
    for p in patterns:
        if re.search(p, text, flags=re.IGNORECASE):
            return True
    return False

def classify_transcript(transcript: str) -> dict:
    t = transcript.strip()
    reason = "other"
    for k, pats in REASONS.items():
        if _match_any(pats, t):
            reason = k
            break

    if _match_any(NEG, t) and not _match_any(POS, t):
        sentiment = "negative"
    elif _match_any(POS, t) and not _match_any(NEG, t):
        sentiment = "positive"
    else:
        sentiment = "neutral"

    if _match_any(RESOLVED, t) and not _match_any(UNRESOLVED, t):
        resolution_status = "resolved"
    elif _match_any(UNRESOLVED, t) and not _match_any(RESOLVED, t):
        resolution_status = "unresolved"
    else:
        resolution_status = "unresolved"

    churn_risk_flag = 1 if _match_any(CHURN, t) else 0

    return {
        "contact_reason": reason,
        "sentiment": sentiment,
        "resolution_status": resolution_status,
        "churn_risk_flag": churn_risk_flag,
    }

def enrich_conversations(conversations: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, r in conversations.iterrows():
        attrs = classify_transcript(str(r["transcript"]))
        rows.append({"conversation_id": r["conversation_id"], **attrs})
    return pd.DataFrame(rows)

# Optional LLM integration placeholder:
# def enrich_with_llm(conversations: pd.DataFrame, api_key: str) -> pd.DataFrame:
#     raise NotImplementedError
