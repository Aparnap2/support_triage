"""Graphiti + Neo4j knowledge graph service.

Provides:
- Temporal knowledge graph for tickets and resolutions
- Similarity search for known issues
- Episodic memory for customer interactions
"""

from typing import Optional, List
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel

import structlog

logger = structlog.get_logger(__name__)


class EntityType(str, Enum):
    """Graphiti entity types."""

    TICKET = "ticket"
    CUSTOMER = "customer"
    RESOLUTION = "resolution"
    KNOWN_ISSUE = "known_issue"
    BUG_REPORT = "bug_report"


class EdgeType(str, Enum):
    """Graph edge types."""

    CAUSES = "causes"
    SIMILAR_TO = "similar_to"
    RESOLVED_BY = "resolved_by"
    ESCALATED_FROM = "escalated_from"
    AFFECTS = "affects"


@dataclass
class SimilarTicket:
    """Similar ticket from knowledge graph."""

    ticket_id: str
    similarity_score: float
    intent: str
    sentiment: float
    resolution: Optional[str]
    auto_reply_used: bool
    success: bool


@dataclass
class KnownIssue:
    """Known issue from knowledge graph."""

    issue_id: str
    intent_category: str
    keywords: list[str]
    resolution_template: str
    success_count: int
    failure_count: int
    similar_ticket_count: int


@dataclass
class CustomerEpisode:
    """Customer interaction episode."""

    episode_id: str
    customer_email: str
    mrr: float
    tier: str
    ticket_count: int
    escalation_count_30d: int
    last_interaction: datetime


class KnowledgeGraphService:
    """Service for Graphiti + Neo4j knowledge graph operations."""

    def __init__(self):
        """Initialize knowledge graph service."""
        self.graphiti = None  # Will be initialized lazily
        self._neo4j_driver = None

    async def initialize(self) -> None:
        """Initialize Graphiti and Neo4j connection."""
        try:
            from graphiti_core import Graphiti
            from graphiti_core.config import Config

            # Initialize Graphiti
            config = Config(
                uri=settings.neo4j_uri,
                user=settings.neo4j_user,
                password=settings.neo4j_password,
                database=settings.neo4j_database or "neo4j",
            )

            self.graphiti = Graphiti(config)

            # Initialize schema
            await self.graphiti.initialize_schema()

            logger.info("knowledge_graph_initialized", uri=settings.neo4j_uri)

        except ImportError as e:
            logger.warning(
                "graphiti_not_available",
                error=str(e),
                message="Using fallback similarity search",
            )
            self.graphiti = None

    async def search_similar_tickets(
        self,
        query_text: str,
        intent_category: Optional[str] = None,
        limit: int = 5,
    ) -> list[SimilarTicket]:
        """Search for similar tickets using Graphiti or fallback."""
        if self.graphiti:
            return await self._graphiti_search(query_text, intent_category, limit)
        else:
            return await self._fallback_search(query_text, intent_category, limit)

    async def _graphiti_search(
        self,
        query_text: str,
        intent_category: Optional[str] = None,
        limit: int = 5,
    ) -> list[SimilarTicket]:
        """Search using Graphiti hybrid search."""
        try:
            # Search for similar episodes
            results = await self.graphiti.search(
                query=query_text,
                filters={"type": "ticket_resolution"} if intent_category else None,
                limit=limit,
            )

            return [
                SimilarTicket(
                    ticket_id=r.entity_id,
                    similarity_score=r.score,
                    intent=r.properties.get("intent", "unknown"),
                    sentiment=r.properties.get("sentiment", 0.0),
                    resolution=r.properties.get("resolution_template"),
                    auto_reply_used=r.properties.get("auto_reply_used", False),
                    success=r.properties.get("outcome") == "resolved",
                )
                for r in results
            ]
        except Exception as e:
            logger.error("graphiti_search_failed", error=str(e))
            return await self._fallback_search(query_text, intent_category, limit)

    async def _fallback_search(
        self,
        query_text: str,
        intent_category: Optional[str] = None,
        limit: int = 5,
    ) -> list[SimilarTicket]:
        """Fallback to database-based similarity search."""
        # This would query PostgreSQL with pgvector
        # For now, return empty list
        logger.info("using_fallback_search", intent_category=intent_category)
        return []

    async def add_ticket_resolution(
        self,
        ticket_id: str,
        subject: str,
        description: str,
        intent: str,
        sentiment: float,
        resolution_template: str,
        auto_reply_used: bool,
        outcome: str,
        resolution_time_hours: float,
        customer_satisfaction: Optional[float] = None,
    ) -> str:
        """Add a ticket resolution to the knowledge graph."""
        if not self.graphiti:
            logger.warning("graphiti_not_available", action="skip_add")
            return ticket_id

        try:
            episode = await self.graphiti.add_episode(
                name=f"ticket_{ticket_id}",
                type="ticket_resolution",
                properties={
                    "ticket_id": ticket_id,
                    "subject": subject,
                    "description": description,
                    "intent": intent,
                    "sentiment": sentiment,
                    "resolution_template": resolution_template,
                    "auto_reply_used": auto_reply_used,
                    "outcome": outcome,
                    "resolution_time_hours": resolution_time_hours,
                    "customer_satisfaction": customer_satisfaction,
                    "resolved_at": datetime.utcnow().isoformat(),
                },
            )
            return episode.episode_id
        except Exception as e:
            logger.error("add_ticket_resolution_failed", error=str(e))
            return ticket_id

    async def add_known_issue(
        self,
        issue_hash: str,
        intent_category: str,
        keywords: list[str],
        resolution_template: str,
        ticket_ids: list[str],
    ) -> str:
        """Add a known issue to the knowledge graph."""
        if not self.graphiti:
            logger.warning("graphiti_not_available", action="skip_add")
            return issue_hash

        try:
            episode = await self.graphiti.add_episode(
                name=f"known_issue_{issue_hash}",
                type="known_issue",
                properties={
                    "intent_category": intent_category,
                    "keywords": keywords,
                    "resolution_template": resolution_template,
                    "ticket_count": len(ticket_ids),
                    "created_at": datetime.utcnow().isoformat(),
                },
            )

            # Link to resolved tickets
            for ticket_id in ticket_ids:
                try:
                    await self.graphiti.add_edge(
                        from_episode_id=episode.episode_id,
                        to_episode_id=ticket_id,
                        edge_type="affects",
                    )
                except Exception:
                    pass

            return episode.episode_id
        except Exception as e:
            logger.error("add_known_issue_failed", error=str(e))
            return issue_hash

    async def get_known_issue(
        self,
        intent_category: str,
        keywords: list[str],
    ) -> Optional[KnownIssue]:
        """Get a known issue by intent and keywords."""
        if not self.graphiti:
            return None

        try:
            results = await self.graphiti.search(
                query=" ".join(keywords),
                filters={"type": "known_issue"},
                limit=1,
            )

            if not results:
                return None

            r = results[0]
            return KnownIssue(
                issue_id=r.entity_id,
                intent_category=r.properties.get("intent_category", ""),
                keywords=r.properties.get("keywords", []),
                resolution_template=r.properties.get("resolution_template", ""),
                success_count=r.properties.get("success_count", 0),
                failure_count=r.properties.get("failure_count", 0),
                similar_ticket_count=r.properties.get("ticket_count", 0),
            )
        except Exception as e:
            logger.error("get_known_issue_failed", error=str(e))
            return None

    async def update_issue_outcome(
        self,
        issue_id: str,
        success: bool,
    ) -> None:
        """Update known issue success/failure count."""
        if not self.graphiti:
            return

        try:
            # Get current counts
            results = await self.graphiti.search(
                filters={"entity_id": issue_id},
                limit=1,
            )

            if not results:
                return

            current = results[0]
            success_count = current.properties.get("success_count", 0)
            failure_count = current.properties.get("failure_count", 0)

            if success:
                success_count += 1
            else:
                failure_count += 1

            # Update properties
            await self.graphiti.update_episode(
                episode_id=issue_id,
                properties={
                    "success_count": success_count,
                    "failure_count": failure_count,
                    "last_outcome_check": datetime.utcnow().isoformat(),
                },
            )
        except Exception as e:
            logger.error("update_issue_outcome_failed", error=str(e))

    async def get_customer_episode(
        self,
        customer_email: str,
    ) -> Optional[CustomerEpisode]:
        """Get customer interaction episode."""
        if not self.graphiti:
            return None

        try:
            results = await self.graphiti.search(
                query=customer_email,
                filters={"type": "customer_episode"},
                limit=1,
            )

            if not results:
                return None

            r = results[0]
            return CustomerEpisode(
                episode_id=r.entity_id,
                customer_email=r.properties.get("email", customer_email),
                mrr=r.properties.get("mrr", 0.0),
                tier=r.properties.get("tier", "unknown"),
                ticket_count=r.properties.get("total_tickets", 0),
                escalation_count_30d=r.properties.get("escalation_count_30d", 0),
                last_interaction=datetime.fromisoformat(
                    r.properties.get("last_interaction", datetime.utcnow().isoformat())
                ),
            )
        except Exception as e:
            logger.error("get_customer_episode_failed", error=str(e))
            return None

    async def upsert_customer_episode(
        self,
        customer_email: str,
        mrr: float,
        tier: str,
        ticket_count: int,
        escalation_count_30d: int,
    ) -> str:
        """Create or update customer episode."""
        if not self.graphiti:
            return customer_email

        try:
            # Check if exists
            existing = await self.get_customer_episode(customer_email)

            if existing:
                # Update
                await self.graphiti.update_episode(
                    episode_id=existing.episode_id,
                    properties={
                        "mrr": mrr,
                        "tier": tier,
                        "total_tickets": ticket_count,
                        "escalation_count_30d": escalation_count_30d,
                        "last_interaction": datetime.utcnow().isoformat(),
                    },
                )
                return existing.episode_id
            else:
                # Create new
                episode = await self.graphiti.add_episode(
                    name=f"customer_{customer_email}",
                    type="customer_episode",
                    properties={
                        "email": customer_email,
                        "mrr": mrr,
                        "tier": tier,
                        "total_tickets": ticket_count,
                        "escalation_count_30d": escalation_count_30d,
                        "first_interaction": datetime.utcnow().isoformat(),
                        "last_interaction": datetime.utcnow().isoformat(),
                    },
                )
                return episode.episode_id
        except Exception as e:
            logger.error("upsert_customer_episode_failed", error=str(e))
            return customer_email


# Import settings at module level
from support_ops_ai.config import settings


# Singleton instance
knowledge_graph_service = KnowledgeGraphService()
