"""SupportOps AI v2 - LangGraph Workflow with SOPs.

Implements the complete agentic workflow:
1. Fetch customer data (HubSpot)
2. Classify intent + Sentiment
3. Calculate risk scores (SOP-SUP-001)
4. Escalation gate
5. Auto-reply check OR HITL routing
6. Bug creation check (SOP-SUP-003)
7. CRM update (SOP-SUP-002)
8. Draft reply generation
"""

import time
from datetime import datetime
from typing import Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoints.memory import MemorySaver
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import structlog

from support_ops_ai.models.ticket import (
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
from support_ops_ai.config import settings
from support_ops_ai.services.hubspot import get_customer_by_email
from support_ops_ai.services.customer_risk import (
    customer_risk_service,
    BusinessRiskFactors,
    SentimentRiskFactors,
    OperationalRiskFactors,
)
from support_ops_ai.services.knowledge_graph import knowledge_graph_service
from support_ops_ai.sops.auto_reply import auto_reply_checker, AutoReplyContext
from support_ops_ai.sops.crm_update import crm_update_executor, CrmAction
from support_ops_ai.sops.bug_creation import bug_creation_executor, BugCreationCriteria


logger = structlog.get_logger(__name__)


class SupportTriageGraphV2:
    """SupportOps AI v2 - LangGraph-based support triage workflow with SOPs."""

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        """Initialize the graph with optional custom LLM."""
        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            temperature=0.1,
        )
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the support triage state machine."""
        graph = StateGraph(SupportTriageState)

        # Core analysis nodes
        graph.add_node("fetch_customer_data", self._fetch_customer_data)
        graph.add_node("classify_intent", self._classify_intent)
        graph.add_node("analyze_sentiment", self._analyze_sentiment)

        # Risk & SOP nodes
        graph.add_node("calculate_risk", self._calculate_risk)
        graph.add_node("check_auto_reply", self._check_auto_reply_eligibility)
        graph.add_node("check_bug_creation", self._check_bug_creation)

        # Decision nodes
        graph.add_node("escalation_gate", self._escalation_gate)
        graph.add_node("route_ticket", self._route_ticket)

        # Execution nodes
        graph.add_node("update_crm", self._execute_crm_update)
        graph.add_node("create_bug_ticket", self._execute_bug_creation)
        graph.add_node("generate_draft_reply", self._generate_draft_reply)
        graph.add_node("auto_reply", self._auto_reply)
        graph.add_node("handle_error", self._handle_error)

        # Entry point
        graph.set_entry_point("fetch_customer_data")

        # Flow: Customer data -> Intent -> Sentiment -> Risk
        graph.add_edge("fetch_customer_data", "classify_intent")
        graph.add_edge("classify_intent", "analyze_sentiment")
        graph.add_edge("analyze_sentiment", "calculate_risk")

        # After risk: check auto-reply eligibility
        graph.add_edge("calculate_risk", "check_auto_reply")

        # Auto-reply decision
        graph.add_conditional_edges(
            "check_auto_reply",
            self._route_from_auto_reply_check,
            {
                "auto_reply": "auto_reply",
                "hitl": "check_bug_creation",
            },
        )

        # Bug creation check (for HITL tickets)
        graph.add_edge("check_bug_creation", "escalation_gate")

        # Escalation gate -> route or escalate
        graph.add_conditional_edges(
            "escalation_gate",
            self._route_from_escalation,
            {
                "escalate": "route_ticket",
                "route": "route_ticket",
            },
        )

        # After routing: CRM update -> Draft reply
        graph.add_edge("route_ticket", "update_crm")
        graph.add_edge("update_crm", "generate_draft_reply")
        graph.add_edge("generate_draft_reply", END)

        # Auto-reply also updates CRM and ends
        graph.add_edge("auto_reply", "update_crm")

        # Bug creation after routing (parallel)
        graph.add_edge("route_ticket", "create_bug_ticket")

        # Error handling
        graph.add_edge("handle_error", END)

        return graph.compile(checkpointer=self.checkpointer)

    def _route_from_auto_reply_check(self, state: SupportTriageState) -> str:
        """Route based on auto-reply eligibility."""
        if state.metadata.get("auto_reply_eligible"):
            return "auto_reply"
        return "hitl"

    def _route_from_escalation(self, state: SupportTriageState) -> str:
        """Route based on escalation decision."""
        if state.decision_state == "ESCALATE":
            return "escalate"
        return "route"

    async def _fetch_customer_data(self, state: SupportTriageState) -> SupportTriageState:
        """Fetch customer data from HubSpot."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "ERROR"
            return state

        try:
            customer = await get_customer_by_email(ticket.customer_email)

            if customer:
                state.metadata = state.metadata or {}
                state.metadata["customer_tier"] = customer.tier.value
                state.metadata["customer_mrr"] = customer.mrr
                state.metadata["is_enterprise"] = customer.is_enterprise
                state.metadata["is_contract"] = customer.is_contract
                state.metadata["is_at_risk"] = customer.is_at_risk
                state.metadata["escalation_count_30d"] = customer.escalation_count_30d

                logger.info(
                    "customer_data_fetched",
                    email=ticket.customer_email,
                    tier=customer.tier.value,
                    mrr=customer.mrr,
                )
            else:
                # Default for unknown customers
                state.metadata = state.metadata or {}
                state.metadata["customer_tier"] = "free"
                state.metadata["customer_mrr"] = 0.0
                state.metadata["is_enterprise"] = False
                state.metadata["is_contract"] = False
                state.metadata["is_at_risk"] = False
                state.metadata["escalation_count_30d"] = 0

                logger.info(
                    "customer_not_found",
                    email=ticket.customer_email,
                    using_defaults=True,
                )

        except Exception as e:
            logger.warning("customer_fetch_failed", error=str(e), email=ticket.customer_email)
            # Use defaults
            state.metadata = state.metadata or {}
            state.metadata["customer_tier"] = "free"
            state.metadata["customer_mrr"] = 0.0

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "customer_data_fetched"
        return state

    async def _classify_intent(self, state: SupportTriageState) -> SupportTriageState:
        """Classify the ticket intent using LLM."""
        start_time = time.time()

        ticket = state.ticket
        if not ticket:
            state.error = "No ticket in state"
            state.decision_state = "ERROR"
            return state

        logger.info("intent_classification_started", ticket_id=state.request_id)

        system_prompt = """You are a support ticket classifier. Analyze the ticket and determine:
1. The primary intent/category (billing, bug, account, feature_request, general, technical, refund, shipping)
2. Your confidence level (0-1)
3. A brief reasoning for your decision
4. Which queue this should route to

Respond in JSON format with keys: intent, confidence, reasoning, suggested_queue"""

        user_prompt = f"""Ticket Subject: {ticket.subject}
Ticket Description: {ticket.description}
Customer Email: {ticket.customer_email}"""

        try:
            response = self.llm.invoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )
            content = response.content.lower()

            # Extract intent
            intent_map = {
                "billing": IntentType.BILLING,
                "refund": IntentType.REFUND,
                "bug": IntentType.BUG,
                "account": IntentType.ACCOUNT,
                "password": IntentType.ACCOUNT,
                "login": IntentType.ACCOUNT,
                "feature_request": IntentType.FEATURE_REQUEST,
                "feature": IntentType.FEATURE_REQUEST,
                "shipping": IntentType.SHIPPING,
                "delivery": IntentType.SHIPPING,
                "technical": IntentType.TECHNICAL,
                "api": IntentType.TECHNICAL,
            }

            intent = IntentType.GENERAL
            suggested_queue = "general-support"
            for key, value in intent_map.items():
                if key in content:
                    intent = value
                    break

            # Queue mapping
            queue_map = {
                IntentType.BILLING: "billing",
                IntentType.REFUND: "refunds",
                IntentType.BUG: "engineering",
                IntentType.ACCOUNT: "account-support",
                IntentType.FEATURE_REQUEST: "product",
                IntentType.SHIPPING: "fulfillment",
                IntentType.TECHNICAL: "engineering",
                IntentType.GENERAL: "general-support",
            }
            suggested_queue = queue_map.get(intent, "general-support")

            # Extract confidence
            confidence = 0.85
            for word in response.content.split():
                if word.replace(".", "").replace(",", "").isdigit():
                    val = float(word)
                    if 0 <= val <= 1:
                        confidence = val
                        break

            state.intent = IntentAnalysis(
                intent=intent,
                confidence=confidence,
                reasoning="Classified via LLM analysis",
                suggested_queue=suggested_queue,
            )

            logger.info(
                "intent_classification_completed",
                ticket_id=state.request_id,
                intent=intent.value,
                confidence=confidence,
            )

        except Exception as e:
            state.error = f"Intent classification failed: {str(e)}"
            state.decision_state = "ERROR"
            logger.error("intent_classification_error", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "intent_classified"
        return state

    async def _analyze_sentiment(self, state: SupportTriageState) -> SupportTriageState:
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

        urgency_keywords = {
            "urgent": 0.3, "asap": 0.25, "immediately": 0.2, "critical": 0.3,
            "broken": 0.15, "frustrated": 0.1, "angry": 0.2, "disappointed": 0.1,
            "unacceptable": 0.2, "horrible": 0.2, "terrible": 0.15, "won't buy": 0.25,
            "cancel": 0.2, "lawsuit": 0.4, "manager": 0.15, "ceo": 0.2,
        }

        for keyword, weight in urgency_keywords.items():
            if keyword in description:
                urgency_indicators.append(keyword)
                sentiment_score -= weight

        sentiment_score = max(-1.0, min(1.0, sentiment_score))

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
            confidence=0.8 if urgency_indicators else 0.6,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "sentiment_analyzed"
        return state

    async def _calculate_risk(self, state: SupportTriageState) -> SupportTriageState:
        """Calculate complete risk assessment per SOP-SUP-001."""
        start_time = time.time()

        if not state.intent or not state.sentiment:
            state.error = "Missing intent or sentiment analysis"
            state.decision_state = "ERROR"
            return state

        metadata = state.metadata or {}

        # Business risk factors
        business_factors = BusinessRiskFactors(
            tier=metadata.get("customer_tier", "free"),
            mrr_contribution_pct=metadata.get("customer_mrr", 0.0),
            is_enterprise=metadata.get("is_enterprise", False),
            is_contract=metadata.get("is_contract", False),
            is_at_risk=metadata.get("is_at_risk", False),
            is_churn_watch=metadata.get("is_churn_watch", False),
        )

        # Sentiment risk factors
        sentiment_factors = SentimentRiskFactors(
            sentiment_score=state.sentiment.score,
            has_blocked_keywords=False,  # Will be checked in auto_reply
            is_escalated=state.decision_state == "ESCALATE",
            urgency_indicators=state.sentiment.urgency_indicators,
        )

        # Operational risk factors
        operational_factors = OperationalRiskFactors(
            intent_category=state.intent.intent.value,
            confidence_score=state.intent.confidence,
            no_known_resolution=False,  # Would check knowledge graph
            similar_issue_failure_rate=0.1,
            repeat_count=1,
            escalation_count_30d=metadata.get("escalation_count_30d", 0),
        )

        # Calculate risk
        risk_assessment = customer_risk_service.calculate_full_assessment(
            business_factors=business_factors,
            sentiment_factors=sentiment_factors,
            operational_factors=operational_factors,
        )

        # Store in state
        state.metadata = state.metadata or {}
        state.metadata["risk_assessment"] = risk_assessment.to_dict()
        state.metadata["business_risk"] = risk_assessment.business_risk_score
        state.metadata["sentiment_risk"] = risk_assessment.sentiment_risk_score
        state.metadata["composite_risk"] = risk_assessment.composite_score
        state.metadata["is_low_risk"] = risk_assessment.is_low_risk
        state.metadata["escalation_required"] = risk_assessment.escalation_required

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "risk_calculated"
        return state

    async def _check_auto_reply_eligibility(self, state: SupportTriageState) -> SupportTriageState:
        """Check auto-reply eligibility per SOP-SUP-001."""
        start_time = time.time()

        metadata = state.metadata or {}
        ticket = state.ticket

        # Check for blocked keywords
        has_blocked, found_keywords = customer_risk_service.has_blocked_keywords(
            ticket.description if ticket else ""
        )

        context = AutoReplyContext(
            customer_tier=metadata.get("customer_tier", "free"),
            customer_mrr=metadata.get("customer_mrr", 0.0),
            is_enterprise=metadata.get("is_enterprise", False),
            is_contract=metadata.get("is_contract", False),
            is_at_risk=metadata.get("is_at_risk", False),
            is_churn_watch=metadata.get("is_churn_watch", False),
            escalation_count_30d=metadata.get("escalation_count_30d", 0),
            sentiment_score=state.sentiment.score if state.sentiment else 0.0,
            intent_category=state.intent.intent.value if state.intent else "general",
            confidence_score=state.intent.confidence if state.intent else 0.5,
            ticket_text=ticket.description if ticket else "",
            is_escalated=metadata.get("escalation_required", False),
            urgency_indicators=state.sentiment.urgency_indicators if state.sentiment else [],
        )

        result = auto_reply_checker.check(context)

        state.metadata = state.metadata or {}
        state.metadata["auto_reply_eligible"] = result.eligible
        state.metadata["auto_reply_reason"] = result.reason
        state.metadata["auto_reply_confidence"] = result.confidence_level

        if result.eligible:
            # Generate reply template
            reply = auto_reply_checker.generate_reply_template(context)
            state.metadata["auto_reply_content"] = reply

        logger.info(
            "auto_reply_check_completed",
            eligible=result.eligible,
            reason=result.reason,
            confidence=result.confidence_level,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "auto_reply_checked"
        return state

    async def _check_bug_creation(self, state: SupportTriageState) -> SupportTriageState:
        """Check bug ticket creation criteria per SOP-SUP-003."""
        start_time = time.time()

        metadata = state.metadata or {}

        # Only create bug if intent is BUG
        is_bug = state.intent.intent == IntentType.BUG if state.intent else False

        criteria = BugCreationCriteria(
            issue_type_is_bug=is_bug,
            reproduction_confidence=state.intent.confidence if state.intent else 0.5,
            repeat_count=1,  # Would get from database
            severity=self._score_to_severity(metadata.get("composite_risk", 0.5)),
            intent_category=state.intent.intent.value if state.intent else "general",
        )

        should_create, reason = criteria.should_create()

        state.metadata = state.metadata or {}
        state.metadata["bug_eligible"] = should_create
        state.metadata["bug_reason"] = reason

        logger.info(
            "bug_creation_check",
            eligible=should_create,
            reason=reason,
            intent=state.intent.intent.value if state.intent else None,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "bug_checked"
        return state

    def _score_to_severity(self, score: float) -> str:
        """Convert risk score to severity."""
        if score >= 0.7:
            return "critical"
        elif score >= 0.5:
            return "high"
        elif score >= 0.3:
            return "medium"
        return "low"

    async def _escalation_gate(self, state: SupportTriageState) -> SupportTriageState:
        """Gate that determines escalation path."""
        metadata = state.metadata or {}

        if metadata.get("escalation_required"):
            state.decision_state = "ESCALATE"
        elif metadata.get("composite_risk", 0) >= 0.5:
            state.decision_state = "ROUTE_HIGH"
        else:
            state.decision_state = "CONFIDENT"

        state.current_step = "escalation_gate_passed"
        return state

    async def _route_ticket(self, state: SupportTriageState) -> SupportTriageState:
        """Determine routing for the ticket."""
        if not state.intent or not state.metadata:
            state.error = "Missing analysis for routing"
            state.decision_state = "ERROR"
            return state

        metadata = state.metadata
        risk_score = metadata.get("composite_risk", 0.5)

        if risk_score >= 0.7:
            priority = TicketPriority.URGENT
        elif risk_score >= 0.5:
            priority = TicketPriority.HIGH
        elif risk_score >= 0.3:
            priority = TicketPriority.MEDIUM
        else:
            priority = TicketPriority.LOW

        state.routing_decision = RoutingDecision(
            ticket_id=state.request_id,
            queue=state.intent.suggested_queue,
            is_escalated=state.decision_state == "ESCALATE",
            escalation_reason=metadata.get("escalation_reason"),
            priority=priority,
            confidence=state.intent.confidence,
        )

        state.current_step = "routing_complete"
        return state

    async def _execute_crm_update(self, state: SupportTriageState) -> SupportTriageState:
        """Execute CRM update per SOP-SUP-002."""
        start_time = time.time()

        ticket = state.ticket
        routing = state.routing_decision

        if not ticket or not routing:
            state.current_step = "crm_update_skipped"
            return state

        try:
            await crm_update_executor.execute(
                action=CrmAction.ADD_INTERNAL_NOTE,
                contact_email=ticket.customer_email,
                ticket_id=state.request_id,
                ticket_summary=ticket.subject,
                ticket_status=routing.priority.value,
                additional_data={
                    "intent": state.intent.intent.value if state.intent else None,
                    "ai_confidence": state.intent.confidence if state.intent else None,
                    "escalation": routing.is_escalated,
                },
            )
            logger.info("crm_update_completed", ticket_id=state.request_id)
        except Exception as e:
            logger.warning("crm_update_failed", error=str(e))

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "crm_updated"
        return state

    async def _execute_bug_creation(self, state: SupportTriageState) -> SupportTriageState:
        """Execute bug ticket creation per SOP-SUP-003."""
        start_time = time.time()

        metadata = state.metadata or {}

        if not metadata.get("bug_eligible"):
            state.current_step = "bug_creation_skipped"
            return state

        ticket = state.ticket

        criteria = BugCreationCriteria(
            issue_type_is_bug=state.intent.intent == IntentType.BUG if state.intent else False,
            reproduction_confidence=state.intent.confidence if state.intent else 0.5,
            repeat_count=1,
            severity=self._score_to_severity(metadata.get("composite_risk", 0.5)),
            intent_category=state.intent.intent.value if state.intent else "general",
            issue_title=ticket.subject if ticket else "",
            issue_description=ticket.description if ticket else "",
            linked_ticket_ids=[state.request_id],
        )

        result = await bug_creation_executor.execute(criteria)

        state.metadata = state.metadata or {}
        state.metadata["bug_created"] = result.created
        state.metadata["bug_ticket_url"] = result.ticket_url
        state.metadata["bug_ticket_id"] = result.ticket_id

        logger.info(
            "bug_creation_completed",
            created=result.created,
            ticket_id=result.ticket_id,
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "bug_created"
        return state

    async def _generate_draft_reply(self, state: SupportTriageState) -> SupportTriageState:
        """Generate a draft reply for HITL review."""
        start_time = time.time()

        ticket = state.ticket
        routing = state.routing_decision

        if not ticket or not routing:
            state.error = "Missing ticket or routing decision"
            state.decision_state = "ERROR"
            return state

        tone = "professional"
        if state.sentiment and state.sentiment.sentiment == SentimentType.NEGATIVE:
            tone = "empathetic"

        system_prompt = f"""You are a support agent drafting a reply to a customer.

Tone: {tone}
Queue: {routing.queue}

Write a helpful, professional response. Keep it concise but complete.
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

    async def _auto_reply(self, state: SupportTriageState) -> SupportTriageState:
        """Generate auto-reply for eligible tickets."""
        start_time = time.time()

        ticket = state.ticket
        metadata = state.metadata or {}

        if not ticket:
            state.error = "Missing ticket"
            state.decision_state = "ERROR"
            return state

        reply_content = metadata.get("auto_reply_content", "")

        if not reply_content:
            # Fallback to default
            reply_content = (
                f"Hi,\n\n"
                f"Thanks for reaching out! I've received your message about: {ticket.subject}\n\n"
                f"We'll get back to you within 24 hours.\n\n"
                f"Best regards,\nThe Support Team"
            )

        state.draft_reply = DraftReply(
            ticket_id=state.request_id,
            content=reply_content,
            confidence=0.9,  # High confidence for auto-reply eligible
            tone="professional",
            suggestions=[],
            model_used="auto_reply",
            tokens_used=len(reply_content.split()),
        )

        state.processing_time_ms += int((time.time() - start_time) * 1000)
        state.current_step = "auto_reply_generated"
        return state

    def _handle_error(self, state: SupportTriageState) -> SupportTriageState:
        """Handle errors in the workflow."""
        state.decision_state = "ERROR"
        state.current_step = "error_handled"
        logger.error("workflow_error", error=state.error)
        return state

    async def execute(self, state: SupportTriageState) -> SupportTriageState:
        """Execute the graph and return final state."""
        result = await self.graph.ainvoke(
            dict(state),
            config={"configurable": {"thread_id": state.request_id}},
        )
        return SupportTriageState(**result)


# Convenience function
async def run_triage_workflow_v2(
    request_id: str,
    ticket: "NormalizedTicket",
    context: dict = None,
) -> SupportTriageState:
    """Run the complete SupportOps AI v2 workflow."""
    graph = SupportTriageGraphV2()

    initial_state = SupportTriageState(
        request_id=request_id,
        ticket=ticket,
        context=context or {},
    )

    return await graph.execute(initial_state)
