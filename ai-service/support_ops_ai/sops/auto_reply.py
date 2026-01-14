"""SOP-SUP-001: Auto-Reply Eligibility Check.

Determines if a ticket qualifies for automatic reply based on:
- Customer risk score < 0.3
- Sentiment score >= 0.4
- Issue intent in known safe intents
- No escalation in last 30 days
- Confidence score >= 0.8
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime

from pydantic import BaseModel
import structlog

from services.customer_risk import customer_risk_service


logger = structlog.get_logger(__name__)


@dataclass
class AutoReplyContext:
    """Context for auto-reply eligibility check."""

    # Customer data
    customer_tier: str  # free, standard, enterprise, contract
    customer_mrr: float
    is_enterprise: bool = False
    is_contract: bool = False
    is_at_risk: bool = False
    is_churn_watch: bool = False
    escalation_count_30d: int = 0

    # Ticket data
    sentiment_score: float  # -1 to 1
    intent_category: str
    confidence_score: float
    ticket_text: str  # For keyword check
    is_escalated: bool = False
    urgency_indicators: list[str] = None

    # Knowledge graph data
    similar_ticket_success_rate: float = 0.5
    repeat_count: int = 1

    def __post_init__(self):
        if self.urgency_indicators is None:
            self.urgency_indicators = []


class AutoReplyResult(BaseModel):
    """Result of auto-reply eligibility check."""

    eligible: bool
    reason: Optional[str] = None
    risk_assessment: dict = None
    confidence_level: str = "unknown"  # high, medium, low

    # If eligible, include reply suggestion
    reply_suggestion: Optional[str] = None
    reply_template: Optional[str] = None


class AutoReplyChecker:
    """Checker for SOP-SUP-001 auto-reply eligibility."""

    # Thresholds (from SOP-SUP-001)
    LOW_RISK_THRESHOLD = 0.3
    SENTIMENT_THRESHOLD = 0.4
    CONFIDENCE_THRESHOLD = 0.8
    ESCALATION_LIMIT = 0

    # Known safe intents (from SOP-SUP-001)
    KNOWN_SAFE_INTENTS = {
        "password_reset",
        "how_to",
        "faq",
        "billing_receipt",
        "webhook_info",
        "feature_inquiry",
        "status_check",
        "account_update",
        "general",
    }

    # Blocked keywords (from SOP-SUP-001)
    BLOCKED_KEYWORDS = [
        "cancel",
        "refund",
        "lawsuit",
        "angry",
        "broken",
        "outage",
        "downtime",
        "fraud",
        "security",
        "data loss",
        "legal",
    ]

    def check(self, context: AutoReplyContext) -> AutoReplyResult:
        """Perform auto-reply eligibility check per SOP-SUP-001."""
        reasons = []
        risk_details = {}

        # Step 1: Check for blocked keywords
        has_blocked, found_keywords = customer_risk_service.has_blocked_keywords(
            context.ticket_text
        )
        if has_blocked:
            reasons.append(f"Blocked keywords found: {', '.join(found_keywords)}")
            risk_details["blocked_keywords"] = found_keywords

        # Step 2: Check customer risk
        business_score, business_details = customer_risk_service.calculate_business_risk(
            tier=context.customer_tier,
            mrr_contribution_pct=context.customer_mrr,  # Simplified
            is_enterprise=context.is_enterprise,
            is_contract=context.is_contract,
            is_at_risk=context.is_at_risk,
            is_churn_watch=context.is_churn_watch,
        )
        risk_details["business"] = business_details

        if business_score >= self.LOW_RISK_THRESHOLD:
            reasons.append(
                f"Business risk score {business_score:.2f} >= {self.LOW_RISK_THRESHOLD}"
            )

        # Step 3: Check sentiment
        sentiment_score, sentiment_details = customer_risk_service.calculate_sentiment_risk(
            sentiment_score=context.sentiment_score,
            has_blocked_keywords=has_blocked,
            is_escalated=context.is_escalated,
            urgency_indicators=context.urgency_indicators,
        )
        risk_details["sentiment"] = sentiment_details

        if context.sentiment_score < self.SENTIMENT_THRESHOLD:
            reasons.append(
                f"Sentiment {context.sentiment_score:.2f} < {self.SENTIMENT_THRESHOLD}"
            )

        # Step 4: Check intent
        if context.intent_category not in self.KNOWN_SAFE_INTENTS:
            reasons.append(
                f"Intent '{context.intent_category}' not in known safe intents"
            )

        # Step 5: Check escalation history
        if context.escalation_count_30d > self.ESCALATION_LIMIT:
            reasons.append(
                f"Escalation in last 30 days: {context.escalation_count_30d}"
            )

        # Step 6: Check confidence
        if context.confidence_score < self.CONFIDENCE_THRESHOLD:
            reasons.append(
                f"Confidence {context.confidence_score:.2f} < {self.CONFIDENCE_THRESHOLD}"
            )

        # Determine eligibility
        eligible = len(reasons) == 0

        # Determine confidence level
        if context.confidence_score >= 0.9 and context.sentiment_score >= 0.6:
            confidence_level = "high"
        elif context.confidence_score >= 0.7 and context.sentiment_score >= 0.3:
            confidence_level = "medium"
        else:
            confidence_level = "low"

        # Generate reason
        reason = None if eligible else "; ".join(reasons)

        logger.info(
            "auto_reply_check_completed",
            eligible=eligible,
            reason=reason,
            confidence=confidence_level,
            intent=context.intent_category,
        )

        return AutoReplyResult(
            eligible=eligible,
            reason=reason,
            risk_assessment=risk_details,
            confidence_level=confidence_level,
        )

    def generate_reply_template(
        self,
        context: AutoReplyContext,
        known_issue_template: Optional[str] = None,
    ) -> str:
        """Generate auto-reply template."""
        if known_issue_template:
            return known_issue_template

        # Default template based on intent
        intent_templates = {
            "password_reset": (
                "Hi there,\n\n"
                "To reset your password, please visit our password reset page at "
                "https://yourapp.com/reset-password and enter your email address.\n\n"
                "If you continue to have issues, reply to this email and we'll help you further.\n\n"
                "Best regards,\nThe Support Team"
            ),
            "how_to": (
                "Hi there,\n\n"
                "Thanks for reaching out! Here's how to accomplish what you're looking for:\n\n"
                "[Add specific instructions here based on the FAQ]\n\n"
                "Let us know if you have any other questions!\n\n"
                "Best regards,\nThe Support Team"
            ),
            "billing_receipt": (
                "Hi there,\n\n"
                "I've attached your billing receipt for this period. "
                "If you have any questions about the charges, please let me know.\n\n"
                "Best regards,\nThe Support Team"
            ),
            "general": (
                "Hi there,\n\n"
                "Thanks for contacting us! I've received your message and "
                "will get back to you shortly.\n\n"
                "Best regards,\nThe Support Team"
            ),
        }

        return intent_templates.get(
            context.intent_category,
            intent_templates["general"],
        )


# Singleton instance
auto_reply_checker = AutoReplyChecker()


async def check_auto_reply_eligibility(
    customer_tier: str,
    customer_mrr: float,
    sentiment_score: float,
    intent_category: str,
    confidence_score: float,
    ticket_text: str,
    escalation_count_30d: int = 0,
    is_escalated: bool = False,
    urgency_indicators: list[str] = None,
) -> AutoReplyResult:
    """Convenience function for auto-reply check."""
    context = AutoReplyContext(
        customer_tier=customer_tier,
        customer_mrr=customer_mrr,
        sentiment_score=sentiment_score,
        intent_category=intent_category,
        confidence_score=confidence_score,
        ticket_text=ticket_text,
        escalation_count_30d=escalation_count_30d,
        is_escalated=is_escalated,
        urgency_indicators=urgency_indicators or [],
    )
    return auto_reply_checker.check(context)
