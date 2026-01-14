"""pgvector context service for semantic similarity search.

Provides similar ticket retrieval using cosine similarity via pgvector.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from pydantic import BaseModel
import structlog

from support_ops_ai.config import settings
from support_ops_ai.db.operations import EmbeddingDB, TicketDB

logger = structlog.get_logger(__name__)


@dataclass
class SimilarTicket:
    """Represents a similar ticket found via semantic search."""

    ticket_id: int
    similarity: float
    subject: str
    description: str
    intent: Optional[str]
    sentiment: Optional[str]
    resolution: Optional[str]
    metadata: dict


class ContextResult(BaseModel):
    """Result of context retrieval."""

    customer_tier: str = "free"
    customer_mrr: float = 0.0
    is_enterprise: bool = False
    recent_tickets: list[dict] = []
    similar_tickets: list[SimilarTicket] = []
    known_issues: list[dict] = []
    blocked_keywords: list[str] = []
    should_escalate: bool = False
    escalation_reasons: list[str] = []


class PgvectorContextService:
    """pgvector-based context service for ticket triage.

    Handles:
    - Customer profile lookup
    - Recent ticket history
    - Semantic similarity search via pgvector
    - Known issue detection
    """

    # High-risk keywords per PRD SOP-SUP-002
    HIGH_RISK_KEYWORDS = [
        "lawsuit",
        "attorney",
        "lawyer",
        "sue",
        "legal",
        "gdpr",
        "data breach",
        "security incident",
        "compromised",
        "unauthorized access",
    ]

    # Medium-risk keywords (for escalation consideration)
    MEDIUM_RISK_KEYWORDS = [
        "refund",
        "money back",
        "charge dispute",
        "unauthorized charge",
        "cancel subscription",
        "close account",
        "angry",
        "frustrated",
        "disappointed",
        "terrible service",
    ]

    def __init__(self):
        """Initialize the context service."""
        self.embedding_model = None  # Set via set_embedding_model()
        self._initialized = False

    def set_embedding_model(self, model) -> None:
        """Set the embedding model for generating vectors."""
        self.embedding_model = model
        self._initialized = True
        logger.info("pgvector_service_initialized", model=type(model).__name__)

    async def retrieve_context(
        self,
        ticket_id: int,
        customer_email: str,
        ticket_text: str,
        intent: str,
        sentiment: str,
    ) -> ContextResult:
        """Retrieve all context for a ticket.

        Args:
            ticket_id: The current ticket ID
            customer_email: Customer email for profile lookup
            ticket_text: Full ticket text for embedding
            intent: Classified intent
            sentiment: Classified sentiment

        Returns:
            ContextResult with all retrieved context
        """
        result = ContextResult()

        # 1. Customer lookup (from database)
        customer = await self._fetch_customer_context(customer_email)
        result.customer_tier = customer.get("tier", "free")
        result.customer_mrr = customer.get("mrr", 0.0)
        result.is_enterprise = customer.get("is_enterprise", False)

        # 2. Recent ticket history
        result.recent_tickets = await self._fetch_recent_tickets(customer_email, limit=5)

        # 3. Similar tickets via pgvector
        result.similar_tickets = await self._find_similar_tickets(ticket_text, ticket_id, limit=5)

        # 4. Check for blocked/risky keywords
        blocked, found = self._check_risk_keywords(ticket_text.lower())
        result.blocked_keywords = found
        result.should_escalate = blocked

        if blocked:
            result.escalation_reasons.append(f"Blocked keywords found: {', '.join(found)}")

        # 5. Check escalation triggers per SOP-SUP-002
        await self._check_escalation_triggers(
            result, customer, intent, sentiment, len(result.recent_tickets)
        )

        logger.info(
            "context_retrieved",
            ticket_id=ticket_id,
            customer_tier=result.customer_tier,
            similar_count=len(result.similar_tickets),
            should_escalate=result.should_escalate,
        )

        return result

    async def _fetch_customer_context(self, email: str) -> dict:
        """Fetch customer context from database."""
        try:
            customer = await TicketDB.search_by_customer(email, limit=1)
            if customer:
                # Get last 5 tickets to compute stats
                all_tickets = await TicketDB.search_by_customer(email, limit=5)
                escalation_count = sum(1 for t in all_tickets if t.get("is_escalated"))

                return {
                    "email": email,
                    "tier": "free",
                    "mrr": 0.0,
                    "is_enterprise": False,
                    "escalation_count_30d": escalation_count,
                }
        except Exception as e:
            logger.warning("customer_lookup_failed", email=email, error=str(e))

        return {
            "email": email,
            "tier": "free",
            "mrr": 0.0,
            "is_enterprise": False,
            "escalation_count_30d": 0,
        }

    async def _fetch_recent_tickets(self, email: str, limit: int = 5) -> list[dict]:
        """Fetch recent tickets for customer."""
        try:
            tickets = await TicketDB.search_by_customer(email, limit=limit)
            return [
                {
                    "id": t["id"],
                    "subject": t["subject"],
                    "intent": t["intent"],
                    "sentiment": t["sentiment"],
                    "status": t["status"],
                    "received_at": t["received_at"].isoformat() if t["received_at"] else None,
                }
                for t in tickets
            ]
        except Exception as e:
            logger.warning("recent_tickets_fetch_failed", email=email, error=str(e))
            return []

    async def _find_similar_tickets(
        self, ticket_text: str, exclude_ticket_id: int, limit: int = 5
    ) -> list[SimilarTicket]:
        """Find similar tickets using pgvector cosine similarity."""
        if not self._initialized or self.embedding_model is None:
            logger.warning("embedding_model_not_set", using_fallback=True)
            return []

        try:
            # Generate embedding for current ticket
            embedding = await self._generate_embedding(ticket_text)

            # Search for similar tickets
            results = await EmbeddingDB.find_similar(
                embedding=embedding,
                limit=limit,
                exclude_ticket_id=exclude_ticket_id,
            )

            similar = []
            for row in results:
                similar.append(
                    SimilarTicket(
                        ticket_id=row["ticket_id"],
                        similarity=float(row["similarity"]),
                        subject=row["subject"],
                        description=row["description"],
                        intent=row["intent"],
                        sentiment=row["sentiment"],
                        resolution=row.get("resolution"),
                        metadata=dict(row["metadata"]) if row["metadata"] else {},
                    )
                )

            return similar

        except Exception as e:
            logger.warning("similar_tickets_search_failed", error=str(e))
            return []

    async def _generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for text using the configured model."""
        try:
            # For now, use a simple approach
            # In production, use OpenAI embeddings or similar
            response = await self.embedding_model.ainvoke(
                f"Generate a dense vector representation of: {text[:1000]}"
            )
            # This is a placeholder - actual implementation depends on embedding model
            return list(response.content[:768]) if hasattr(response, "content") else []
        except Exception as e:
            logger.error("embedding_generation_failed", error=str(e))
            return []

    def _check_risk_keywords(self, text: str) -> tuple[bool, list[str]]:
        """Check for high-risk keywords in text.

        Returns:
            (should_escalate, found_keywords)
        """
        found = []
        for keyword in self.HIGH_RISK_KEYWORDS:
            if keyword.lower() in text:
                found.append(keyword)

        return len(found) > 0, found

    async def _check_escalation_triggers(
        self,
        result: ContextResult,
        customer: dict,
        intent: str,
        sentiment: str,
        recent_ticket_count: int,
    ) -> None:
        """Check escalation triggers per PRD SOP-SUP-002."""
        # High-risk enterprise customer with negative sentiment
        if (
            result.is_enterprise
            and sentiment == "negative"
            and result.customer_mrr > 1000
        ):
            result.should_escalate = True
            result.escalation_reasons.append(
                "Enterprise customer with negative sentiment and high MRR"
            )

        # Multiple escalations in recent history
        if customer.get("escalation_count_30d", 0) >= 3:
            result.should_escalate = True
            result.escalation_reasons.append(
                f"Customer has {customer['escalation_count_30d']} escalations in 30 days"
            )

        # Billing/refund intent
        if intent in ("billing", "refund") and result.is_enterprise:
            result.should_escalate = True
            result.escalation_reasons.append("Enterprise billing/refund issue")

    async def store_embedding(
        self, ticket_id: int, text: str, metadata: dict = None
    ) -> int:
        """Store embedding for a ticket after processing."""
        if not self._initialized or self.embedding_model is None:
            logger.warning("embedding_model_not_set", cannot_store=True)
            return 0

        try:
            embedding = await self._generate_embedding(text)
            if embedding:
                return await EmbeddingDB.store(
                    ticket_id=ticket_id,
                    embedding=embedding,
                    metadata=metadata,
                )
        except Exception as e:
            logger.error("embedding_storage_failed", ticket_id=ticket_id, error=str(e))

        return 0


# Singleton instance
pgvector_context_service = PgvectorContextService()
