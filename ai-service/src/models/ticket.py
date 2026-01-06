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


class SupportTriageState(BaseModel):
    """LangGraph state for support triage workflow."""

    # Request tracking
    request_id: str
    ticket: Optional[NormalizedTicket] = None

    # Analysis results
    intent: Optional[IntentAnalysis] = None
    sentiment: Optional[SentimentAnalysis] = None
    priority: Optional[PriorityScore] = None

    # Routing
    routing_decision: Optional[RoutingDecision] = None
    draft_reply: Optional[DraftReply] = None

    # State tracking
    current_step: str = "start"
    decision_state: str = "pending"  # pending, confident, escalate
    error: Optional[str] = None

    # Metadata
    model_used: str = "unknown"
    processing_time_ms: int = 0

    class Config:
        extra = "allow"
