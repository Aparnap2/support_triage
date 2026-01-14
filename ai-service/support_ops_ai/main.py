"""FastAPI server for Support Triage AI Service.

Provides REST API endpoints for:
- Ticket ingestion
- AI analysis
- Draft reply generation
- HITL workflow management
"""

import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import structlog

from .config import settings
from .models.ticket import (
    RawTicketInput,
    NormalizedTicket,
    DecisionRequest,
    DecisionResponse,
    TicketSource,
    TicketStatus,
    TicketPriority,
    SupportTriageState,
)
from .graphs.support_triage_graph import run_triage_workflow
from .tasks.celery_app import process_ticket_task

# Configure structured logging
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(settings.log_level),
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=False,
)

logger = structlog.get_logger(__name__)


# ============================================
# LIFESPAN CONTEXT
# ============================================


@asynccontextmanager
async def lifespan(app: FastAPI) -> None:
    """Application lifespan handler."""
    # Startup
    logger.info("application_starting", app_name=settings.app_name)
    yield
    # Shutdown
    logger.info("application_shutting_down")


# ============================================
# FASTAPI APP
# ============================================


app = FastAPI(
    title="Support Triage AI Service",
    description="AI-Driven Customer Support Triage & Resolution Agent",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================
# REQUEST / RESPONSE MODELS
# ============================================


class IngestTicketRequest(BaseModel):
    """Request to ingest a new ticket."""

    source: str  # email, slack, freshdesk, web_form, api
    external_id: Optional[str] = None
    customer_email: str
    customer_name: Optional[str] = None
    subject: str
    body: str
    body_html: Optional[str] = None
    channel_data: dict[str, Any] = Field(default_factory=dict)


class IngestTicketResponse(BaseModel):
    """Response after ticket ingestion."""

    ticket_id: str
    status: str
    queued_for_analysis: bool
    priority: Optional[str] = None
    intent: Optional[str] = None


class AnalyzeRequest(BaseModel):
    """Request to analyze a ticket."""

    ticket_id: str
    subject: str  # Added missing field
    ticket_text: str
    customer_email: str
    include_reply_generation: bool = True


class AnalyzeResponse(BaseModel):
    """Response from ticket analysis."""

    ticket_id: str
    intent: str
    intent_confidence: float
    sentiment: str
    sentiment_score: float
    priority_score: int
    priority_level: str
    is_escalated: bool
    escalation_reason: Optional[str] = None
    recommended_queue: str
    processing_time_ms: int


class DraftReplyRequest(BaseModel):
    """Request to generate a draft reply."""

    ticket_id: str
    ticket_text: str
    customer_email: str
    intent: str
    sentiment: str
    subject: str  # Added missing field
    conversation_history: list[dict[str, Any]] = Field(default_factory=list)


class DraftReplyResponse(BaseModel):
    """Response with generated draft reply."""

    ticket_id: str
    draft_content: str
    confidence: float
    tone: str
    model_used: str


class ReplyActionRequest(BaseModel):
    """Request to approve/reject/edit a draft."""

    action: str  # approve, reject, edit
    edited_content: Optional[str] = None
    rejection_reason: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    timestamp: str


# ============================================
# HELPER FUNCTIONS
# ============================================


def normalize_source(source: str) -> TicketSource:
    """Normalize source string to TicketSource enum."""
    source_lower = source.lower().replace("-", "_")
    try:
        return TicketSource(source_lower)
    except ValueError:
        return TicketSource.API


def normalize_ticket(
    request: IngestTicketRequest, ticket_id: str
) -> NormalizedTicket:
    """Convert ingestion request to normalized ticket."""
    return NormalizedTicket(
        source=normalize_source(request.source),
        external_id=request.external_id,
        customer_email=request.customer_email,
        customer_name=request.customer_name,
        subject=request.subject,
        description=request.body,
        raw_body=request.body or "",
        channel_data=request.channel_data,
    )


# ============================================
# API ENDPOINTS
# ============================================


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        timestamp=datetime.utcnow().isoformat(),
    )


@app.post("/api/v1/tickets/ingest", response_model=IngestTicketResponse)
async def ingest_ticket(
    request: IngestTicketRequest,
    x_background: Optional[str] = Header(None),
) -> IngestTicketResponse:
    """Ingest a new support ticket.

    This endpoint accepts tickets from any source (email, Slack, Freshdesk, etc.)
    and queues them for AI analysis.
    """
    ticket_id = str(uuid.uuid4())
    start_time = time.time()

    logger.info(
        "ticket_ingest_started",
        ticket_id=ticket_id,
        source=request.source,
        customer_email=request.customer_email,
    )

    # Normalize the ticket
    normalized = normalize_ticket(request, ticket_id)

    if x_background == "true":
        # Queue for async processing
        task = process_ticket_task.delay(normalized.model_dump())
        logger.info(
            "ticket_queued",
            ticket_id=ticket_id,
            task_id=task.id,
        )
        return IngestTicketResponse(
            ticket_id=ticket_id,
            status="queued",
            queued_for_analysis=True,
        )

    # Process synchronously
    state = await run_triage_workflow(
        request_id=ticket_id,
        ticket=normalized,
    )

    processing_time_ms = int((time.time() - start_time) * 1000)

    if state.decision_state == "ERROR":
        logger.error(
            "ticket_processing_failed",
            ticket_id=ticket_id,
            error=state.error,
        )
        raise HTTPException(status_code=500, detail=state.error)

    logger.info(
        "ticket_processed",
        ticket_id=ticket_id,
        intent=state.intent.intent.value if state.intent else None,
        priority=state.routing_decision.priority.value if state.routing_decision else None,
        processing_time_ms=processing_time_ms,
    )

    return IngestTicketResponse(
        ticket_id=ticket_id,
        status="processed",
        queued_for_analysis=False,
        priority=state.routing_decision.priority.value if state.routing_decision else None,
        intent=state.intent.intent.value if state.intent else None,
    )


@app.post("/api/v1/tickets/analyze", response_model=AnalyzeResponse)
async def analyze_ticket(request: AnalyzeRequest) -> AnalyzeResponse:
    """Analyze a ticket for intent, sentiment, and priority."""
    start_time = time.time()

    # Create minimal normalized ticket
    ticket = NormalizedTicket(
        source=TicketSource.API,
        customer_email=request.customer_email,
        subject=request.subject,
        description=request.ticket_text,
        raw_body=request.ticket_text,
    )

    # Run triage workflow
    state = await run_triage_workflow(
        request_id=request.ticket_id,
        ticket=ticket,
    )

    processing_time_ms = int((time.time() - start_time) * 1000)

    if state.decision_state == "ERROR":
        raise HTTPException(status_code=500, detail=state.error)

    return AnalyzeResponse(
        ticket_id=request.ticket_id,
        intent=state.intent.intent.value if state.intent else "unknown",
        intent_confidence=state.intent.confidence if state.intent else 0.0,
        sentiment=state.sentiment.sentiment.value if state.sentiment else "neutral",
        sentiment_score=state.sentiment.score if state.sentiment else 0.0,
        priority_score=state.priority.score if state.priority else 0,
        priority_level=state.routing_decision.priority.value if state.routing_decision else "medium",
        is_escalated=state.routing_decision.is_escalated if state.routing_decision else False,
        escalation_reason=state.priority.escalation_reason if state.priority else None,
        recommended_queue=state.intent.suggested_queue if state.intent else "general",
        processing_time_ms=processing_time_ms,
    )


@app.post("/api/v1/tickets/{ticket_id}/draft", response_model=DraftReplyResponse)
async def generate_draft_reply(
    ticket_id: str,
    request: DraftReplyRequest,
) -> DraftReplyResponse:
    """Generate a draft reply for a ticket."""
    # This would typically fetch the full ticket context
    # For now, use the provided data

    from .graphs.support_triage_graph import SupportTriageGraph

    # Create state for reply generation only
    ticket = NormalizedTicket(
        source=TicketSource.API,
        customer_email=request.customer_email,
        subject=request.subject,
        description=request.ticket_text,
        raw_body=request.ticket_text,
    )

    state = SupportTriageGraph()._generate_draft_reply(
        SupportTriageState(
            request_id=ticket_id,
            ticket=ticket,
        )
    )

    if not state.draft_reply:
        raise HTTPException(status_code=500, detail="Failed to generate draft")

    return DraftReplyResponse(
        ticket_id=ticket_id,
        draft_content=state.draft_reply.content,
        confidence=state.draft_reply.confidence,
        tone=state.draft_reply.tone,
        model_used=state.draft_reply.model_used,
    )


@app.post("/api/v1/drafts/{draft_id}/action")
async def reply_action(
    draft_id: str,
    action: ReplyActionRequest,
) -> dict[str, str]:
    """Handle HITL action on a draft reply (approve, reject, edit)."""
    # This would interact with the database to record the action
    # and potentially trigger the actual reply sending

    if action.action not in ["approve", "reject", "edit"]:
        raise HTTPException(
            status_code=400,
            detail="Action must be one of: approve, reject, edit",
        )

    return {
        "draft_id": draft_id,
        "action": action.action,
        "recorded_at": datetime.utcnow().isoformat(),
        "message": f"Draft {action.action} successfully",
    }


# ============================================
# WEBHOOK ENDPOINTS
# ============================================


@app.post("/api/v1/webhooks/freshdesk")
async def freshdesk_webhook(
    payload: dict[str, Any],
    x_freshdesk_signature: Optional[str] = Header(None),
) -> dict[str, Any]:
    """Handle incoming webhooks from Freshdesk."""
    import hmac
    import hashlib

    # Verify signature if configured
    if settings.freshdesk_webhook_secret and x_freshdesk_signature:
        expected = hmac.new(
            settings.freshdesk_webhook_secret.encode(),
            str(payload).encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(x_freshdesk_signature, expected):
            raise HTTPException(status_code=401, detail="Invalid signature")

    # Parse the webhook
    from .services.freshdesk import FreshdeskService

    ticket_input = FreshdeskService.parse_webhook_payload(payload)

    # Queue for processing
    ticket_id = str(uuid.uuid4())
    task = process_ticket_task.delay(ticket_input.model_dump())

    return {
        "ticket_id": ticket_id,
        "status": "queued",
        "task_id": task.id,
    }


# ============================================
# BATCH OPERATIONS
# ============================================


@app.post("/api/v1/tickets/bulk/analyze")
async def bulk_analyze_tickets(
    ticket_ids: list[str],
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    """Queue multiple tickets for analysis."""
    task_ids = []

    for ticket_id in ticket_ids:
        task = process_ticket_task.delay(
            {
                "ticket_id": ticket_id,
                "source": "api",
                "customer_email": "pending@analysis.com",
                "subject": "Pending analysis",
                "description": "Waiting for ticket data",
            }
        )
        task_ids.append(task.id)

    return {
        "queued_count": len(task_ids),
        "task_ids": task_ids,
    }


# ============================================
# ERROR HANDLERS
# ============================================


@app.exception_handler(ValueError)
async def value_error_handler(request: Any, exc: ValueError) -> HTTPException:
    """Handle value errors."""
    return HTTPException(status_code=400, detail=str(exc))


@app.exception_handler(Exception)
async def general_error_handler(request: Any, exc: Exception) -> HTTPException:
    """Handle unexpected errors."""
    return HTTPException(status_code=500, detail="Internal server error")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )
