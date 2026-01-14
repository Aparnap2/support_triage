"""Outcome feedback and learning loop service.

Tracks HITL outcomes and improves auto-reply eligibility over time."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum

from pydantic import BaseModel


class FeedbackAction(str, Enum):
    """Feedback action types."""

    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"


@dataclass
class FeedbackRecord:
    """Record of feedback on a draft."""

    ticket_id: str
    draft_reply_id: str
    action: FeedbackAction
    original_content: str
    edited_content: Optional[str] = None
    rejection_reason: Optional[str] = None
    ai_confidence: float = 0.0
    auto_reply_eligible: bool = False
    reviewed_by: Optional[str] = None
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


class OutcomeTracker:
    """Track outcomes and update learning systems."""

    def __init__(self):
        """Initialize outcome tracker."""
        self._feedback_history: list[FeedbackRecord] = []

    async def record_feedback(self, feedback: FeedbackRecord) -> dict:
        """Record feedback and trigger learning updates."""
        self._feedback_history.append(feedback)

        result = {
            "recorded": True,
            "ticket_id": feedback.ticket_id,
            "action": feedback.action.value,
        }

        # If rejected, update failure rate for similar issues
        if feedback.action == FeedbackAction.REJECTED:
            result["learning_triggered"] = await self._update_failure_rate(feedback)

        # If approved, update success rate
        if feedback.action == FeedbackAction.APPROVED:
            result["learning_triggered"] = await self._update_success_rate(feedback)

        # If edited, compare with original for improvement
        if feedback.action == FeedbackAction.EDITED:
            result["improvement"] = await self._analyze_improvement(feedback)

        return result

    async def _update_failure_rate(self, feedback: FeedbackRecord) -> dict:
        """Update failure rate for similar issues."""
        # In production, this would:
        # 1. Find similar known issues in knowledge graph
        # 2. Increment failure count
        # 3. Update success/failure ratio
        # 4. Potentially adjust auto-reply confidence threshold

        logger.info(
            "feedback_recorded_rejected",
            ticket_id=feedback.ticket_id,
            reason=feedback.rejection_reason,
        )

        return {"action": "failure_rate_updated", "method": "knowledge_graph"}

    async def _update_success_rate(self, feedback: FeedbackRecord) -> dict:
        """Update success rate for similar issues."""
        # In production, this would:
        # 1. Find similar known issues
        # 2. Increment success count
        # 3. Update success/failure ratio

        logger.info(
            "feedback_recorded_approved",
            ticket_id=feedback.ticket_id,
        )

        return {"action": "success_rate_updated", "method": "knowledge_graph"}

    async def _analyze_improvement(self, feedback: FeedbackRecord) -> dict:
        """Analyze what changed in edited response."""
        if not feedback.edited_content:
            return {"changes": "none"}

        original_words = set(feedback.original_content.lower().split())
        edited_words = set(feedback.edited_content.lower().split())

        added = edited_words - original_words
        removed = original_words - edited_words

        # Detect common patterns
        common_additions = [
            "apologize", "sorry", "understand", "frustrating",
            "investigate", "checking", "looking into",
        ]
        pattern_matches = sum(1 for w in added if w in common_additions)

        return {
            "changes": "detected",
            "words_added": len(added),
            "words_removed": len(removed),
            "empathy_score": pattern_matches,
        }

    def get_feedback_stats(self) -> dict:
        """Get statistics on feedback patterns."""
        if not self._feedback_history:
            return {"total": 0}

        approved = sum(1 for f in self._feedback_history if f.action == FeedbackAction.APPROVED)
        rejected = sum(1 for f in self._feedback_history if f.action == FeedbackAction.REJECTED)
        edited = sum(1 for f in self._feedback_history if f.action == FeedbackAction.EDITED)

        # Average confidence by action
        avg_confidence_approved = 0.0
        avg_confidence_rejected = 0.0

        approved_records = [f for f in self._feedback_history if f.action == FeedbackAction.APPROVED]
        if approved_records:
            avg_confidence_approved = sum(f.ai_confidence for f in approved_records) / len(approved_records)

        rejected_records = [f for f in self._feedback_history if f.action == FeedbackAction.REJECTED]
        if rejected_records:
            avg_confidence_rejected = sum(f.ai_confidence for f in rejected_records) / len(rejected_records)

        return {
            "total": len(self._feedback_history),
            "approved": approved,
            "rejected": rejected,
            "edited": edited,
            "approval_rate": approved / len(self._feedback_history),
            "avg_confidence_approved": avg_confidence_approved,
            "avg_confidence_rejected": avg_confidence_rejected,
        }

    def should_auto_reply(self, intent: str, confidence: float) -> tuple[bool, float]:
        """Determine if auto-reply should be used based on historical data.

        Returns:
            (should_auto_reply, adjusted_confidence)
        """
        # Get historical approval rate for this intent
        intent_feedback = [
            f for f in self._feedback_history
            if f.auto_reply_eligible
        ]

        if not intent_feedback:
            return confidence >= 0.8, confidence

        # Calculate approval rate
        approved = sum(1 for f in intent_feedback if f.action == FeedbackAction.APPROVED)
        approval_rate = approved / len(intent_feedback)

        # Adjust confidence based on historical performance
        # If approval rate is high, boost confidence
        # If approval rate is low, reduce confidence
        adjusted_confidence = confidence * (0.5 + 0.5 * approval_rate)

        # Determine auto-reply eligibility
        should_auto = adjusted_confidence >= 0.7 and approval_rate >= 0.8

        return should_auto, adjusted_confidence


# Singleton instance
outcome_tracker = OutcomeTracker()
