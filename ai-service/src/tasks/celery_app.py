"""Celery configuration for async task processing."""

from typing import Any, Optional
from celery import Celery
from .config import settings


# Create Celery app
celery_app = Celery(
    "support_triage",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# Celery config
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)


@celery_app.task(bind=True)
def process_ticket_task(self, ticket_data: dict[str, Any]) -> dict[str, Any]:
    """Async task to process a ticket through the triage workflow."""
    from graphs.support_triage_graph import run_triage_workflow
    from models.ticket import NormalizedTicket

    # Reconstruct ticket from data
    ticket = NormalizedTicket(**ticket_data)

    # Run workflow
    result = run_triage_workflow(
        request_id=self.request.id,
        ticket=ticket,
    )

    return {
        "task_id": self.request.id,
        "success": result.decision_state != "ERROR",
        "routing": result.routing_decision.model_dump() if result.routing_decision else None,
        "draft_reply": result.draft_reply.model_dump() if result.draft_reply else None,
        "error": result.error,
    }


@celery_app.task(bind=True)
def generate_reply_task(
    self, ticket_id: str, context: dict[str, Any]
) -> dict[str, Any]:
    """Async task to generate a draft reply for a ticket."""
    from graphs.support_triage_graph import SupportTriageGraph
    from models.ticket import SupportTriageState, NormalizedTicket, TicketSource

    # Create minimal state with just the needed info
    state = SupportTriageState(
        request_id=ticket_id,
        ticket=NormalizedTicket(
            source=TicketSource.API,
            customer_email=context.get("customer_email", ""),
            subject=context.get("subject", ""),
            description=context.get("description", ""),
            raw_body=context.get("description", ""),
        ),
    )

    graph = SupportTriageGraph()
    result = graph._generate_draft_reply(state)

    return {
        "task_id": self.request.id,
        "draft_reply": result.draft_reply.model_dump() if result.draft_reply else None,
        "error": result.error,
    }


@celery_app.task(bind=True)
def sync_freshdesk_task(self, since_hours: int = 24) -> dict[str, Any]:
    """Sync tickets from Freshdesk."""
    from services.freshdesk import freshdesk_service
    import asyncio

    async def _sync() -> list[dict[str, Any]]:
        return await freshdesk_service.list_tickets(limit=100)

    try:
        # Run async function
        loop = asyncio.new_event_loop()
        tickets = loop.run_until_complete(_sync())
        loop.close()

        return {
            "task_id": self.request.id,
            "synced_count": len(tickets),
            "tickets": [t.get("id") for t in tickets],
        }
    except Exception as e:
        return {
            "task_id": self.request.id,
            "error": str(e),
        }


@celery_app.task
def cleanup_old_drafts_task(self, older_than_days: int = 7) -> dict[str, Any]:
    """Clean up expired draft replies."""
    # This would interact with the database
    # For now, just return success
    return {
        "cleaned_count": 0,
        "message": "Draft cleanup not yet implemented",
    }
