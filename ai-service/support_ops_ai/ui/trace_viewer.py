"""Streamlit Trace Viewer UI.

Provides audit replay and visualization of decision chains.
"""

import streamlit as st
import pandas as pd
from datetime import datetime
from typing import Optional


def render_trace_viewer():
    """Render the trace viewer main page."""
    st.set_page_config(page_title="Trace Viewer - SupportOps AI", layout="wide")

    st.title("Audit Trace Viewer")
    st.markdown("Replay and analyze AI decision chains for debugging and compliance.")

    # Search filters
    with st.sidebar:
        st.header("Search")

        request_id = st.text_input("Request ID", placeholder="req-xxx")

        date_range = st.date_input(
            "Date Range",
            value=(datetime.now().date(), datetime.now().date()),
        )

        decision_filter = st.multiselect(
            "Decision",
            options=["auto_sent", "hitl", "escalate", "failed_safe"],
            default=["auto_sent", "hitl", "escalate", "failed_safe"],
        )

        st.divider()

        st.header("Metrics")
        total_traces = 156
        avg_confidence = 0.82
        auto_rate = 0.45

        st.metric("Total Traces", total_traces)
        st.metric("Avg Confidence", f"{avg_confidence:.0%}")
        st.metric("Auto-Reply Rate", f"{auto_rate:.0%}")

    # Main content
    if st.button("Search"):
        if request_id:
            trace = get_trace_by_id(request_id)
            if trace:
                render_trace_details(trace)
            else:
                st.error(f"Trace not found: {request_id}")
        else:
            st.info("Enter a Request ID to view a specific trace")
            render_sample_traces()


def render_sample_traces():
    """Render sample traces list."""
    traces = get_sample_traces()

    for trace in traces:
        with st.expander(
            f"{trace['request_id']} | {trace['decision']} | {trace['confidence']:.0%} | {trace['processing_time_ms']}ms"
        ):
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"**Ticket:** {trace['ticket_id']}")
                st.write(f"**Intent:** {trace['intent']}")
                st.write(f"**Sentiment:** {trace['sentiment']}")
            with col2:
                st.write(f"**Risk:** {trace['risk_score']:.0%}")
                st.write(f"**Steps:** {len(trace['steps'])}")
                st.write(f"**Errors:** {len(trace['errors'])}")


def render_trace_details(trace: dict):
    """Render detailed trace view."""
    # Header info
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Request ID", trace["request_id"])
    col2.metric("Decision", trace["decision"])
    col3.metric("Confidence", f"{trace['confidence']:.0%}")
    col4.metric("Processing Time", f"{trace['processing_time_ms']}ms")

    col5, col6, col7, col8 = st.columns(4)
    col5.metric("Intent", trace["intent"])
    col6.metric("Sentiment", trace["sentiment"])
    col7.metric("Risk Score", f"{trace['risk_score']:.0%}")
    col8.metric("Steps", len(trace["steps"]))

    # Step timeline
    st.subheader("Decision Chain Timeline")

    for i, step in enumerate(trace["steps"]):
        with st.container():
            step_col1, step_col2 = st.columns([1, 4])

            with step_col1:
                st.markdown(f"**{step['name']}**")
                st.caption(f"{step['duration_ms']}ms")

            with step_col2:
                status_icon = "✅" if step["status"] == "success" else "⚠️" if step["status"] == "warning" else "❌"
                st.write(f"{status_icon} {step['description']}")

                if step.get("details"):
                    with st.expander("Details"):
                        st.json(step["details"])

        if i < len(trace["steps"]) - 1:
            st.markdown("↓")

    # Errors section
    if trace["errors"]:
        st.subheader("Errors")
        for error in trace["errors"]:
            with st.error(f"{error['step']}: {error['message']}"):
                st.caption(f"Recoverable: {error['recoverable']}")

    # Timings chart
    st.subheader("Timing Breakdown")
    timings = {s["name"]: s["duration_ms"] for s in trace["steps"]}
    st.bar_chart(timings)

    # State snapshot
    with st.expander("Full State Snapshot"):
        st.json(trace.get("state_snapshot", {}))


def get_trace_by_id(request_id: str) -> Optional[dict]:
    """Get a specific trace by request ID."""
    # Simulated - in production, fetch from database
    traces = get_sample_traces()
    return next((t for t in traces if t["request_id"] == request_id), None)


def get_sample_traces() -> list[dict]:
    """Get sample traces for demo."""
    return [
        {
            "request_id": "req-abc123",
            "ticket_id": "TKT-001",
            "decision": "auto_sent",
            "confidence": 0.92,
            "risk_score": 0.15,
            "intent": "billing",
            "sentiment": "positive",
            "processing_time_ms": 1250,
            "steps": [
                {
                    "name": "N1_normalize",
                    "status": "success",
                    "description": "Ticket normalized and validated",
                    "duration_ms": 50,
                    "details": {"customer_email": "john@example.com"},
                },
                {
                    "name": "N2_classify",
                    "status": "success",
                    "description": "Intent: billing, Sentiment: positive",
                    "duration_ms": 450,
                    "details": {"intent": "billing", "confidence": 0.92},
                },
                {
                    "name": "N3_retrieve_context",
                    "status": "success",
                    "description": "Found 3 similar tickets, tier: starter",
                    "duration_ms": 320,
                    "details": {"similar_count": 3, "customer_tier": "starter"},
                },
                {
                    "name": "N4_score_and_decide",
                    "status": "success",
                    "description": "Confidence >= 0.90, auto-reply route",
                    "duration_ms": 80,
                    "details": {"decision": "auto_sent", "risk_score": 0.15},
                },
                {
                    "name": "N5_auto_reply",
                    "status": "success",
                    "description": "Auto-reply generated and sent",
                    "duration_ms": 250,
                    "details": {"tone": "professional"},
                },
                {
                    "name": "N8_log_finalize",
                    "status": "success",
                    "description": "Audit log written",
                    "duration_ms": 100,
                    "details": {"audit_id": "audit-001"},
                },
            ],
            "errors": [],
        },
        {
            "request_id": "req-def456",
            "ticket_id": "TKT-002",
            "decision": "hitl",
            "confidence": 0.78,
            "risk_score": 0.55,
            "intent": "account",
            "sentiment": "negative",
            "processing_time_ms": 980,
            "steps": [
                {
                    "name": "N1_normalize",
                    "status": "success",
                    "description": "Ticket normalized and validated",
                    "duration_ms": 45,
                    "details": {},
                },
                {
                    "name": "N2_classify",
                    "status": "success",
                    "description": "Intent: account, Sentiment: negative",
                    "duration_ms": 380,
                    "details": {"intent": "account", "confidence": 0.78},
                },
                {
                    "name": "N3_retrieve_context",
                    "status": "success",
                    "description": "Found 1 similar ticket, tier: enterprise",
                    "duration_ms": 290,
                    "details": {"similar_count": 1, "customer_tier": "enterprise"},
                },
                {
                    "name": "N4_score_and_decide",
                    "status": "success",
                    "description": "0.70 <= confidence < 0.90, HITL route",
                    "duration_ms": 65,
                    "details": {"decision": "hitl", "risk_score": 0.55},
                },
                {
                    "name": "N6_create_hitl_item",
                    "status": "success",
                    "description": "HITL item created for review",
                    "duration_ms": 150,
                    "details": {"hitl_id": "hitl-002"},
                },
                {
                    "name": "N8_log_finalize",
                    "status": "success",
                    "description": "Audit log written",
                    "duration_ms": 50,
                    "details": {},
                },
            ],
            "errors": [],
        },
        {
            "request_id": "req-ghi789",
            "ticket_id": "TKT-003",
            "decision": "escalate",
            "confidence": 0.45,
            "risk_score": 0.82,
            "intent": "billing",
            "sentiment": "negative",
            "processing_time_ms": 1100,
            "steps": [
                {
                    "name": "N1_normalize",
                    "status": "success",
                    "description": "Ticket normalized and validated",
                    "duration_ms": 55,
                    "details": {},
                },
                {
                    "name": "N2_classify",
                    "status": "warning",
                    "description": "Low confidence classification",
                    "duration_ms": 520,
                    "details": {"confidence": 0.45},
                },
                {
                    "name": "N3_retrieve_context",
                    "status": "success",
                    "description": "Enterprise customer, 2 escalations in 30d",
                    "duration_ms": 310,
                    "details": {"is_enterprise": True, "escalation_count": 2},
                },
                {
                    "name": "N4_score_and_decide",
                    "status": "success",
                    "description": "High risk + low confidence, escalate",
                    "duration_ms": 75,
                    "details": {"decision": "escalate", "risk_score": 0.82},
                },
                {
                    "name": "N7_escalate",
                    "status": "success",
                    "description": "Escalated to billing queue",
                    "duration_ms": 100,
                    "details": {"queue": "billing"},
                },
                {
                    "name": "N8_log_finalize",
                    "status": "success",
                    "description": "Audit log written",
                    "duration_ms": 40,
                    "details": {},
                },
            ],
            "errors": [
                {
                    "step": "N2_classify",
                    "message": "Low confidence classification - may need human review",
                    "recoverable": True,
                },
            ],
        },
    ]


if __name__ == "__main__":
    render_trace_viewer()
