"""LangGraph SOPs for Support Triage AI Agent.

This module implements the agentic workflow for ticket triage:
1. Intent Classification
2. Sentiment Analysis
3. Priority Computation
4. Escalation Gate
5. Routing Decision
6. Draft Reply Generation
"""

import time
from datetime import datetime
from typing import Optional
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.output_parsers import PydanticOutputParser
import structlog

from models.ticket import (
    SupportTriageState,
    IntentAnalysis,
    SentimentAnalysis,
    PriorityScore,
    RoutingDecision,
    DraftReply,
    IntentType,
    SentimentType,
    TicketPriority,
)
from config import settings

logger = structlog.get_logger(__name__)


class SupportTriageGraph:
    """LangGraph-based support triage workflow executor."""

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        """Initialize the graph with optional custom LLM."""
        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            temperature=0.1,
        )
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the support triage state machine."""
        graph = StateGraph(SupportTriageState)

        # Add nodes
        graph.add_node("classify_intent", self._classify_intent)
        graph.add_node("analyze_sentiment", self._analyze_sentiment)
        graph.add_node("compute_priority", self._compute_priority)
        graph.add_node("escalation_gate", self._escalation_gate)
        graph.add_node("route_ticket", self._route_ticket)
        graph.add_node("generate_draft_reply", self._generate_draft_reply)
        graph.add_node("handle_error", self._handle_error)

        # Define edges
        graph.set_entry_point("classify_intent")
        graph.add_edge("classify_intent", "analyze_sentiment")
        graph.add_edge("analyze_sentiment", "compute_priority")
        graph.add_edge("compute_priority", "escalation_gate")

        # Conditional routing from escalation gate
        graph.add_conditional_edges(
            "escalation_gate",
            self._should_escalate,
            {
                "escalate": "route_ticket",  # Route to specialized queue
                "confident": "route_ticket",  # Auto-route
            },
        )

        graph.add_edge("route_ticket", "generate_draft_reply")
        graph.add_edge("generate_draft_reply", END)

        # Error handling edge
        graph.add_edge("handle_error", END)

        return graph.compile()

    def _should_escalate(self, state: SupportTriageState) -> str:
        """Determine if ticket should be escalated."""
        if state.decision_state == "ESCALATE":
            return "escalate"
        return "confident"

    def _classify_intent(self, state: SupportTriageState) -> SupportTriageState:
        """Classify the ticket intent using LLM."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "ERROR"
            logger.error("intent_classification_failed", error="No ticket in state")
            return state

        logger.info(
            "intent_classification_started",
            ticket_id=state.request_id,
            subject=ticket.subject[:100],
        )

        # Build prompt for intent classification
        system_prompt = """You are a support ticket classifier. Analyze the ticket and determine:
1. The primary intent/category (billing, bug, account, feature_request, general, technical, refund, shipping)
2. Your confidence level (0-1)
3. A brief reasoning for your decision
4. Which queue this should route to

Respond in JSON format matching this schema:
{"intent": "billing", "confidence": 0.95, "reasoning": "...", "suggested_queue": "billing"}"""

        user_prompt = f"""Ticket Subject: {ticket.subject}
Ticket Description: {ticket.description}
Customer Email: {ticket.customer_email}"""

        try:
            response = self.llm.invoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

            # Parse response (simple parsing for now, can use PydanticOutputParser)
            content = response.content

            # Extract intent
            intent_lower = content.lower()
            if "billing" in intent_lower or "invoice" in intent_lower:
                intent = IntentType.BILLING
                suggested_queue = "billing"
            elif "refund" in intent_lower or "money" in intent_lower:
                intent = IntentType.REFUND
                suggested_queue = "refunds"
            elif "bug" in intent_lower or "error" in intent_lower or "not working" in intent_lower:
                intent = IntentType.BUG
                suggested_queue = "engineering"
            elif "account" in intent_lower or "password" in intent_lower or "login" in intent_lower:
                intent = IntentType.ACCOUNT
                suggested_queue = "account-support"
            elif "feature" in intent_lower or "request" in intent_lower or "would be nice" in intent_lower:
                intent = IntentType.FEATURE_REQUEST
                suggested_queue = "product"
            elif "shipping" in intent_lower or "delivery" in intent_lower or "order" in intent_lower:
                intent = IntentType.SHIPPING
                suggested_queue = "fulfillment"
            elif "technical" in intent_lower or "api" in intent_lower or "integration" in intent_lower:
                intent = IntentType.TECHNICAL
                suggested_queue = "engineering"
            else:
                intent = IntentType.GENERAL
                suggested_queue = "general-support"

            # Extract confidence
            confidence = 0.85  # Default
            if "confidence" in content.lower():
                for word in content.split():
                    if word.replace(".", "").replace(",", "").isdigit():
                        val = float(word)
                        if 0 <= val <= 1:
                            confidence = val
                            break

            state.intent = IntentAnalysis(
                intent=intent,
                confidence=confidence,
                reasoning=f"Classified based on keywords and content analysis",
                suggested_queue=suggested_queue,
            )
            state.current_step = "intent_classified"
            logger.info(
                "intent_classification_completed",
                ticket_id=state.request_id,
                intent=intent.value,
                confidence=confidence,
                suggested_queue=suggested_queue,
            )

        except Exception as e:
            state.error = f"Intent classification failed: {str(e)}"
            state.decision_state = "ERROR"
            logger.error(
                "intent_classification_error",
                ticket_id=state.request_id,
                error=str(e),
            )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        return state

    def _analyze_sentiment(self, state: SupportTriageState) -> SupportTriageState:
        """Analyze ticket sentiment and urgency indicators."""
        start_time = time.time()

        ticket = state.ticket
        if not state.intent or not ticket:
            state.error = "Missing intent or ticket"
            state.decision_state = "ERROR"
            return state

        description = ticket.description.lower()
        urgency_indicators = []
        sentiment_score = 0.0

        # Check for urgency indicators
        urgency_keywords = {
            "urgent": 0.3,
            "asap": 0.25,
            "immediately": 0.2,
            "critical": 0.3,
            "broken": 0.15,
            "frustrated": 0.1,
            "angry": 0.2,
            "disappointed": 0.1,
            "unacceptable": 0.2,
            "horrible": 0.2,
            "terrible": 0.15,
            "won't buy": 0.25,
            "cancel": 0.2,
            "lawsuit": 0.4,
            "manager": 0.15,
            "ceo": 0.2,
        }

        for keyword, weight in urgency_keywords.items():
            if keyword in description:
                urgency_indicators.append(keyword)
                sentiment_score -= weight

        # Clamp sentiment score
        sentiment_score = max(-1.0, min(1.0, sentiment_score))

        # Determine sentiment type
        if sentiment_score > -0.1:
            sentiment = SentimentType.POSITIVE
        elif sentiment_score < -0.3:
            sentiment = SentimentType.NEGATIVE
        else:
            sentiment = SentimentType.NEUTRAL

        state.sentiment = SentimentAnalysis(
            sentiment=sentiment,
            score=sentiment_score,
            urgency_indicators=urgency_indicators,
            confidence=0.8 if len(urgency_indicators) > 0 else 0.6,
        )
        state.current_step = "sentiment_analyzed"

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        return state

    def _compute_priority(self, state: SupportTriageState) -> SupportTriageState:
        """Compute overall priority score based on analysis."""
        start_time = time.time()

        if not state.intent or not state.sentiment:
            state.error = "Missing intent or sentiment analysis"
            state.decision_state = "ERROR"
            return state

        factors = {}
        priority_score = 0

        # Base priority by intent
        intent_priority_map = {
            IntentType.BUG: 70,
            IntentType.COMPLAINT: 65,
            IntentType.BILLING: 55,
            IntentType.REFUND: 60,
            IntentType.SHIPPING: 50,
            IntentType.ACCOUNT: 45,
            IntentType.TECHNICAL: 40,
            IntentType.FEATURE_REQUEST: 20,
            IntentType.GENERAL: 30,
        }
        intent_base = intent_priority_map.get(state.intent.intent, 30)
        factors["intent_base"] = intent_base
        priority_score += intent_base

        # Sentiment modifier
        sentiment_modifier = {
            SentimentType.NEGATIVE: 20,
            SentimentType.NEUTRAL: 10,
            SentimentType.POSITIVE: 0,
        }
        sentiment_add = sentiment_modifier.get(state.sentiment.sentiment, 0)
        factors["sentiment_modifier"] = sentiment_add
        priority_score += sentiment_add

        # Urgency indicator bonus
        urgency_bonus = len(state.sentiment.urgency_indicators) * 5
        factors["urgency_indicators"] = urgency_bonus
        priority_score += urgency_bonus

        # Confidence penalty (lower confidence = potentially higher priority for review)
        if state.intent.confidence < 0.7:
            factors["low_confidence_penalty"] = 10
            priority_score += 10

        # Clamp to 0-100
        priority_score = max(0, min(100, priority_score))

        # Determine escalation
        escalation_required = (
            priority_score >= 80
            or (state.sentiment.sentiment == SentimentType.NEGATIVE and priority_score >= 60)
            or len(state.sentiment.urgency_indicators) >= 3
        )

        escalation_reason = None
        if priority_score >= 80:
            escalation_reason = "High priority score"
        elif state.sentiment.sentiment == SentimentType.NEGATIVE and priority_score >= 60:
            escalation_reason = "Negative sentiment with elevated priority"
        elif len(state.sentiment.urgency_indicators) >= 3:
            escalation_reason = "Multiple urgency indicators detected"

        state.priority = PriorityScore(
            score=priority_score,
            factors=factors,
            escalation_required=escalation_required,
            escalation_reason=escalation_reason,
        )

        # Set priority level
        if priority_score >= 80:
            state.decision_state = "ESCALATE"
        elif priority_score >= 60:
            state.decision_state = "ROUTE_HIGH"
        else:
            state.decision_state = "CONFIDENT"

        state.current_step = "priority_computed"

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        return state

    def _escalation_gate(self, state: SupportTriageState) -> SupportTriageState:
        """Gate that determines escalation path."""
        if state.decision_state == "ESCALATE":
            state.decision_state = "ESCALATE"
        elif state.decision_state == "ROUTE_HIGH":
            state.decision_state = "HIGH_PRIORITY"
        else:
            state.decision_state = "CONFIDENT"

        state.current_step = "escalation_gate_passed"
        return state

    def _route_ticket(self, state: SupportTriageState) -> SupportTriageState:
        """Determine routing for the ticket."""
        if not state.intent or not state.priority:
            state.error = "Missing analysis for routing"
            state.decision_state = "ERROR"
            return state

        # Determine priority level
        if state.priority.score >= 80:
            priority = TicketPriority.URGENT
        elif state.priority.score >= 60:
            priority = TicketPriority.HIGH
        elif state.priority.score >= 40:
            priority = TicketPriority.MEDIUM
        else:
            priority = TicketPriority.LOW

        state.routing_decision = RoutingDecision(
            ticket_id=state.request_id,
            queue=state.intent.suggested_queue,
            is_escalated=state.priority.escalation_required,
            escalation_reason=state.priority.escalation_reason,
            priority=priority,
            confidence=state.intent.confidence,
        )

        state.current_step = "routing_complete"
        return state

    def _generate_draft_reply(self, state: SupportTriageState) -> SupportTriageState:
        """Generate a draft reply for the ticket."""
        start_time = time.time()

        if not state.ticket or not state.routing_decision:
            state.error = "Missing ticket or routing decision"
            state.decision_state = "ERROR"
            return state

        ticket = state.ticket

        # Determine tone based on sentiment
        tone = "professional"
        if state.sentiment and state.sentiment.sentiment == SentimentType.NEGATIVE:
            tone = "empathetic"

        # Build prompt for reply generation
        system_prompt = f"""You are a support agent drafting a reply to a customer. Write a helpful,
professional response that addresses their issue. Keep it concise but complete.

Tone: {tone}
Queue: {state.routing_decision.queue}

Guidelines:
- Acknowledge the customer's issue
- Provide a clear next step or solution
- If you need more info, ask specific questions
- Sign off professionally"""

        user_prompt = f"""Customer wrote:
Subject: {ticket.subject}
{ticket.description}

Please draft a reply."""

        try:
            response = self.llm.invoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

            # Estimate tokens (rough approximation)
            tokens_used = len(response.content.split()) * 1.3

            state.draft_reply = DraftReply(
                ticket_id=state.request_id,
                content=response.content,
                confidence=state.intent.confidence if state.intent else 0.7,
                tone=tone,
                suggestions=[],
                model_used=settings.openai_model,
                tokens_used=int(tokens_used),
            )

        except Exception as e:
            state.error = f"Reply generation failed: {str(e)}"
            state.decision_state = "ERROR"

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "draft_reply_generated"
        return state

    def _handle_error(self, state: SupportTriageState) -> SupportTriageState:
        """Handle errors in the workflow."""
        state.decision_state = "ERROR"
        state.current_step = "error_handled"
        return state

    async def execute(self, state: SupportTriageState) -> SupportTriageState:
        """Execute the graph and return final state."""
        result = await self.graph.ainvoke(dict(state))
        return SupportTriageState(**result)


# Convenience function to create and run the graph
async def run_triage_workflow(
    request_id: str,
    ticket: "NormalizedTicket",
    context: dict = None,
) -> SupportTriageState:
    """Run the complete triage workflow on a ticket."""
    graph = SupportTriageGraph()

    initial_state = SupportTriageState(
        request_id=request_id,
        ticket=ticket,
        context=context or {},
    )

    return await graph.execute(initial_state)
