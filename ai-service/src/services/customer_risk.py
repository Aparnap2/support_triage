"""Customer risk profile service.

Combines HubSpot data with local ticket history to calculate:
- Business risk score
- Sentiment risk score
- Operational risk score
- Composite risk score
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum

from pydantic import BaseModel


class RiskLevel(str, Enum):
    """Risk classification levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class BusinessRiskFactors:
    """Components of business risk."""

    tier: str  # free, standard, enterprise, contract
    mrr_contribution_pct: float  # % of total MRR (0-100)
    is_enterprise: bool
    is_contract: bool
    is_at_risk: bool
    is_churn_watch: bool


@dataclass
class SentimentRiskFactors:
    """Components of sentiment risk."""

    sentiment_score: float  # -1 to 1
    has_blocked_keywords: bool
    is_escalated: bool
    urgency_indicators: list[str]


@dataclass
class OperationalRiskFactors:
    """Components of operational risk."""

    intent_category: str
    no_known_resolution: bool
    similar_issue_failure_rate: float  # 0-1
    repeat_count: int
    escalation_count_30d: int
    confidence_score: float


@dataclass
class RiskAssessment:
    """Complete risk assessment per SOP-SUP-001."""

    # Scores (0-1, higher = riskier)
    business_risk_score: float
    sentiment_risk_score: float
    operational_risk_score: float
    composite_score: float

    # Classification
    is_low_risk: bool
    risk_level: RiskLevel
    auto_reply_eligible: bool

    # Details for audit
    business_details: dict
    sentiment_details: dict
    operational_details: dict

    # Recommendations
    escalation_required: bool
    escalation_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "business_risk": self.business_risk_score,
            "sentiment_risk": self.sentiment_risk_score,
            "operational_risk": self.operational_risk_score,
            "composite_score": self.composite_score,
            "is_low_risk": self.is_low_risk,
            "risk_level": self.risk_level.value,
            "auto_reply_eligible": self.auto_reply_eligible,
            "escalation_required": self.escalation_required,
            "escalation_reason": self.escalation_reason,
            "business_details": self.business_details,
            "sentiment_details": self.sentiment_details,
            "operational_details": self.operational_details,
        }


# Blocked keywords (auto-reply NOT allowed)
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

# Known safe intents for auto-reply
KNOWN_SAFE_INTENTS = {
    "password_reset",
    "how_to",
    "faq",
    "billing_receipt",
    "webhook_info",
    "feature_inquiry",
    "status_check",
    "account_update",
}


class CustomerRiskService:
    """Service for calculating customer risk scores."""

    # Weights for composite score (SOP-SUP-001)
    BUSINESS_WEIGHT = 0.30
    SENTIMENT_WEIGHT = 0.40
    OPERATIONAL_WEIGHT = 0.30

    # Thresholds
    LOW_RISK_THRESHOLD = 0.3
    AUTO_REPLY_CONFIDENCE_THRESHOLD = 0.8
    SENTIMENT_AUTO_REPLY_THRESHOLD = 0.4

    def calculate_business_risk(
        self, tier: str, mrr_contribution_pct: float, is_enterprise: bool = False, is_contract: bool = False, is_at_risk: bool = False, is_churn_watch: bool = False
    ) -> tuple[float, dict]:
        """Calculate business risk score (0-1).

        Business risk is higher for:
        - Enterprise/contract customers (more revenue at stake)
        - Higher MRR contribution
        - At-risk or churn-watch status
        """
        score = 0.0
        details = {
            "tier": tier,
            "mrr_contribution_pct": mrr_contribution_pct,
            "is_enterprise": is_enterprise,
            "is_contract": is_contract,
            "is_at_risk": is_at_risk,
            "is_churn_watch": is_churn_watch,
        }

        # Base score by tier
        tier_scores = {
            "free": 0.1,
            "standard": 0.3,
            "enterprise": 0.7,
            "contract": 0.8,
        }
        score += tier_scores.get(tier.lower(), 0.3)

        # MRR contribution (cap at 2% threshold from spec)
        if mrr_contribution_pct >= 5:
            score += 0.2
        elif mrr_contribution_pct >= 2:
            score += 0.1

        # Risk flags
        if is_at_risk:
            score += 0.3
            details["reason"] = "Customer flagged as at-risk"
        if is_churn_watch:
            score += 0.2
            details["reason"] = "Customer on churn watch"

        # Cap at 1.0
        score = min(1.0, score)

        return score, details

    def calculate_sentiment_risk(
        self,
        sentiment_score: float,
        has_blocked_keywords: bool = False,
        is_escalated: bool = False,
        urgency_indicators: Optional[list[str]] = None,
    ) -> tuple[float, dict]:
        """Calculate sentiment risk score (0-1).

        Sentiment risk is higher for:
        - Negative sentiment (< 0)
        - Blocked keywords present
        - Escalated tickets
        - Many urgency indicators
        """
        score = 0.0
        details = {
            "raw_sentiment": sentiment_score,
            "has_blocked_keywords": has_blocked_keywords,
            "is_escalated": is_escalated,
            "urgency_indicators": urgency_indicators or [],
        }

        # Invert sentiment: positive sentiment = low risk
        # sentiment_score is -1 to 1, convert to 0-1 risk
        # -1 (negative) -> 0.7 risk
        # 0 (neutral) -> 0.3 risk
        # 1 (positive) -> 0.0 risk
        sentiment_risk = (1 - sentiment_score) / 2
        score += sentiment_risk * 0.5  # Base weight

        # Blocked keywords
        if has_blocked_keywords:
            score += 0.4
            details["blocked_reason"] = "Contains blocked keywords"

        # Escalation
        if is_escalated:
            score += 0.3
            details["escalation_reason"] = "Ticket is escalated"

        # Urgency indicators
        if urgency_indicators:
            urgency_count = len(urgent_indicators := urgency_indicators)
            score += min(0.2, urgency_count * 0.05)
            details["urgency_count"] = urgency_count

        # Cap at 1.0
        score = min(1.0, score)

        return score, details

    def calculate_operational_risk(
        self,
        intent_category: str,
        confidence_score: float,
        no_known_resolution: bool = False,
        similar_issue_failure_rate: float = 0.0,
        repeat_count: int = 1,
        escalation_count_30d: int = 0,
    ) -> tuple[float, dict]:
        """Calculate operational risk score (0-1).

        Operational risk is higher for:
        - Unknown intent categories
        - Low confidence in analysis
        - No known resolution path
        - High failure rate on similar issues
        - Repeat tickets
        - Recent escalations
        """
        score = 0.0
        details = {
            "intent_category": intent_category,
            "confidence_score": confidence_score,
            "has_known_resolution": not no_known_resolution,
            "similar_issue_failure_rate": similar_issue_failure_rate,
            "repeat_count": repeat_count,
            "escalation_count_30d": escalation_count_30d,
        }

        # Unknown intent
        if intent_category not in KNOWN_SAFE_INTENTS:
            score += 0.3
            details["reason"] = f"Intent '{intent_category}' not in known safe intents"

        # Low confidence
        if confidence_score < 0.7:
            score += 0.2
            details["low_confidence"] = True

        # No known resolution
        if no_known_resolution:
            score += 0.2
            details["no_resolution_path"] = True

        # Similar issue failure rate
        if similar_issue_failure_rate > 0.2:
            score += 0.2
            details["high_failure_rate"] = True

        # Repeat count
        if repeat_count > 1:
            score += min(0.1, (repeat_count - 1) * 0.05)
            details["is_repeat"] = True

        # Recent escalations
        if escalation_count_30d > 0:
            score += min(0.2, escalation_count_30d * 0.05)
            details["has_recent_escalation"] = True

        # Cap at 1.0
        score = min(1.0, score)

        return score, details

    def check_auto_reply_eligibility(
        self,
        composite_risk_score: float,
        sentiment_score: float,
        intent_category: str,
        confidence_score: float,
        escalation_count_30d: int,
    ) -> tuple[bool, Optional[str]]:
        """Check auto-reply eligibility per SOP-SUP-001.

        IF
          customer_risk_score < 0.3
        AND sentiment_score >= 0.4
        AND issue_intent IN known_safe_intents
        AND no_escalation_last_30_days
        AND confidence_score >= 0.8
        THEN
          auto_reply()
        ELSE
          route_to_HITL()
        """
        reasons = []

        if composite_risk_score >= self.LOW_RISK_THRESHOLD:
            reasons.append(f"Composite risk {composite_risk_score:.2f} >= {self.LOW_RISK_THRESHOLD}")

        if sentiment_score < self.SENTIMENT_AUTO_REPLY_THRESHOLD:
            reasons.append(f"Sentiment {sentiment_score:.2f} < {self.SENTIMENT_AUTO_REPLY_THRESHOLD}")

        if intent_category not in KNOWN_SAFE_INTENTS:
            reasons.append(f"Intent '{intent_category}' not in known safe intents")

        if escalation_count_30d > 0:
            reasons.append(f"Escalation in last 30 days: {escalation_count_30d}")

        if confidence_score < self.AUTO_REPLY_CONFIDENCE_THRESHOLD:
            reasons.append(f"Confidence {confidence_score:.2f} < {self.AUTO_REPLY_CONFIDENCE_THRESHOLD}")

        if reasons:
            return False, "; ".join(reasons)

        return True, None

    def calculate_full_assessment(
        self,
        business_factors: BusinessRiskFactors,
        sentiment_factors: SentimentRiskFactors,
        operational_factors: OperationalRiskFactors,
    ) -> RiskAssessment:
        """Calculate complete risk assessment."""
        # Calculate individual scores
        business_score, business_details = self.calculate_business_risk(
            tier=business_factors.tier,
            mrr_contribution_pct=business_factors.mrr_contribution_pct,
            is_enterprise=business_factors.is_enterprise,
            is_contract=business_factors.is_contract,
            is_at_risk=business_factors.is_at_risk,
            is_churn_watch=business_factors.is_churn_watch,
        )

        sentiment_score, sentiment_details = self.calculate_sentiment_risk(
            sentiment_score=sentiment_factors.sentiment_score,
            has_blocked_keywords=sentiment_factors.has_blocked_keywords,
            is_escalated=sentiment_factors.is_escalated,
            urgency_indicators=sentiment_factors.urgency_indicators,
        )

        operational_score, operational_details = self.calculate_operational_risk(
            intent_category=operational_factors.intent_category,
            confidence_score=operational_factors.confidence_score,
            no_known_resolution=operational_factors.no_known_resolution,
            similar_issue_failure_rate=operational_factors.similar_issue_failure_rate,
            repeat_count=operational_factors.repeat_count,
            escalation_count_30d=operational_factors.escalation_count_30d,
        )

        # Composite score
        composite = (
            self.BUSINESS_WEIGHT * business_score
            + self.SENTIMENT_WEIGHT * sentiment_score
            + self.OPERATIONAL_WEIGHT * operational_score
        )

        # Auto-reply eligibility
        auto_reply_eligible, auto_reply_reason = self.check_auto_reply_eligibility(
            composite_risk_score=composite,
            sentiment_score=sentiment_factors.sentiment_score,
            intent_category=operational_factors.intent_category,
            confidence_score=operational_factors.confidence_score,
            escalation_count_30d=operational_factors.escalation_count_30d,
        )

        # Risk level
        if composite < 0.3:
            risk_level = RiskLevel.LOW
        elif composite < 0.5:
            risk_level = RiskLevel.MEDIUM
        elif composite < 0.7:
            risk_level = RiskLevel.HIGH
        else:
            risk_level = RiskLevel.CRITICAL

        # Escalation check
        escalation_required = (
            composite >= 0.7
            or sentiment_factors.has_blocked_keywords
            or operational_factors.repeat_count >= 5
        )

        escalation_reason = None
        if composite >= 0.7:
            escalation_reason = "Composite risk score >= 0.7"
        elif sentiment_factors.has_blocked_keywords:
            escalation_reason = "Blocked keywords detected"
        elif operational_factors.repeat_count >= 5:
            escalation_reason = f"Repeat count: {operational_factors.repeat_count}"

        return RiskAssessment(
            business_risk_score=business_score,
            sentiment_risk_score=sentiment_score,
            operational_risk_score=operational_score,
            composite_score=composite,
            is_low_risk=composite < self.LOW_RISK_THRESHOLD,
            risk_level=risk_level,
            auto_reply_eligible=auto_reply_eligible,
            business_details=business_details,
            sentiment_details=sentiment_details,
            operational_details=operational_details,
            escalation_required=escalation_required,
            escalation_reason=escalation_reason,
        )

    def has_blocked_keywords(self, text: str) -> tuple[bool, list[str]]:
        """Check if text contains blocked keywords."""
        text_lower = text.lower()
        found = [kw for kw in BLOCKED_KEYWORDS if kw in text_lower]
        return len(found) > 0, found


# Singleton instance
customer_risk_service = CustomerRiskService()
