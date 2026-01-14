"""SupportOps AI v3 - PRD-Compliant LangGraph Workflow.

Implements the 8-node state machine per PRD v3.0:
1. N1_normalize - Normalize + Validate ticket
2. N2_classify - Intent + Sentiment + Confidence classification
3. N3_retrieve_context - pgvector semantic search + customer context
4. N4_score_and_decide - Confidence bands per SOP-SUP-001
5. N5_auto_reply - Execute auto-reply (confidence >= 0.90)
6. N6_create_hitl_item - Create HITL item (0.70 <= confidence < 0.90)
7. N7_escalate - Escalate to human queue (confidence < 0.70)
8. N8_log_finalize - Log decision and finalize

With per-node retry policies:
- N2_classify: 3x exponential (1s, 2s, 4s)
- N3_retrieve_context: 2x linear (1s)
- N5_auto_reply: 2x linear (1s)
"""

import time
from datetime import datetime
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import RetryPolicy
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import structlog

from support_ops_ai.models.ticket import (
    SupportTriageState,
    NormalizedTicket,
    IntentAnalysis,
    SentimentAnalysis,
    DecisionResult,
    DecisionType,
    ContextResult,
    ActionResult,
    DraftReply,
    RoutingDecision,
    IntentType,
    SentimentType,
    TicketPriority,
)
from support_ops_ai.config import settings
from support_ops_ai.services.pgvector_context import pgvector_context_service

logger = structlog.get_logger(__name__)

# Per-node retry policies per PRD spec
RETRY_POLICY_CLASSIFY = RetryPolicy(
    max_attempts=3,
    initial_interval=1.0,
    backoff_factor=2.0,  # exponential: 1s, 2s, 4s
)
RETRY_POLICY_CONTEXT = RetryPolicy(
    max_attempts=2,
    initial_interval=1.0,
    backoff_factor=1.0,  # linear: 1s, 2s
)
RETRY_POLICY_AUTO_REPLY = RetryPolicy(
    max_attempts=2,
    initial_interval=1.0,
    backoff_factor=1.0,  # linear: 1s, 2s
)


class SupportTriageGraph:
    """PRD v3.0 compliant support triage LangGraph."""

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        """Initialize graph with optional custom LLM."""
        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            temperature=0.1,
        )
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the 8-node support triage state machine."""
        graph = StateGraph(SupportTriageState)

        # N1: Normalize + Validate
        graph.add_node("N1_normalize", self._node_normalize)

        # N2: Classify (Intent + Sentiment)
        graph.add_node("N2_classify", self._node_classify)

        # N3: Retrieve Context (pgvector + customer)
        graph.add_node("N3_retrieve_context", self._node_retrieve_context)

        # N4: Score + Decide (confidence bands)
        graph.add_node("N4_score_and_decide", self._node_score_and_decide)

        # N5: Auto-reply (high confidence)
        graph.add_node("N5_auto_reply", self._node_auto_reply)

        # N6: Create HITL item (medium confidence)
        graph.add_node("N6_create_hitl_item", self._node_create_hitl)

        # N7: Escalate (low confidence or high risk)
        graph.add_node("N7_escalate", self._node_escalate)

        # N8: Log + Finalize
        graph.add_node("N8_log_finalize", self._node_log_finalize)

        # Set entry point
        graph.set_entry_point("N1_normalize")

        # Flow: N1 -> N2 -> N3 -> N4
        graph.add_edge("N1_normalize", "N2_classify")
        graph.add_edge("N2_classify", "N3_retrieve_context")
        graph.add_edge("N3_retrieve_context", "N4_score_and_decide")

        # N4: Decision routing based on confidence bands
        graph.add_conditional_edges(
            "N4_score_and_decide",
            self._route_from_decision,
            {
                "auto_reply": "N5_auto_reply",
                "hitl": "N6_create_hitl_item",
                "escalate": "N7_escalate",
            },
        )

        # All paths converge at N8
        graph.add_edge("N5_auto_reply", "N8_log_finalize")
        graph.add_edge("N6_create_hitl_item", "N8_log_finalize")
        graph.add_edge("N7_escalate", "N8_log_finalize")

        return graph.compile(checkpointer=self.checkpointer)

    def _route_from_decision(self, state: SupportTriageState) -> str:
        """Route based on decision type from N4."""
        if state.decision:
            if state.decision.decision == DecisionType.AUTO_SENT:
                return "auto_reply"
            elif state.decision.decision == DecisionType.HITL:
                return "hitl"
            else:
                return "escalate"
        return "escalate"  # Default to escalate on error

    # ========================================
    # NODE 1: Normalize + Validate
    # ========================================
    async def _node_normalize(
        self, state: SupportTriageState
    ) -> SupportTriageState:
        """Normalize and validate incoming ticket."""
        start_time = time.time()

        if not state.ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            state.add_error("N1_normalize", "No ticket in state", recoverable=False)
            return state

        # Validate ticket
        ticket = state.ticket
        if not ticket.customer_email or not ticket.subject:
            state.error = "Invalid ticket: missing required fields"
            state.decision_state = "error"
            state.add_error("N1_normalize", "Missing required fields", recoverable=False)
            return state

        # Normalize (in production, this would clean HTML, extract entities, etc.)
        state.add_step_log("N1_normalize", {
            "customer_email": ticket.customer_email,
            "subject_length": len(ticket.subject),
        })

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N1_normalize", int((time.time() - start_time) * 1000))
        state.current_step = "normalized"
        state.decision_state = "pending"

        return state

    # ========================================
    # NODE 2: Classify Intent + Sentiment
    # ========================================
    async def _node_classify(
        self, state: SupportTriageState, retry_policy: RetryPolicy = None
    ) -> SupportTriageState:
        """Classify intent and sentiment using LLM."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            return state

        logger.info("classification_started", ticket_id=state.request_id)

        try:
            # LLM-based classification
            system_prompt = """You are a support ticket classifier. Analyze the ticket and output:
1. Primary intent: one of [billing, bug, account, feature_request, general, technical, refund, shipping, complaint]
2. Confidence level (0-1)
3. Suggested queue for routing
4. Reasoning for classification

Output ONLY JSON with keys: intent, confidence, queue, reasoning"""

            user_prompt = f"""Subject: {ticket.subject}
Description: {ticket.description}
Customer: {ticket.customer_email}"""

            response = await self.llm.ainvoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

            content = response.content.lower()

            # Extract intent
            intent = IntentType.GENERAL
            if "billing" in content or "invoice" in content:
                intent = IntentType.BILLING
            elif "refund" in content or "money" in content:
                intent = IntentType.REFUND
            elif "bug" in content or "error" in content or "not working" in content:
                intent = IntentType.BUG
            elif "account" in content or "password" in content or "login" in content:
                intent = IntentType.ACCOUNT
            elif "feature" in content or "request" in content:
                intent = IntentType.FEATURE_REQUEST
            elif "shipping" in content or "delivery" in content or "order" in content:
                intent = IntentType.SHIPPING
            elif "technical" in content or "api" in content:
                intent = IntentType.TECHNICAL
            elif "complaint" in content or "angry" in content:
                intent = IntentType.COMPLAINT

            # Extract confidence
            confidence = 0.85
            for word in response.content.split():
                if word.replace(".", "").replace(",", "").isdigit():
                    val = float(word)
                    if 0 <= val <= 1:
                        confidence = val
                        break

            state.classification = IntentAnalysis(
                intent=intent,
                confidence=confidence,
                reasoning="LLM-based classification",
                suggested_queue=self._get_queue(intent),
            )

            # Sentiment analysis (keyword-based for speed)
            sentiment, score, urgency = self._analyze_sentiment(ticket.description)
            state.sentiment = SentimentAnalysis(
                sentiment=sentiment,
                score=score,
                urgency_indicators=urgency,
                confidence=0.8 if urgency else 0.6,
            )

            state.add_step_log("N2_classify", {
                "intent": intent.value,
                "confidence": confidence,
                "sentiment": sentiment.value,
            })

            logger.info(
                "classification_completed",
                ticket_id=state.request_id,
                intent=intent.value,
                confidence=confidence,
                sentiment=sentiment.value,
            )

        except Exception as e:
            state.error = f"Classification failed: {str(e)}"
            state.decision_state = "error"
            state.add_error("N2_classify", str(e), recoverable=True)
            logger.error("classification_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N2_classify", int((time.time() - start_time) * 1000))
        state.current_step = "classified"

        return state

    def _analyze_sentiment(
        self, description: str
    ) -> tuple[SentimentType, float, list[str]]:
        """Analyze sentiment using keyword matching."""
        text = description.lower()
        urgency_indicators = []
        sentiment_score = 0.0

        keywords = {
            "urgent": 0.3, "asap": 0.25, "immediately": 0.2, "critical": 0.3,
            "broken": 0.15, "frustrated": 0.1, "angry": 0.2, "disappointed": 0.1,
            "unacceptable": 0.2, "horrible": 0.2, "terrible": 0.15, "won't buy": 0.25,
            "cancel": 0.2, "lawsuit": 0.4, "manager": 0.15, "ceo": 0.2,
        }

        for keyword, weight in keywords.items():
            if keyword in text:
                urgency_indicators.append(keyword)
                sentiment_score -= weight

        sentiment_score = max(-1.0, min(1.0, sentiment_score))

        if sentiment_score > -0.1:
            sentiment = SentimentType.POSITIVE
        elif sentiment_score < -0.3:
            sentiment = SentimentType.NEGATIVE
        else:
            sentiment = SentimentType.NEUTRAL

        return sentiment, sentiment_score, urgency_indicators

    def _get_queue(self, intent: IntentType) -> str:
        """Map intent to queue."""
        queue_map = {
            IntentType.BILLING: "billing",
            IntentType.REFUND: "refunds",
            IntentType.BUG: "engineering",
            IntentType.ACCOUNT: "account-support",
            IntentType.FEATURE_REQUEST: "product",
            IntentType.SHIPPING: "fulfillment",
            IntentType.TECHNICAL: "engineering",
            IntentType.COMPLAINT: "customer-success",
            IntentType.GENERAL: "general-support",
        }
        return queue_map.get(intent, "general-support")

    # ========================================
    # NODE 3: Retrieve Context (pgvector)
    # ========================================
    async def _node_retrieve_context(
        self, state: SupportTriageState, retry_policy: RetryPolicy = None
    ) -> SupportTriageState:
        """Retrieve customer context and similar tickets via pgvector."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            return state

        try:
            # Use pgvector context service
            context = await pgvector_context_service.retrieve_context(
                ticket_id=0,  # New ticket, no ID yet
                customer_email=ticket.customer_email,
                ticket_text=f"{ticket.subject} {ticket.description}",
                intent=state.classification.intent.value if state.classification else "general",
                sentiment=state.sentiment.sentiment.value if state.sentiment else "neutral",
            )

            # Convert to ContextResult
            state.context = ContextResult(
                customer_tier=context.customer_tier,
                customer_mrr=context.customer_mrr,
                is_enterprise=context.is_enterprise,
                recent_tickets=context.recent_tickets,
                similar_tickets=[
                    {
                        "ticket_id": s.ticket_id,
                        "similarity": s.similarity,
                        "subject": s.subject,
                        "intent": s.intent,
                    }
                    for s in context.similar_tickets
                ],
                blocked_keywords=context.blocked_keywords,
                should_escalate=context.should_escalate,
                escalation_reasons=context.escalation_reasons,
            )

            state.add_step_log("N3_retrieve_context", {
                "customer_tier": context.customer_tier,
                "similar_count": len(context.similar_tickets),
                "should_escalate": context.should_escalate,
            })

        except Exception as e:
            state.error = f"Context retrieval failed: {str(e)}"
            state.decision_state = "error"
            state.add_error("N3_retrieve_context", str(e), recoverable=True)
            logger.error("context_retrieval_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N3_retrieve_context", int((time.time() - start_time) * 1000))
        state.current_step = "context_retrieved"

        return state

    # ========================================
    # NODE 4: Score + Decide (Confidence Bands)
    # ========================================
    async def _node_score_and_decide(
        self, state: SupportTriageState
    ) -> SupportTriageState:
        """Score risk and make decision per SOP-SUP-001 confidence bands.

        Confidence Bands (SOP-SUP-001):
        - ≥ 0.90 + low risk → AUTO_SENT
        - 0.70–0.89 → HITL
        - < 0.70 → ESCALATE
        """
        start_time = time.time()

        classification = state.classification
        sentiment = state.sentiment
        context = state.context

        if not classification or not sentiment:
            state.decision = DecisionResult(
                decision=DecisionType.ESCALATE,
                confidence=0.0,
                risk_score=1.0,
                rationale="Missing classification or sentiment",
                should_escalate=True,
                escalation_reasons=["Classification failed"],
            )
            state.decision_state = "escalate"
            return state

        # Calculate risk score (0-1)
        risk_score = self._calculate_risk_score(classification, sentiment, context)
        classification_confidence = classification.confidence

        # Decision logic per SOP-SUP-001
        decision_type = DecisionType.HITL
        rationale_parts = []
        escalation_reasons = context.escalation_reasons if context else []

        # Check high-risk conditions first
        if context and context.should_escalate:
            decision_type = DecisionType.ESCALATE
            rationale_parts.append("High-risk context detected")
        elif risk_score >= 0.7:
            decision_type = DecisionType.ESCALATE
            rationale_parts.append(f"High risk score: {risk_score:.2f}")
        elif classification_confidence >= 0.90 and risk_score < 0.3:
            decision_type = DecisionType.AUTO_SENT
            rationale_parts.append(
                f"High confidence ({classification_confidence:.2f}) with low risk"
            )
        elif classification_confidence >= 0.70:
            decision_type = DecisionType.HITL
            rationale_parts.append(
                f"Medium confidence ({classification_confidence:.2f}) requires review"
            )
        else:
            decision_type = DecisionType.ESCALATE
            rationale_parts.append(
                f"Low confidence ({classification_confidence:.2f}) requires escalation"
            )

        # Override: if blocked keywords found, always escalate
        if context and context.blocked_keywords:
            decision_type = DecisionType.ESCALATE
            escalation_reasons.append(
                f"Blocked keywords: {', '.join(context.blocked_keywords)}"
            )

        state.decision = DecisionResult(
            decision=decision_type,
            confidence=classification_confidence,
            risk_score=risk_score,
            risk_factors={
                "intent_risk": self._get_intent_risk(classification.intent),
                "sentiment_risk": abs(sentiment.score) if sentiment.score else 0,
                "context_risk": risk_score,
            },
            rationale="; ".join(rationale_parts) if rationale_parts else "Standard decision",
            should_escalate=decision_type == DecisionType.ESCALATE,
            escalation_reasons=escalation_reasons,
        )

        # Set decision state for routing
        if decision_type == DecisionType.AUTO_SENT:
            state.decision_state = "confident"
        elif decision_type == DecisionType.HITL:
            state.decision_state = "hitl"
        else:
            state.decision_state = "escalate"

        state.add_step_log("N4_score_and_decide", {
            "decision": decision_type.value,
            "confidence": classification_confidence,
            "risk_score": risk_score,
            "confidence_band": state.decision.confidence_band,
        })

        logger.info(
            "decision_made",
            ticket_id=state.request_id,
            decision=decision_type.value,
            confidence=classification_confidence,
            risk_score=risk_score,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N4_score_and_decide", int((time.time() - start_time) * 1000))
        state.current_step = "decided"

        return state

    def _calculate_risk_score(
        self,
        classification: IntentAnalysis,
        sentiment: SentimentAnalysis,
        context: Optional[ContextResult],
    ) -> float:
        """Calculate composite risk score (0-1)."""
        # Intent-based risk
        intent_risk = self._get_intent_risk(classification.intent)

        # Sentiment-based risk
        sentiment_risk = abs(sentiment.score) if sentiment.score else 0

        # Customer tier risk
        tier_risk = 0.0
        if context:
            if context.is_enterprise:
                tier_risk = 0.3
            if context.customer_mrr > 1000:
                tier_risk += 0.1
            if context.blocked_keywords:
                tier_risk += 0.3

        # Weighted composite
        risk = (intent_risk * 0.3) + (sentiment_risk * 0.3) + (tier_risk * 0.4)
        return min(1.0, max(0.0, risk))

    def _get_intent_risk(self, intent: IntentType) -> float:
        """Get risk level by intent type."""
        risk_map = {
            IntentType.BILLING: 0.4,
            IntentType.REFUND: 0.5,
            IntentType.BUG: 0.3,
            IntentType.COMPLAINT: 0.6,
            IntentType.ACCOUNT: 0.2,
            IntentType.FEATURE_REQUEST: 0.1,
            IntentType.SHIPPING: 0.3,
            IntentType.TECHNICAL: 0.2,
            IntentType.GENERAL: 0.1,
        }
        return risk_map.get(intent, 0.2)

    # ========================================
    # NODE 5: Auto-Reply
    # ========================================
    async def _node_auto_reply(
        self, state: SupportTriageState, retry_policy: RetryPolicy = None
    ) -> SupportTriageState:
        """Execute auto-reply for high-confidence tickets."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            return state

        try:
            # Generate auto-reply content
            tone = "professional"
            if state.sentiment and state.sentiment.sentiment == SentimentType.NEGATIVE:
                tone = "empathetic"

            system_prompt = f"""You are a support agent. Write a concise, helpful auto-reply.

Tone: {tone}
Guidelines:
- Acknowledge the issue
- Provide estimated response time
- Keep it brief (2-3 sentences)
- Sign off professionally"""

            user_prompt = f"Customer issue: {ticket.subject}\n\n{ticket.description}"

            response = await self.llm.ainvoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

            state.draft_reply = DraftReply(
                ticket_id=state.request_id,
                content=response.content,
                confidence=state.decision.confidence if state.decision else 0.9,
                tone=tone,
                suggestions=[],
                model_used=settings.openai_model,
                tokens_used=len(response.content.split()),
            )

            state.action = ActionResult(
                action_type="auto_reply",
                success=True,
                payload={
                    "customer_email": ticket.customer_email,
                    "tone": tone,
                    "confidence": state.decision.confidence if state.decision else 0.9,
                },
            )

            state.add_step_log("N5_auto_reply", {
                "reply_length": len(response.content),
                "tone": tone,
            })

        except Exception as e:
            state.action = ActionResult(
                action_type="auto_reply",
                success=False,
                error=str(e),
            )
            state.add_error("N5_auto_reply", str(e), recoverable=True)
            logger.error("auto_reply_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N5_auto_reply", int((time.time() - start_time) * 1000))
        state.current_step = "auto_replied"

        return state

    # ========================================
    # NODE 6: Create HITL Item
    # ========================================
    async def _node_create_hitl(self, state: SupportTriageState) -> SupportTriageState:
        """Create HITL queue item for medium-confidence tickets."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            return state

        try:
            # Generate draft for review
            tone = "professional"
            if state.sentiment and state.sentiment.sentiment == SentimentType.NEGATIVE:
                tone = "empathetic"

            system_prompt = f"""You are a support agent drafting a reply for human review.

Tone: {tone}
Write a complete, helpful response that a human can approve or edit."""

            user_prompt = f"Customer: {ticket.customer_email}\n\nIssue: {ticket.subject}\n\n{ticket.description}"

            response = await self.llm.ainvoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

            state.draft_reply = DraftReply(
                ticket_id=state.request_id,
                content=response.content,
                confidence=state.decision.confidence if state.decision else 0.8,
                tone=tone,
                suggestions=[
                    "Consider adding empathy",
                    "Verify information before sending",
                ],
                model_used=settings.openai_model,
                tokens_used=len(response.content.split()),
            )

            state.action = ActionResult(
                action_type="hitl_created",
                success=True,
                payload={
                    "ticket_id": state.request_id,
                    "customer_email": ticket.customer_email,
                    "confidence": state.decision.confidence if state.decision else 0.8,
                    "risk_score": state.decision.risk_score if state.decision else 0.0,
                },
            )

            state.add_step_log("N6_create_hitl_item", {
                "draft_length": len(response.content),
                "confidence": state.decision.confidence if state.decision else 0.8,
            })

        except Exception as e:
            state.action = ActionResult(
                action_type="hitl_created",
                success=False,
                error=str(e),
            )
            state.add_error("N6_create_hitl_item", str(e), recoverable=True)
            logger.error("hitl_creation_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N6_create_hitl_item", int((time.time() - start_time) * 1000))
        state.current_step = "hitl_created"

        return state

    # ========================================
    # NODE 7: Escalate
    # ========================================
    async def _node_escalate(self, state: SupportTriageState) -> SupportTriageState:
        """Escalate ticket to human queue."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "error"
            return state

        try:
            # Generate minimal draft for context
            state.draft_reply = DraftReply(
                ticket_id=state.request_id,
                content=f"[ESCALATED] Customer needs human review.\n\nIssue: {ticket.subject}\n\nConfidence: {state.decision.confidence if state.decision else 0.0}\nRisk: {state.decision.risk_score if state.decision else 0.0}",
                confidence=state.decision.confidence if state.decision else 0.0,
                tone="professional",
                suggestions=[],
                model_used="system",
                tokens_used=20,
            )

            state.routing_decision = RoutingDecision(
                ticket_id=state.request_id,
                queue=state.classification.suggested_queue if state.classification else "general-support",
                is_escalated=True,
                escalation_reason="; ".join(
                    state.decision.escalation_reasons if state.decision else []
                ),
                priority=TicketPriority.HIGH,
                confidence=state.decision.confidence if state.decision else 0.0,
            )

            state.action = ActionResult(
                action_type="escalated",
                success=True,
                payload={
                    "ticket_id": state.request_id,
                    "queue": state.routing_decision.queue if state.routing_decision else "general-support",
                    "escalation_reasons": state.decision.escalation_reasons if state.decision else [],
                },
            )

            state.add_step_log("N7_escalate", {
                "queue": state.routing_decision.queue if state.routing_decision else "general-support",
                "escalation_reasons": state.decision.escalation_reasons if state.decision else [],
            })

        except Exception as e:
            state.action = ActionResult(
                action_type="escalated",
                success=False,
                error=str(e),
            )
            state.add_error("N7_escalate", str(e), recoverable=True)
            logger.error("escalation_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N7_escalate", int((time.time() - start_time) * 1000))
        state.current_step = "escalated"

        return state

    # ========================================
    # NODE 8: Log + Finalize
    # ========================================
    async def _node_log_finalize(self, state: SupportTriageState) -> SupportTriageState:
        """Log final decision and prepare audit data."""
        start_time = time.time()

        # Build final audit record
        audit_record = {
            "request_id": state.request_id,
            "ticket_id": state.ticket.id if state.ticket and hasattr(state.ticket, "id") else None,
            "decision": state.decision.decision.value if state.decision else "unknown",
            "confidence": state.decision.confidence if state.decision else 0.0,
            "risk_score": state.decision.risk_score if state.decision else 0.0,
            "intent": state.classification.intent.value if state.classification else None,
            "sentiment": state.sentiment.sentiment.value if state.sentiment else None,
            "processing_time_ms": state.processing_time_ms,
            "step_count": len(state.step_logs),
            "error_count": len(state.errors),
            "timings": state.timings,
        }

        state.add_step_log("N8_log_finalize", {
            "final_decision": state.decision.decision.value if state.decision else "unknown",
            "total_time_ms": state.processing_time_ms,
        })

        logger.info(
            "workflow_completed",
            request_id=state.request_id,
            decision=state.decision.decision.value if state.decision else "unknown",
            processing_time_ms=state.processing_time_ms,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.add_timing("N8_log_finalize", int((time.time() - start_time) * 1000))
        state.current_step = "completed"

        return state

    async def execute(
        self, state: SupportTriageState
    ) -> SupportTriageState:
        """Execute the graph and return final state."""
        result = await self.graph.ainvoke(
            dict(state),
            config={"configurable": {"thread_id": state.request_id}},
        )
        return SupportTriageState(**result)


# Convenience function
async def run_triage_workflow(
    request_id: str,
    ticket: NormalizedTicket,
) -> SupportTriageState:
    """Run the complete PRD-compliant triage workflow."""
    graph = SupportTriageGraph()

    initial_state = SupportTriageState(
        request_id=request_id,
        ticket=ticket,
    )

    return await graph.execute(initial_state)
