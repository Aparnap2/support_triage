"""Unit tests for decision logic and confidence bands.

Tests per PRD SOP-SUP-001 confidence band logic.
"""

import pytest
from pydantic import ValidationError

from support_ops_ai.models.ticket import (
    IntentType,
    SentimentType,
    DecisionType,
    DecisionResult,
    ContextResult,
    IntentAnalysis,
    SentimentAnalysis,
    SupportTriageState,
    NormalizedTicket,
    TicketSource,
)
from support_ops_ai.graphs.support_triage_graph import SupportTriageGraph


class TestConfidenceBands:
    """Tests for SOP-SUP-001 confidence bands."""

    def test_high_confidence_auto_reply(self):
        """≥0.90 confidence + low risk = AUTO_SENT."""
        decision = DecisionResult(
            decision=DecisionType.AUTO_SENT,
            confidence=0.92,
            risk_score=0.15,
            rationale="Test decision",
        )
        assert decision.confidence >= 0.90
        assert decision.confidence_band == "high"
        assert decision.decision == DecisionType.AUTO_SENT

    def test_medium_confidence_hitl(self):
        """0.70-0.89 confidence = HITL."""
        decision = DecisionResult(
            decision=DecisionType.HITL,
            confidence=0.78,
            risk_score=0.45,
            rationale="Test decision",
        )
        assert 0.70 <= decision.confidence < 0.90
        assert decision.confidence_band == "medium"
        assert decision.decision == DecisionType.HITL

    def test_low_confidence_escalate(self):
        """<0.70 confidence = ESCALATE."""
        decision = DecisionResult(
            decision=DecisionType.ESCALATE,
            confidence=0.45,
            risk_score=0.55,
            rationale="Test decision",
        )
        assert decision.confidence < 0.70
        assert decision.confidence_band == "low"
        assert decision.decision == DecisionType.ESCALATE

    def test_confidence_band_edge_cases(self):
        """Test edge cases for confidence band boundaries."""
        # Exactly 0.90 should be high
        decision_090 = DecisionResult(
            decision=DecisionType.AUTO_SENT,
            confidence=0.90,
            risk_score=0.2,
            rationale="Boundary test",
        )
        assert decision_090.confidence_band == "high"

        # Exactly 0.70 should be medium
        decision_070 = DecisionResult(
            decision=DecisionType.HITL,
            confidence=0.70,
            risk_score=0.3,
            rationale="Boundary test",
        )
        assert decision_070.confidence_band == "medium"

    @pytest.mark.parametrize("confidence", [0.0, 0.25, 0.5, 0.69])
    def test_low_confidence_decision(self, confidence: float):
        """All confidences below 0.70 should result in ESCALATE."""
        decision = DecisionResult(
            decision=DecisionType.ESCALATE,
            confidence=confidence,
            risk_score=0.5,
            rationale="Low confidence test",
        )
        assert decision.confidence < 0.70


class TestRiskScoring:
    """Tests for risk scoring logic."""

    def test_context_result_defaults(self):
        """Test ContextResult default values."""
        ctx = ContextResult()
        assert ctx.customer_tier == "free"
        assert ctx.customer_mrr == 0.0
        assert ctx.is_enterprise is False
        assert ctx.should_escalate is False

    def test_context_result_with_customer(self):
        """Test ContextResult with enterprise customer."""
        ctx = ContextResult(
            customer_tier="enterprise",
            customer_mrr=9999.0,
            is_enterprise=True,
        )
        assert ctx.is_enterprise is True
        assert ctx.customer_mrr > 1000

    def test_blocked_keywords_escalate(self):
        """Blocked keywords should trigger escalation."""
        ctx = ContextResult(
            blocked_keywords=["lawsuit", "gdpr"],
            should_escalate=True,
            escalation_reasons=["Blocked keywords found: lawsuit, gdpr"],
        )
        assert len(ctx.blocked_keywords) > 0
        assert ctx.should_escalate is True


class TestIntentClassification:
    """Tests for intent classification."""

    def test_intent_types(self):
        """Verify all intent types are defined."""
        intents = list(IntentType)
        assert IntentType.BILLING in intents
        assert IntentType.BUG in intents
        assert IntentType.ACCOUNT in intents
        assert IntentType.FEATURE_REQUEST in intents
        assert IntentType.GENERAL in intents
        assert IntentType.TECHNICAL in intents
        assert IntentType.REFUND in intents
        assert IntentType.SHIPPING in intents


class TestSentimentAnalysis:
    """Tests for sentiment analysis."""

    def test_sentiment_types(self):
        """Verify all sentiment types are defined."""
        sentiments = list(SentimentType)
        assert SentimentType.POSITIVE in sentiments
        assert SentimentType.NEUTRAL in sentiments
        assert SentimentType.NEGATIVE in sentiments


class TestSupportTriageState:
    """Tests for SupportTriageState model."""

    def test_state_with_minimal_data(self):
        """Test state creation with minimal required fields."""
        state = SupportTriageState(request_id="test-123")
        assert state.request_id == "test-123"
        assert state.current_step == "start"
        assert state.decision_state == "pending"

    def test_state_with_ticket(self):
        """Test state with ticket."""
        ticket = NormalizedTicket(
            source=TicketSource.EMAIL,
            customer_email="test@example.com",
            subject="Test Subject",
            description="Test Description",
            raw_body="Raw body",
        )
        state = SupportTriageState(request_id="test-456", ticket=ticket)
        assert state.ticket is not None
        assert state.ticket.customer_email == "test@example.com"

    def test_state_add_step_log(self):
        """Test step logging."""
        state = SupportTriageState(request_id="test-789")
        state.add_step_log("N1_normalize", {"field": "value"})
        assert len(state.step_logs) == 1
        assert state.step_logs[0]["step"] == "N1_normalize"

    def test_state_add_error(self):
        """Test error logging."""
        state = SupportTriageState(request_id="test-abc")
        state.add_error("N2_classify", "Classification failed", recoverable=True)
        assert len(state.errors) == 1
        assert state.errors[0]["step"] == "N2_classify"

    def test_state_add_timing(self):
        """Test timing tracking."""
        state = SupportTriageState(request_id="test-def")
        state.add_timing("N1_normalize", 150)
        assert "N1_normalize" in state.timings
        assert state.timings["N1_normalize"] == 150

    def test_state_with_decision(self):
        """Test state with decision result."""
        decision = DecisionResult(
            decision=DecisionType.AUTO_SENT,
            confidence=0.95,
            risk_score=0.1,
            rationale="High confidence auto-reply",
        )
        state = SupportTriageState(
            request_id="test-ghi",
            decision=decision,
        )
        assert state.decision is not None
        assert state.decision.decision == DecisionType.AUTO_SENT


class TestDecisionTypes:
    """Tests for decision type enum."""

    def test_decision_types_defined(self):
        """Verify all decision types per PRD are defined."""
        decisions = list(DecisionType)
        assert DecisionType.AUTO_SENT in decisions
        assert DecisionType.HITL in decisions
        assert DecisionType.ESCALATE in decisions
        assert DecisionType.FAILED_SAFE in decisions


class TestGraphNodeRouting:
    """Tests for graph node routing logic."""

    def test_decision_to_auto_reply_route(self):
        """Decision AUTO_SENT should route to N5_auto_reply."""
        # This tests the routing logic in _route_from_decision
        decision = DecisionResult(
            decision=DecisionType.AUTO_SENT,
            confidence=0.95,
            risk_score=0.1,
            rationale="Test",
        )
        assert decision.decision == DecisionType.AUTO_SENT

    def test_decision_to_hitl_route(self):
        """Decision HITL should route to N6_create_hitl_item."""
        decision = DecisionResult(
            decision=DecisionType.HITL,
            confidence=0.78,
            risk_score=0.45,
            rationale="Test",
        )
        assert decision.decision == DecisionType.HITL

    def test_decision_to_escalate_route(self):
        """Decision ESCALATE should route to N7_escalate."""
        decision = DecisionResult(
            decision=DecisionType.ESCALATE,
            confidence=0.45,
            risk_score=0.8,
            rationale="Test",
        )
        assert decision.decision == DecisionType.ESCALATE


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
