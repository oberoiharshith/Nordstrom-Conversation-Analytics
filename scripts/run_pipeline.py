"""
End-to-end local runner.
Generates synthetic data, enriches transcripts, builds marts, and writes outputs.

Run:
  python -m scripts.run_pipeline
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch

from llm_enrichment.enrich_conversations import enrich_conversations

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "warehouse" / "out"
REPORTS_DIR = ROOT / "reports"


def gen_synth(
    seed: int = 7,
    n_customers: int = 1200,
    n_orders: int = 2200,
    n_convos: int = 2600,
) -> None:
    rng = np.random.default_rng(seed)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    customers = pd.DataFrame(
        {
            "customer_id": np.arange(1, n_customers + 1),
            "created_at": pd.Timestamp("2023-01-01")
            + pd.to_timedelta(rng.integers(0, 720, n_customers), unit="D"),
            "loyalty_tier": rng.choice(
                ["none", "silver", "gold", "icon"],
                size=n_customers,
                p=[0.55, 0.25, 0.16, 0.04],
            ),
            "region": rng.choice(
                ["west", "midwest", "south", "northeast"], size=n_customers
            ),
        }
    )

    orders = pd.DataFrame(
        {
            "order_id": np.arange(10001, 10001 + n_orders),
            "customer_id": rng.choice(customers["customer_id"], size=n_orders),
            "order_date": pd.Timestamp("2024-01-01")
            + pd.to_timedelta(rng.integers(0, 365, n_orders), unit="D"),
            "product_category": rng.choice(
                ["shoes", "apparel", "beauty", "accessories", "home"], size=n_orders
            ),
            "order_revenue": np.round(
                rng.lognormal(mean=np.log(85), sigma=0.5, size=n_orders), 2
            ),
            "delivery_days": rng.integers(1, 10, size=n_orders),
            "returned_flag": rng.choice([0, 1], size=n_orders, p=[0.86, 0.14]),
        }
    )

    reason_templates = [
        (
            "late_delivery",
            [
                "My package is late and I’m upset",
                "Where is my package, it’s delayed",
                "Not delivered yet, unacceptable",
            ],
        ),
        (
            "return_refund",
            [
                "I want a refund for this return",
                "Return and refund status please",
                "I was charged, need money back",
            ],
        ),
        (
            "damaged_item",
            [
                "Item arrived damaged",
                "Broken product, need replacement",
                "Defect on arrival, terrible experience",
            ],
        ),
        (
            "wrong_item",
            [
                "I received the wrong item",
                "Incorrect product delivered",
                "Not what I ordered",
            ],
        ),
        (
            "payment_issue",
            [
                "Payment failed but I was charged",
                "Billing issue on my card",
                "Charged twice, please fix",
            ],
        ),
        (
            "account_access",
            [
                "I can’t login to my account",
                "Password reset not working",
                "Account is locked",
            ],
        ),
        ("other", ["General question about sizing", "Store policy clarification", "Need help finding an item"]),
    ]
    reason_map = dict(reason_templates)

    convo_customer = rng.choice(customers["customer_id"], size=n_convos)
    convo_order = rng.choice(np.append(orders["order_id"].values, [None] * 500), size=n_convos)
    created_at = pd.Timestamp("2024-04-01") + pd.to_timedelta(rng.integers(0, 160, n_convos), unit="D")
    channel = rng.choice(["phone", "chat", "email"], size=n_convos, p=[0.25, 0.6, 0.15])
    agent_id = rng.integers(100, 220, size=n_convos)
    handle = np.clip(rng.normal(12, 6, size=n_convos), 2, 45)

    reasons = rng.choice([r[0] for r in reason_templates], size=n_convos, p=[0.22, 0.14, 0.12, 0.10, 0.10, 0.08, 0.24])
    transcripts = []
    for r in reasons:
        t = rng.choice(reason_map[r])
        if rng.random() < 0.55:
            t = t + ". Issue is still not fixed."
        else:
            t = t + ". Thanks, it’s resolved now."
        if rng.random() < 0.08:
            t = t + " I will cancel and never shop again."
        transcripts.append(t)

    conversations = pd.DataFrame(
        {
            "conversation_id": np.arange(500001, 500001 + n_convos),
            "customer_id": convo_customer,
            "order_id": convo_order,
            "created_at": created_at,
            "channel": channel,
            "agent_id": agent_id,
            "handle_time_min": np.round(handle, 2),
            "transcript": transcripts,
        }
    )

    customers.to_csv(RAW_DIR / "customers.csv", index=False)
    orders.to_csv(RAW_DIR / "orders.csv", index=False)
    conversations.to_csv(RAW_DIR / "conversations.csv", index=False)


def add_repeat_contact_flag(convos: pd.DataFrame) -> pd.DataFrame:
    df = convos.sort_values(["customer_id", "created_at"]).copy()
    df["prev_contact_at"] = df.groupby("customer_id")["created_at"].shift(1)
    df["days_since_prev"] = (df["created_at"] - df["prev_contact_at"]).dt.days
    df["repeat_contact_flag"] = ((df["days_since_prev"].notna()) & (df["days_since_prev"] <= 7)).astype(int)
    return df.drop(columns=["prev_contact_at", "days_since_prev"])


def metric_snapshot(fct_convos: pd.DataFrame) -> dict:
    return {
        "total_contacts": int(len(fct_convos)),
        "repeat_contact_rate": float(fct_convos["repeat_contact_flag"].mean()),
        "resolution_rate": float(fct_convos["resolved_flag"].mean()),
        "avg_handle_time_min": float(fct_convos["handle_time_min"].mean()),
        "revenue_at_risk": float(
            np.nansum(
                np.where(
                    fct_convos["churn_risk_flag"] == 1,
                    fct_convos["order_revenue"].fillna(0.0),
                    0.0,
                )
            )
        ),
    }


def make_dashboard_pdf(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    _, H = letter
    y = H - 0.8 * inch

    c.setFont("Helvetica-Bold", 18)
    c.drawString(0.9 * inch, y, "Dashboard Mockups (POC)")
    y -= 0.35 * inch
    c.setFont("Helvetica", 11)
    c.drawString(0.9 * inch, y, "Static mockups to show what would be built in Looker.")
    y -= 0.3 * inch

    def box(title: str, bullets: list[str]) -> None:
        nonlocal y
        c.setFont("Helvetica-Bold", 12)
        c.rect(0.9 * inch, y - 1.25 * inch, 6.9 * inch, 1.2 * inch, stroke=1, fill=0)
        c.drawString(1.05 * inch, y - 0.2 * inch, title)
        c.setFont("Helvetica", 10)
        yy = y - 0.45 * inch
        for b in bullets:
            c.drawString(1.05 * inch, yy, f"• {b}")
            yy -= 0.18 * inch
        y -= 1.45 * inch

    box(
        "Executive: CX Health",
        [
            "Resolution rate trend",
            "Repeat contact rate by contact reason",
            "Revenue at risk (proxy) by issue type",
            "Top drivers of unresolved contacts",
        ],
    )

    box(
        "Operations: Agent + Channel",
        [
            "Handle time by channel",
            "Resolution rate by agent cohort",
            "Unresolved drivers over time",
        ],
    )

    c.showPage()
    c.save()


def make_brief_pdf(path: Path, metrics: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    _, H = letter

    def para(text: str, y: float, size: int = 10, leading: int = 13, maxw: float = 6.9 * inch) -> float:
        c.setFont("Helvetica", size)
        x = 0.9 * inch
        words = text.split()
        line = ""
        lines: list[str] = []
        for w0 in words:
            t = (line + " " + w0).strip()
            if c.stringWidth(t, "Helvetica", size) <= maxw:
                line = t
            else:
                lines.append(line)
                line = w0
        if line:
            lines.append(line)
        for ln in lines:
            c.drawString(x, y, ln)
            y -= leading
        return y

    y = H - 0.85 * inch
    c.setFont("Helvetica-Bold", 16)
    c.drawString(0.9 * inch, y, "Executive Brief: Conversation Analytics Data Product (POC)")
    y -= 0.35 * inch

    y = para(
        "Goal: turn raw support transcripts into a governed, analytics-ready layer that explains why customers contact "
        "support, what drives repeat contacts, and where to invest to reduce friction.",
        y,
    )
    y -= 0.1 * inch

    c.setFont("Helvetica-Bold", 12)
    c.drawString(0.9 * inch, y, "Current snapshot (synthetic run)")
    y -= 0.2 * inch

    snapshot_lines = [
        f"Total contacts: {metrics['total_contacts']}",
        f"Repeat contact rate: {metrics['repeat_contact_rate'] * 100:.1f}%",
        f"Resolution rate: {metrics['resolution_rate'] * 100:.1f}%",
        f"Avg handle time: {metrics['avg_handle_time_min']:.1f} minutes",
        f"Revenue at risk (proxy): ${metrics['revenue_at_risk']:,.0f}",
    ]
    for line in snapshot_lines:
        y = para(line, y)

    y -= 0.1 * inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(0.9 * inch, y, "What’s built")
    y -= 0.2 * inch
    y = para(
        "Inputs: conversations, customers, orders. Pipeline: raw → staging → enrichment → marts (star schema) → "
        "semantic layer → dashboards. Enrichment produces contact_reason, sentiment, resolution_status, and churn_risk_flag.",
        y,
    )

    y -= 0.1 * inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(0.9 * inch, y, "Decisions enabled")
    y -= 0.2 * inch
    y = para(
        "1) Identify top drivers of repeat contacts and quantify impact. "
        "2) Improve resolution and handle time by channel and issue type. "
        "3) Prioritize fixes using a proxy of revenue at risk tied to high-risk conversations.",
        y,
    )

    c.showPage()
    c.save()


def main() -> None:
    gen_synth()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    conv = pd.read_csv(RAW_DIR / "conversations.csv", parse_dates=["created_at"])
    cust = (
        pd.read_csv(RAW_DIR / "customers.csv", parse_dates=["created_at"])
        .rename(columns={"created_at": "customer_created_at"})
        .copy()
    )
    ords = pd.read_csv(RAW_DIR / "orders.csv", parse_dates=["order_date"])

    enrichment = enrich_conversations(conv[["conversation_id", "transcript"]])
    fct = conv.merge(enrichment, on="conversation_id", how="left")
    fct["resolved_flag"] = (fct["resolution_status"] == "resolved").astype(int)
    fct = add_repeat_contact_flag(fct)

    fct = fct.merge(ords[["order_id", "order_revenue"]], on="order_id", how="left")

    kpi = (
        fct.assign(dt=fct["created_at"].dt.date)
        .groupby("dt", as_index=False)
        .agg(
            total_contacts=("conversation_id", "count"),
            resolution_rate=("resolved_flag", "mean"),
            avg_handle_time_min=("handle_time_min", "mean"),
            repeat_contact_rate=("repeat_contact_flag", "mean"),
            revenue_at_risk=(
                "order_revenue",
                lambda s: float(
                    np.nansum(
                        s[fct.loc[s.index, "churn_risk_flag"] == 1].fillna(0.0)
                    )
                ),
            ),
        )
    )

    fct.to_csv(OUT_DIR / "fct_conversations_enriched.csv", index=False)
    cust.to_csv(OUT_DIR / "dim_customer.csv", index=False)
    ords.to_csv(OUT_DIR / "fct_orders.csv", index=False)
    kpi.to_csv(OUT_DIR / "kpi_conversations_daily.csv", index=False)

    snap = metric_snapshot(fct)
    with open(REPORTS_DIR / "metrics_snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)

    # Generate / refresh PDFs
    make_dashboard_pdf(REPORTS_DIR / "dashboard_mockups.pdf")
    make_brief_pdf(REPORTS_DIR / "executive_brief.pdf", snap)

    print("Done. Outputs in warehouse/out and reports/")


if __name__ == "__main__":
    main()