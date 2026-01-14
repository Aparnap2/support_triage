"""Pydantic models for Support Triage AI Agent."""

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class TicketSource(str, Enum):
    """Supported ticket sources."""

    EMAIL = "email"
    SLACK = "slack"
    FRESHDESK = "freshdesk"
    WEB_FORM = "web_form"
    API = "api"


class TicketStatus(str, Enum):
    """Ticket status states."""

    NEW = "new"
    OPEN = "open"
    PENDING = "pending"
    RESOLVED = "resolved"
    CLOSED = "closed"
    ESCALATED = "escalated"


class TicketPriority(str, Enum):
    """Ticket priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class IntentType(str, Enum):
    """Support ticket intent categories."""

    BILLING = "billing"
    BUG = "bug"
    ACCOUNT = "account"
    FEATURE_REQUEST = "feature_request"
    GENERAL = "general"
    TECHNICAL = "technical"
    REFUND = "refund"
    SHIPPING = "shipping"
    COMPLAINT = "compliment"  # typo in original, fixing


class SentimentType(str, Enum):
    """Sentiment classification."""

    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


# ============================================
# INPUT MODELS (Ingestion Layer)
# ============================================


class RawTicketInput(BaseModel):
    """Raw ticket input from any source."""

    source: TicketSource
    external_id: Optional[str] = None

    # Customer info
    customer_email: str
    customer_name: Optional[str] = None

    # Content
    subject: str
    body: str
    body_html: Optional[str] = None

    # Metadata
    timestamp: Optional[datetime] = None
    channel_data: dict[str, Any] = Field(default_factory=dict)


class NormalizedTicket(BaseModel):
    """Normalized ticket after ingestion."""

    # Identity
    source: TicketSource
    external_id: Optional[str] = None
    customer_email: str
    customer_name: Optional[str] = None

    # Content
    subject: str
    description: str
    raw_body: str

    # Processing state
    status: TicketStatus = TicketStatus.NEW
    priority: TicketPriority = TicketPriority.MEDIUM

    # Metadata
    received_at: datetime = Field(default_factory=datetime.utcnow)
    channel_data: dict[str, Any] = Field(default_factory=dict)


# ============================================
# AI ANALYSIS MODELS
# ============================================


class IntentAnalysis(BaseModel):
    """Result of intent classification."""

    intent: IntentType
    confidence: float = Field(ge=0, le=1)
    reasoning: str
    suggested_queue: str


class SentimentAnalysis(BaseModel):
    """Result of sentiment analysis."""

    sentiment: SentimentType
    score: float = Field(ge=-1, le=1)  # -1 to 1 scale
    urgency_indicators: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


class PriorityScore(BaseModel):
    """Computed priority score."""

    score: int = Field(ge=0, le=100)
    factors: dict[str, float]
    escalation_required: bool
    escalation_reason: Optional[str] = None


class TicketAnalysis(BaseModel):
    """Complete AI analysis result."""

    intent: IntentAnalysis
    sentiment: SentimentAnalysis
    priority: PriorityScore

    # Routing decision
    recommended_queue: str
    recommended_assignee: Optional[str] = None

    # Processing metadata
    model_used: str
    processing_time_ms: int


# ============================================
# ROUTING MODELS
# ============================================


class RoutingDecision(BaseModel):
    """Routing decision for a ticket."""

    ticket_id: str
    queue: str
    assignee: Optional[str] = None
    is_escalated: bool = False
    escalation_reason: Optional[str] = None
    priority: TicketPriority
    confidence: float = Field(ge=0, le=1)


# ============================================
# DRAFT REPLY MODELS
# ============================================


class ReplyContext(BaseModel):
    """Context for generating a reply."""

    ticket_id: str
    customer_email: str
    subject: str
    description: str
    conversation_history: list[dict] = Field(default_factory=list)
    intent: IntentType
    sentiment: SentimentType
    company_context: Optional[str] = None
    agent_notes: Optional[str] = None


class DraftReply(BaseModel):
    """Generated draft reply for review."""

    ticket_id: str
    content: str
    confidence: float = Field(ge=0, le=1)
    tone: str  # "professional", "empathetic", "technical"
    suggestions: list[str] = Field(default_factory=list)

    # For audit
    model_used: str
    tokens_used: int


class ReplyAction(BaseModel):
    """Action taken on a draft reply."""

    draft_id: str
    action: str  # "approve", "reject", "edit"
    edited_content: Optional[str] = None
    rejection_reason: Optional[str] = None


# ============================================
# DECISION REQUEST / RESPONSE (LangGraph)
# ===========================================


class DecisionRequest(BaseModel):
    """Request to the AI decision engine."""

    request_id: str
    ticket: NormalizedTicket
    request_type: str  # "analyze", "route", "reply", "full"
    context: dict[str, Any] = Field(default_factory=dict)


class DecisionResponse(BaseModel):
    """Response from the AI decision engine."""

    request_id: str
    success: bool
    analysis: Optional[TicketAnalysis] = None
    routing: Optional[RoutingDecision] = None
    draft_reply: Optional[DraftReply] = None
    error: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


# ============================================
# SOP STATE MODELS (LangGraph)
# ===========================================


class DecisionType(str, Enum):
    """Decision types per SOP-SUP-001."""

    AUTO_SENT = "auto_sent"
    HITL = "hitl"
    ESCALATE = "escalate"
    FAILED_SAFE = "failed_safe"


class DecisionResult(BaseModel):
    """Decision result with confidence bands per SOP-SUP-001."""

    decision: DecisionType
    confidence: float  # 0-1
    risk_score: float  # 0-1
    risk_factors: dict[str, float] = Field(default_factory=dict)
    rationale: str
    should_escalate: bool = False
    escalation_reasons: list[str] = Field(default_factory=list)

    @property
    def confidence_band(self) -> str:
        """Get confidence band label."""
        if self.confidence >= 0.90:
            return "high"
        elif self.confidence >= 0.70:
            return "medium"
        return "low"


class ContextResult(BaseModel):
    """Result of context retrieval."""

    customer_tier: str = "free"
    customer_mrr: float = 0.0
    is_enterprise: bool = False
    recent_tickets: list[dict] = Field(default_factory=list)
    similar_tickets: list[dict] = Field(default_factory=list)
    blocked_keywords: list[str] = Field(default_factory=list)
    should_escalate: bool = False
    escalation_reasons: list[str] = Field(default_factory=list)


class ActionResult(BaseModel):
    """Result of action execution."""

    action_type: str  # "auto_reply", "hitl_created", "escalated", "failed_safe"
    success: bool
    payload: dict = Field(default_factory=dict)
    error: Optional[str] = None


class SupportTriageState(BaseModel):
    """LangGraph state for support triage workflow (PRD v3.0 spec)."""

    # Request tracking
    request_id: str
    ticket: Optional[NormalizedTicket] = None

    # AI Analysis
    classification: Optional[IntentAnalysis] = None
    sentiment: Optional[SentimentAnalysis] = None

    # Context (from pgvector + customer store)
    context: Optional[ContextResult] = None

    # Decision (per SOP-SUP-001 confidence bands)
    decision: Optional[DecisionResult] = None

    # Action
    action: Optional[ActionResult] = None

    # Routing
    routing_decision: Optional[RoutingDecision] = None
    draft_reply: Optional[DraftReply] = None

    # Audit fields per PRD spec
    step_logs: list[dict] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)
    timings: dict[str, int] = Field(default_factory=dict)

    # State tracking
    current_step: str = "start"
    decision_state: str = "pending"  # pending, confident, escalate, error
    error: Optional[str] = None

    # Metadata
    model_used: str = "unknown"
    processing_time_ms: int = 0

    class Config:
        extra = "allow"

    def add_step_log(self, step: str, data: dict) -> None:
        """Add a step log entry."""
        self.step_logs.append({
            "step": step,
            "timestamp": datetime.utcnow().isoformat(),
            "data": data,
        })

    def add_error(self, step: str, error: str, recoverable: bool = True) -> None:
        """Add an error entry."""
        self.errors.append({
            "step": step,
            "error": error,
            "recoverable": recoverable,
            "timestamp": datetime.utcnow().isoformat(),
        })

    def add_timing(self, step: str, duration_ms: int) -> None:
        """Add timing for a step."""
        self.timings[step] = duration_ms
