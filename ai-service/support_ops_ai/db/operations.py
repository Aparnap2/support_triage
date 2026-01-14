"""Database operations for SupportOps AI.

Provides async CRUD operations for all database tables.
"""

from datetime import datetime, timedelta
from typing import Any, Optional
from asyncpg import Record
import structlog

from support_ops_ai.db.connection import get_db

logger = structlog.get_logger(__name__)


# ============================================
# TICKET OPERATIONS
# ============================================

class TicketDB:
    """Ticket database operations."""

    @staticmethod
    async def create(
        external_id: Optional[str],
        source: str,
        customer_email: str,
        customer_name: Optional[str],
        subject: str,
        description: str,
        raw_body: str,
        channel_data: dict = None,
    ) -> int:
        """Create a new ticket and return its ID."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO tickets (
                    external_id, source, customer_email, customer_name,
                    subject, description, raw_body, channel_data
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING id
                """,
                external_id,
                source,
                customer_email,
                customer_name,
                subject,
                description,
                raw_body,
                channel_data or {},
            )
            return row["id"]

    @staticmethod
    async def get_by_id(ticket_id: int) -> Optional[Record]:
        """Get ticket by ID."""
        async with get_db() as conn:
            return await conn.fetchrow(
                "SELECT * FROM tickets WHERE id = $1",
                ticket_id,
            )

    @staticmethod
    async def get_by_external_id(external_id: str, source: str) -> Optional[Record]:
        """Get ticket by external ID and source."""
        async with get_db() as conn:
            return await conn.fetchrow(
                "SELECT * FROM tickets WHERE external_id = $1 AND source = $2",
                external_id,
                source,
            )

    @staticmethod
    async def update_analysis(
        ticket_id: int,
        intent: str,
        intent_confidence: float,
        sentiment: str,
        sentiment_score: float,
        priority_score: int,
        risk_score: float,
        is_escalated: bool,
        queue: str,
    ) -> None:
        """Update ticket with AI analysis results."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE tickets SET
                    intent = $2,
                    intent_confidence = $3,
                    sentiment = $4,
                    sentiment_score = $5,
                    priority_score = $6,
                    risk_score = $7,
                    is_escalated = $8,
                    queue = $9,
                    updated_at = NOW()
                WHERE id = $1
                """,
                ticket_id,
                intent,
                intent_confidence,
                sentiment,
                sentiment_score,
                priority_score,
                risk_score,
                is_escalated,
                queue,
            )

    @staticmethod
    async def update_status(ticket_id: int, status: str) -> None:
        """Update ticket status."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE tickets SET
                    status = $2,
                    updated_at = NOW()
                WHERE id = $1
                """,
                ticket_id,
                status,
            )

    @staticmethod
    async def get_pending_hitl(limit: int = 50) -> list[Record]:
        """Get pending HITL items."""
        async with get_db() as conn:
            return await conn.fetch(
                """
                SELECT * FROM v_hitl_pending
                LIMIT $1
                """,
                limit,
            )

    @staticmethod
    async def search_by_customer(customer_email: str, limit: int = 20) -> list[Record]:
        """Search tickets by customer email."""
        async with get_db() as conn:
            return await conn.fetch(
                """
                SELECT * FROM tickets
                WHERE customer_email = $1
                ORDER BY received_at DESC
                LIMIT $2
                """,
                customer_email,
                limit,
            )


# ============================================
# CUSTOMER OPERATIONS
# ============================================

class CustomerDB:
    """Customer database operations."""

    @staticmethod
    async def get_by_email(email: str) -> Optional[Record]:
        """Get customer by email."""
        async with get_db() as conn:
            return await conn.fetchrow(
                "SELECT * FROM customers WHERE email = $1",
                email,
            )

    @staticmethod
    async def create_or_update(
        email: str,
        name: Optional[str] = None,
        tier: str = "free",
        mrr: float = 0.0,
        is_enterprise: bool = False,
        is_contract: bool = False,
        is_at_risk: bool = False,
        is_churn_watch: bool = False,
    ) -> int:
        """Create or update a customer and return their ID."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO customers (
                    email, name, tier, mrr, is_enterprise, is_contract,
                    is_at_risk, is_churn_watch
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                ON CONFLICT (email) DO UPDATE SET
                    name = COALESCE($2, customers.name),
                    tier = $3,
                    mrr = $4,
                    is_enterprise = $5,
                    is_contract = $6,
                    is_at_risk = $7,
                    is_churn_watch = $8,
                    updated_at = NOW()
                RETURNING id
                """,
                email,
                name,
                tier,
                mrr,
                is_enterprise,
                is_contract,
                is_at_risk,
                is_churn_watch,
            )
            return row["id"]

    @staticmethod
    async def increment_escalation(email: str) -> None:
        """Increment escalation count for customer."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE customers SET
                    escalation_count_30d = escalation_count_30d + 1,
                    updated_at = NOW()
                WHERE email = $1
                """,
                email,
            )


# ============================================
# DECISION OPERATIONS
# ============================================

class DecisionDB:
    """Decision database operations."""

    @staticmethod
    async def create(
        ticket_id: int,
        request_id: str,
        decision: str,
        confidence: float,
        risk_score: Optional[float],
        risk_factors: dict,
        rationale: str,
        intent: str,
        sentiment: str,
        model_used: str,
        processing_time_ms: int,
    ) -> int:
        """Create a decision record."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO decisions (
                    ticket_id, request_id, decision, confidence, risk_score,
                    risk_factors, rationale, intent, sentiment, model_used,
                    processing_time_ms
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                RETURNING id
                """,
                ticket_id,
                request_id,
                decision,
                confidence,
                risk_score,
                risk_factors,
                rationale,
                intent,
                sentiment,
                model_used,
                processing_time_ms,
            )
            return row["id"]

    @staticmethod
    async def get_by_ticket(ticket_id: int) -> list[Record]:
        """Get all decisions for a ticket."""
        async with get_db() as conn:
            return await conn.fetch(
                "SELECT * FROM decisions WHERE ticket_id = $1 ORDER BY created_at DESC",
                ticket_id,
            )

    @staticmethod
    async def get_by_request(request_id: str) -> Optional[Record]:
        """Get decision by request ID."""
        async with get_db() as conn:
            return await conn.fetchrow(
                "SELECT * FROM decisions WHERE request_id = $1",
                request_id,
            )


# ============================================
# ACTION OPERATIONS
# ============================================

class ActionDB:
    """Action database operations."""

    @staticmethod
    async def create(
        ticket_id: int,
        decision_id: Optional[int],
        action_type: str,
        payload: dict = None,
        reply_content: Optional[str] = None,
    ) -> int:
        """Create an action record."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO actions (
                    ticket_id, decision_id, action_type, payload, reply_content
                )
                VALUES ($1, $2, $3, $4, $5)
                RETURNING id
                """,
                ticket_id,
                decision_id,
                action_type,
                payload or {},
                reply_content,
            )
            return row["id"]

    @staticmethod
    async def update_status(action_id: int, status: str) -> None:
        """Update action status."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE actions SET
                    status = $2,
                    executed_at = NOW()
                WHERE id = $1
                """,
                action_id,
                status,
            )


# ============================================
# HITL QUEUE OPERATIONS
# ============================================

class HitlQueueDB:
    """HITL queue database operations."""

    @staticmethod
    async def create(
        ticket_id: int,
        decision_id: int,
        priority: str,
        original_content: str,
        ai_confidence: float,
        auto_reply_eligible: bool,
    ) -> int:
        """Create a HITL queue item."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO hitl_queue (
                    ticket_id, decision_id, priority, original_content,
                    ai_confidence, auto_reply_eligible
                )
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
                """,
                ticket_id,
                decision_id,
                priority,
                original_content,
                ai_confidence,
                auto_reply_eligible,
            )
            return row["id"]

    @staticmethod
    async def get_pending(limit: int = 50) -> list[Record]:
        """Get pending HITL items."""
        async with get_db() as conn:
            return await conn.fetch(
                """
                SELECT * FROM hitl_queue
                WHERE status = 'pending'
                ORDER BY
                    CASE priority
                        WHEN 'urgent' THEN 1
                        WHEN 'high' THEN 2
                        WHEN 'medium' THEN 3
                        WHEN 'low' THEN 4
                    END,
                    created_at ASC
                LIMIT $1
                """,
                limit,
            )

    @staticmethod
    async def get_by_id(hitl_id: int) -> Optional[Record]:
        """Get HITL item by ID."""
        async with get_db() as conn:
            return await conn.fetchrow(
                """
                SELECT hq.*, t.subject, t.customer_email, t.description,
                       t.intent, t.sentiment, t.priority_score, t.risk_score
                FROM hitl_queue hq
                JOIN tickets t ON hq.ticket_id = t.id
                WHERE hq.id = $1
                """,
                hitl_id,
            )

    @staticmethod
    async def approve(
        hitl_id: int,
        reviewer_email: str,
        edited_content: Optional[str] = None,
    ) -> None:
        """Approve a HITL item."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE hitl_queue SET
                    status = 'approved',
                    edited_content = COALESCE($3, original_content),
                    reviewer_email = $2,
                    reviewed_at = NOW()
                WHERE id = $1
                """,
                hitl_id,
                reviewer_email,
                edited_content,
            )

    @staticmethod
    async def reject(hitl_id: int, reviewer_email: str, reason: str) -> None:
        """Reject a HITL item."""
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE hitl_queue SET
                    status = 'rejected',
                    rejection_reason = $3,
                    reviewer_email = $2,
                    reviewed_at = NOW()
                WHERE id = $1
                """,
                hitl_id,
                reviewer_email,
                reason,
            )

    @staticmethod
    async def get_stats() -> dict:
        """Get HITL queue statistics."""
        async with get_db() as conn:
            stats = await conn.fetchrow(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'pending') as pending,
                    COUNT(*) FILTER (WHERE status = 'in_review') as in_review,
                    COUNT(*) FILTER (WHERE status = 'approved') as approved,
                    COUNT(*) FILTER (WHERE status = 'rejected') as rejected,
                    COUNT(*) as total
                FROM hitl_queue
                """
            )
            return dict(stats)


# ============================================
# AUDIT LOG OPERATIONS
# ============================================

class AuditDB:
    """Audit log database operations."""

    @staticmethod
    async def create(
        request_id: str,
        ticket_id: Optional[int],
        step_name: str,
        step_order: int,
        step_logs: list[dict],
        errors: list[dict],
        timings: dict,
        state_snapshot: Optional[dict] = None,
    ) -> int:
        """Create an audit log entry."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO audit_logs (
                    request_id, ticket_id, step_name, step_order,
                    step_logs, errors, timings, state_snapshot
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING id
                """,
                request_id,
                ticket_id,
                step_name,
                step_order,
                step_logs,
                errors,
                timings,
                state_snapshot,
            )
            return row["id"]

    @staticmethod
    async def get_by_request(request_id: str) -> list[Record]:
        """Get all audit logs for a request."""
        async with get_db() as conn:
            return await conn.fetch(
                """
                SELECT * FROM audit_logs
                WHERE request_id = $1
                ORDER BY step_order ASC
                """,
                request_id,
            )

    @staticmethod
    async def get_trace(request_id: str) -> list[dict]:
        """Get complete trace for a request (ordered for replay)."""
        logs = await AuditDB.get_by_request(request_id)
        return [dict(log) for log in logs]


# ============================================
# EMBEDDING OPERATIONS (pgvector)
# ============================================

class EmbeddingDB:
    """Embedding database operations with pgvector."""

    @staticmethod
    async def store(
        ticket_id: int,
        embedding: list[float],
        metadata: dict = None,
    ) -> int:
        """Store ticket embedding."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO ticket_embeddings (ticket_id, embedding, metadata)
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                ticket_id,
                embedding,
                metadata or {},
            )
            return row["id"]

    @staticmethod
    async def find_similar(
        embedding: list[float],
        limit: int = 5,
        exclude_ticket_id: Optional[int] = None,
    ) -> list[Record]:
        """Find similar tickets using cosine similarity."""
        async with get_db() as conn:
            if exclude_ticket_id:
                return await conn.fetch(
                    """
                    SELECT
                        te.ticket_id,
                        1 - (te.embedding <=> $1) AS similarity,
                        te.metadata,
                        t.subject,
                        t.description,
                        t.intent,
                        t.sentiment,
                        t.resolution
                    FROM ticket_embeddings te
                    JOIN tickets t ON te.ticket_id = t.id
                    WHERE te.ticket_id != $2
                    ORDER BY te.embedding <=> $1
                    LIMIT $3
                    """,
                    embedding,
                    exclude_ticket_id,
                    limit,
                )
            else:
                return await conn.fetch(
                    """
                    SELECT
                        te.ticket_id,
                        1 - (te.embedding <=> $1) AS similarity,
                        te.metadata,
                        t.subject,
                        t.description,
                        t.intent,
                        t.sentiment,
                        t.resolution
                    FROM ticket_embeddings te
                    JOIN tickets t ON te.ticket_id = t.id
                    ORDER BY te.embedding <=> $1
                    LIMIT $2
                    """,
                    embedding,
                    limit,
                )

    @staticmethod
    async def delete_by_ticket(ticket_id: int) -> None:
        """Delete embeddings for a ticket."""
        async with get_db() as conn:
            await conn.execute(
                "DELETE FROM ticket_embeddings WHERE ticket_id = $1",
                ticket_id,
            )
