"""SOP-SUP-003: Bug Ticket Creation.

Creates bug tickets in Linear/Jira when criteria are met:
- Issue type = bug
- Reproduction confidence >= 0.7
- Repeat count >= 3 OR severity = high
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum

from pydantic import BaseModel
import structlog

from services.bug_creator import (
    bug_creator_service,
    BugTicketData,
    BugIntegration,
)


logger = structlog.get_logger(__name__)


class BugCreationResult(BaseModel):
    """Result of bug ticket creation."""

    created: bool
    integration: str
    ticket_url: Optional[str] = None
    ticket_id: Optional[str] = None
    reason: Optional[str] = None
    error: Optional[str] = None


@dataclass
class BugCreationCriteria:
    """Criteria for bug ticket creation per SOP-SUP-003."""

    issue_type_is_bug: bool
    reproduction_confidence: float
    repeat_count: int
    severity: str  # low, medium, high, critical
    intent_category: str

    # Optional context
    linked_ticket_ids: list[str] = None
    issue_title: str = ""
    issue_description: str = ""
    impact: str = ""

    def __post_init__(self):
        if self.linked_ticket_ids is None:
            self.linked_ticket_ids = []

    def should_create(self) -> tuple[bool, Optional[str]]:
        """Check if bug ticket should be created per SOP-SUP-003.

        Returns:
            (should_create, reason)
        """
        # Criterion 1: Must be a bug
        if not self.issue_type_is_bug:
            return False, "Issue is not a bug"

        # Criterion 2: Reproduction confidence >= 0.7
        if self.reproduction_confidence < 0.7:
            return False, f"Reproduction confidence {self.reproduction_confidence:.2f} < 0.7"

        # Criterion 3: Either repeat_count >= 3 OR severity = high/critical
        if self.repeat_count < 3 and self.severity not in ("high", "critical"):
            return False, f"Repeat count {self.repeat_count} < 3 and severity {self.severity} not in (high, critical)"

        return True, None


class BugCreationExecutor:
    """Executor for SOP-SUP-003 bug ticket creation."""

    # Supported integrations
    PREFERRED_INTEGRATION = BugIntegration.LINEAR
    FALLBACK_INTEGRATION = BugIntegration.JIRA

    async def execute(
        self,
        criteria: BugCreationCriteria,
        integration: BugIntegration = None,
    ) -> BugCreationResult:
        """Execute bug ticket creation per SOP-SUP-003.

        Args:
            criteria: Bug creation criteria
            integration: Bug tracking integration to use

        Returns:
            BugCreationResult with creation status
        """
        # Check criteria
        should_create, reason = criteria.should_create()

        if not should_create:
            logger.info(
                "bug_creation_skipped",
                reason=reason,
                repeat_count=criteria.repeat_count,
                severity=criteria.severity,
            )
            return BugCreationResult(
                created=False,
                integration="",
                reason=reason,
            )

        # Use preferred integration if not specified
        if integration is None:
            integration = self.PREFERRED_INTEGRATION

        # Build bug ticket data
        bug_data = self._build_bug_ticket(criteria)

        # Create bug ticket
        result = await bug_creator_service.create_bug(integration, bug_data)

        if result.success:
            logger.info(
                "bug_ticket_created",
                integration=integration.value,
                ticket_id=result.ticket_id,
                ticket_url=result.ticket_url,
            )
            return BugCreationResult(
                created=True,
                integration=integration.value,
                ticket_url=result.ticket_url,
                ticket_id=result.ticket_id,
            )
        else:
            logger.error(
                "bug_ticket_creation_failed",
                integration=integration.value,
                error=result.error,
            )
            return BugCreationResult(
                created=False,
                integration=integration.value,
                error=result.error,
            )

    def _build_bug_ticket(self, criteria: BugCreationCriteria) -> BugTicketData:
        """Build bug ticket data per SOP-SUP-003 schema."""
        return bug_creator_service.build_bug_data(
            issue_title=criteria.issue_title or f"Bug: {criteria.intent_category}",
            issue_description=criteria.issue_description or self._default_description(criteria),
            linked_ticket_ids=criteria.linked_ticket_ids,
            severity=criteria.severity,
            impact=criteria.impact or self._infer_impact(criteria),
            intent_category=criteria.intent_category,
        )

    def _default_description(self, criteria: BugCreationCriteria) -> str:
        """Generate default bug description."""
        return f"""## Issue Summary

Support tickets indicate a potential bug related to: {criteria.intent_category}

## Details

- **Reproducibility:** {criteria.reproduction_confidence:.0%} confidence
- **Reports:** {criteria.repeat_count} similar tickets
- **Severity:** {criteria.severity}

## Next Steps

Engineering investigation required to:
1. Reproduce the issue
2. Identify root cause
3. Implement fix

---
*Auto-generated by SupportOps AI*"""

    def _infer_impact(self, criteria: BugCreationCriteria) -> str:
        """Infer impact from severity."""
        if criteria.severity == "critical":
            return "production_down"
        elif criteria.severity == "high":
            return "billing_affected"
        else:
            return "user_inconvenience"


# Singleton instance
bug_creation_executor = BugCreationExecutor()


async def check_bug_creation_criteria(
    issue_type_is_bug: bool,
    reproduction_confidence: float,
    repeat_count: int,
    severity: str,
    intent_category: str,
) -> tuple[bool, str]:
    """Convenience function to check bug creation criteria."""
    criteria = BugCreationCriteria(
        issue_type_is_bug=issue_type_is_bug,
        reproduction_confidence=reproduction_confidence,
        repeat_count=repeat_count,
        severity=severity,
        intent_category=intent_category,
    )
    should_create, reason = criteria.should_create()
    return should_create, reason or "Criteria met"


async def create_bug_ticket(
    issue_type_is_bug: bool,
    reproduction_confidence: float,
    repeat_count: int,
    severity: str,
    intent_category: str,
    issue_title: str = "",
    issue_description: str = "",
    linked_ticket_ids: list[str] = None,
    impact: str = "",
    integration: BugIntegration = None,
) -> BugCreationResult:
    """Convenience function to create a bug ticket."""
    criteria = BugCreationCriteria(
        issue_type_is_bug=issue_type_is_bug,
        reproduction_confidence=reproduction_confidence,
        repeat_count=repeat_count,
        severity=severity,
        intent_category=intent_category,
        issue_title=issue_title,
        issue_description=issue_description,
        linked_ticket_ids=linked_ticket_ids or [],
        impact=impact,
    )
    return await bug_creation_executor.execute(criteria, integration)
