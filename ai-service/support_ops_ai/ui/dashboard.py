"""Main Streamlit Dashboard for SupportOps AI.

Provides navigation between HITL Queue, Trace Viewer, and Metrics.
"""

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta


def render_dashboard():
    """Render the main dashboard."""
    st.set_page_config(
        page_title="SupportOps AI - Dashboard",
        layout="wide",
        page_icon="🤖",
    )

    # Sidebar navigation
    st.sidebar.title("SupportOps AI")
    st.sidebar.image("https://via.placeholder.com/150x50?text=SupportOps", width=150)

    page = st.sidebar.radio(
        "Navigation",
        options=["Dashboard", "HITL Queue", "Trace Viewer", "Metrics", "Settings"],
    )

    st.sidebar.divider()

    # Quick stats
    st.sidebar.subheader("Quick Stats")
    st.sidebar.metric("Today's Tickets", 47)
    st.sidebar.metric("Auto-Reply Rate", "62%")
    st.sidebar.metric("Avg Response Time", "2.3m")

    if page == "Dashboard":
        render_home()
    elif page == "HITL Queue":
        from ui.hitl_queue import render_hitl_queue
        render_hitl_queue()
    elif page == "Trace Viewer":
        from ui.trace_viewer import render_trace_viewer
        render_trace_viewer()
    elif page == "Metrics":
        render_metrics()
    elif page == "Settings":
        render_settings()


def render_home():
    """Render dashboard home page."""
    st.title("SupportOps AI Dashboard")
    st.markdown("Autonomous support triage agent with human-in-the-loop oversight.")

    # Quick actions
    st.subheader("Quick Actions")
    action_col1, action_col2, action_col3 = st.columns(3)

    with action_col1:
        if st.button("View HITL Queue", use_container_width=True):
            st.session_state["page"] = "HITL Queue"
            st.rerun()

    with action_col2:
        if st.button("View Recent Traces", use_container_width=True):
            st.session_state["page"] = "Trace Viewer"
            st.rerun()

    with action_col3:
        if st.button("Run Batch Test", use_container_width=True):
            st.info("Batch test functionality coming soon")

    # Recent activity
    st.subheader("Recent Activity")

    # Metrics overview
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Tickets Today", "47", "+12%")
    col2.metric("Auto-Replied", "29", "+5%")
    col3.metric("HITL Queue", "12", "-3")
    col4.metric("Escalated", "6", "+1")

    # Charts
    st.subheader("Today's Performance")
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.caption("Decision Distribution")
        decision_data = {
            "Auto-Reply": 29,
            "HITL Review": 12,
            "Escalated": 6,
        }
        st.bar_chart(decision_data)

    with chart_col2:
        st.caption("Processing Time Trend")
        time_data = pd.DataFrame(
            {
                "Time": [f"{h}:00" for h in range(9, 18)],
                "Avg Time (ms)": [1200, 1100, 980, 1150, 1300, 1050, 1250, 1100, 1000],
            }
        ).set_index("Time")
        st.line_chart(time_data)

    # Recent traces
    st.subheader("Recent Traces")
    traces = [
        {"id": "req-abc123", "decision": "auto_sent", "confidence": 0.92, "time": "2 min ago"},
        {"id": "req-def456", "decision": "hitl", "confidence": 0.78, "time": "5 min ago"},
        {"id": "req-ghi789", "decision": "escalate", "confidence": 0.45, "time": "8 min ago"},
        {"id": "req-jkl012", "decision": "auto_sent", "confidence": 0.95, "time": "12 min ago"},
    ]
    st.table(pd.DataFrame(traces))


def render_metrics():
    """Render metrics page."""
    st.title("Metrics & Analytics")

    # Date range selector
    date_range = st.date_input(
        "Date Range",
        value=(datetime.now() - timedelta(days=7), datetime.now()),
        key="metrics_date",
    )

    # Key metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Auto-Reply Rate", "62%", "+3%")
    col2.metric("HITL Override Rate", "8%", "-2%")
    col3.metric("Escalation Precision", "94%", "+1%")
    col4.metric("Avg Latency", "1.8s", "-200ms")

    # Detailed charts
    st.subheader("Auto-Reply Rate Trend")
    auto_rate_data = pd.DataFrame(
        {
            "Date": [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7, -1, -1)],
            "Rate": [0.55, 0.58, 0.52, 0.61, 0.59, 0.63, 0.60, 0.62],
        }
    ).set_index("Date")
    st.line_chart(auto_rate_data)

    st.subheader("Intent Distribution")
    intent_data = {
        "billing": 45,
        "bug": 32,
        "account": 28,
        "feature_request": 22,
        "technical": 18,
        "general": 15,
    }
    st.bar_chart(intent_data)

    # Confidence bands breakdown
    st.subheader("Confidence Bands (SOP-SUP-001)")
    band_data = {
        "High (≥0.90)": 120,
        "Medium (0.70-0.89)": 85,
        "Low (<0.70)": 45,
    }
    st.bar_chart(band_data)

    # Export option
    st.subheader("Export")
    export_format = st.selectbox("Format", ["CSV", "JSON", "PDF"])
    if st.button("Generate Report"):
        st.success(f"{export_format} report generated successfully")


def render_settings():
    """Render settings page."""
    st.title("Settings")

    # SOP Configuration
    st.subheader("SOP Configuration (SOP-SUP-001)")

    st.write("**Confidence Bands**")
    col1, col2, col3 = st.columns(3)
    col1.number_input("Auto-Reply Threshold", value=0.90, step=0.01, format="%.2f")
    col2.number_input("HITL Upper Bound", value=0.89, step=0.01, format="%.2f")
    col3.number_input("HITL Lower Bound", value=0.70, step=0.01, format="%.2f")

    st.write("**Risk Thresholds**")
    st.slider("High Risk Threshold", 0.0, 1.0, 0.70, format="%.2f")
    st.slider("Escalation Risk Threshold", 0.0, 1.0, 0.50, format="%.2f")

    # Blocked Keywords
    st.subheader("Blocked Keywords (SOP-SUP-002)")
    blocked_keywords = st.text_area(
        "Keywords that trigger escalation",
        value="lawsuit,attorney,gdpr,data breach,security incident",
        help="Comma-separated list of keywords",
    )

    # Integrations
    st.subheader("Integrations")
    st.text_input("OpenAI API Key", type="password")
    st.text_input("Freshdesk API Key", type="password")
    st.text_input("HubSpot API Key", type="password")

    # Save button
    st.divider()
    if st.button("Save Settings", type="primary"):
        st.success("Settings saved successfully")


if __name__ == "__main__":
    render_dashboard()
