"""Streamlit HITL Queue UI.

Provides human-in-the-loop review interface for ticket triage.
"""

import streamlit as st
import pandas as pd
from datetime import datetime
from typing import Optional

# Simulated data for demo (in production, fetch from database)
SIMULATED_HITL_ITEMS = [
    {
        "id": 1,
        "ticket_id": "TKT-001",
        "subject": "Cannot access my account after password reset",
        "customer_email": "john@example.com",
        "intent": "account",
        "sentiment": "negative",
        "confidence": 0.75,
        "risk_score": 0.45,
        "draft_reply": """Hi John,

I understand how frustrating it must be to have trouble accessing your account after a password reset. I've looked into this and see that your account is currently locked due to multiple failed login attempts.

To unlock your account:
1. Wait 30 minutes for automatic unlock, OR
2. Contact our support team directly with your account email

I've also reset your login attempts counter, so you should be able to log in shortly.

Apologies for the inconvenience. Let me know if you need further assistance!

Best regards,
The Support Team""",
        "priority": "high",
        "created_at": datetime.utcnow(),
    },
    {
        "id": 2,
        "ticket_id": "TKT-002",
        "subject": "Feature request: Dark mode",
        "customer_email": "jane@example.com",
        "intent": "feature_request",
        "sentiment": "positive",
        "confidence": 0.82,
        "risk_score": 0.15,
        "draft_reply": """Hi Jane,

Thanks for reaching out with your feature request for dark mode! This is something our product team has been hearing more about recently.

I've passed your request directly to our product roadmap team. While I can't make promises about specific timelines, I can confirm this is now tracked in our system.

As a workaround, some users have mentioned using browser extensions that add dark mode to any website.

Thanks again for taking the time to share your feedback!

Best,
The Support Team""",
        "priority": "low",
        "created_at": datetime.utcnow(),
    },
    {
        "id": 3,
        "ticket_id": "TKT-003",
        "subject": "Billing question - double charged?",
        "customer_email": "bob@company.com",
        "intent": "billing",
        "sentiment": "neutral",
        "confidence": 0.78,
        "risk_score": 0.55,
        "draft_reply": """Hi Bob,

Thanks for reaching out about your billing concern. I can see your account and want to make sure we get this sorted out.

Looking at your recent invoices, I can confirm there was a duplicate charge on [date]. This appears to have been caused by a system hiccup when your subscription renewed.

I've already initiated a refund for the duplicate amount ($XX.XX), which should appear in your account within 3-5 business days.

I apologize for this error and any confusion it caused. Please don't hesitate to reach out if you have any other questions.

Best regards,
The Support Team""",
        "priority": "medium",
        "created_at": datetime.utcnow(),
    },
]


def render_hitl_queue():
    """Render the HITL queue main page."""
    st.set_page_config(page_title="HITL Queue - SupportOps AI", layout="wide")

    st.title("Human-in-the-Loop Queue")
    st.markdown("Review and approve/reject AI-generated responses before sending.")

    # Sidebar filters
    with st.sidebar:
        st.header("Filters")

        priority_filter = st.multiselect(
            "Priority",
            options=["urgent", "high", "medium", "low"],
            default=["urgent", "high", "medium", "low"],
        )

        intent_filter = st.multiselect(
            "Intent",
            options=["billing", "bug", "account", "feature_request", "general", "technical"],
            default=["billing", "bug", "account", "feature_request", "general", "technical"],
        )

        confidence_range = st.slider(
            "Confidence Range",
            min_value=0.0,
            max_value=1.0,
            value=(0.7, 1.0),
            step=0.01,
        )

        st.divider()

        stats = get_queue_stats()
        st.metric("Pending Items", stats["pending"])
        st.metric("Avg Confidence", f"{stats['avg_confidence']:.2%}")
        st.metric("Avg Risk", f"{stats['avg_risk']:.2%}")

    # Filter items
    filtered_items = [
        item for item in SIMULATED_HITL_ITEMS
        if item["priority"] in priority_filter
        and item["intent"] in intent_filter
        and item["confidence"] >= confidence_range[0]
        and item["confidence"] <= confidence_range[1]
    ]

    # Main content
    if not filtered_items:
        st.info("No items match your filters. Try adjusting the criteria.")
        return

    # Item selector
    selected_id = st.selectbox(
        "Select Item to Review",
        options=[item["id"] for item in filtered_items],
        format_func=lambda x: f"{[item['ticket_id'] for item in filtered_items if item['id']==x][0]} - {[item['subject'] for item in filtered_items if item['id']==x][0][:50]}...",
    )

    if selected_id:
        render_review_item(selected_id, filtered_items)


def render_review_item(item_id: int, items: list):
    """Render a single review item."""
    item = next(i for i in items if i["id"] == item_id)

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("Ticket Details")
        st.text_input("Ticket ID", value=item["ticket_id"], disabled=True)
        st.text_input("Customer", value=item["customer_email"], disabled=True)
        st.text_input("Subject", value=item["subject"], disabled=True)

        # Risk indicators
        risk_col1, risk_col2, risk_col3 = st.columns(3)
        risk_col1.metric("Intent", item["intent"])
        risk_col2.metric("Sentiment", item["sentiment"])
        risk_col3.metric("Priority", item["priority"])

        confidence_color = (
            "green" if item["confidence"] >= 0.85
            else "orange" if item["confidence"] >= 0.75
            else "red"
        )
        st.markdown(
            f"**AI Confidence:** <span style='color:{confidence_color}'>{item['confidence']:.0%}</span>",
            unsafe_allow_html=True,
        )
        st.progress(item["confidence"])

        risk_color = (
            "green" if item["risk_score"] < 0.3
            else "orange" if item["risk_score"] < 0.6
            else "red"
        )
        st.markdown(
            f"**Risk Score:** <span style='color:{risk_color}'>{item['risk_score']:.0%}</span>",
            unsafe_allow_html=True,
        )
        st.progress(item["risk_score"])

    with col2:
        st.subheader("AI Draft Reply")
        draft = st.text_area(
            "Draft Content",
            value=item["draft_reply"],
            height=300,
            disabled=True,
        )

    # Action buttons
    st.divider()
    st.subheader("Review Actions")

    action_col1, action_col2, action_col3 = st.columns([1, 1, 1])

    with action_col1:
        if st.button("Approve & Send", type="primary", use_container_width=True):
            st.success(f"Approved: {item['ticket_id']} - Reply sent to {item['customer_email']}")

    with action_col2:
        edited_draft = st.text_area(
            "Edit Draft",
            value=item["draft_reply"],
            height=150,
            key=f"edit_{item_id}",
        )
        if st.button("Approve with Edits", use_container_width=True):
            st.success(f"Edited reply approved: {item['ticket_id']}")

    with action_col3:
        rejection_reason = st.text_area(
            "Rejection Reason",
            placeholder="Why is this being rejected?",
            height=100,
            key=f"reject_{item_id}",
        )
        if st.button("Reject", type="secondary", use_container_width=True):
            if rejection_reason:
                st.warning(f"Rejected: {item['ticket_id']} - {rejection_reason}")
            else:
                st.error("Please provide a rejection reason")

    # Review checklist per SOP-SUP-003
    with st.expander("Review Checklist (SOP-SUP-003)"):
        st.checkbox("Original ticket text reviewed")
        st.checkbox("Customer context considered (tier, history)")
        st.checkbox("Similar past tickets reviewed")
        st.checkbox("Proposed action and confidence verified")
        st.checkbox("Risk rationale understood")


def get_queue_stats() -> dict:
    """Get queue statistics."""
    items = SIMULATED_HITL_ITEMS
    return {
        "pending": len(items),
        "avg_confidence": sum(i["confidence"] for i in items) / len(items) if items else 0,
        "avg_risk": sum(i["risk_score"] for i in items) / len(items) if items else 0,
    }


if __name__ == "__main__":
    render_hitl_queue()
