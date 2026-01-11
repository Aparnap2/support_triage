"""Standard Operating Procedures (SOPs) for SupportOps AI.

Implements:
- SOP-SUP-001: Auto-Reply Eligibility Check
- SOP-SUP-002: CRM Update
- SOP-SUP-003: Bug Ticket Creation
"""

from .auto_reply import (
    AutoReplyChecker,
    auto_reply_checker,
    check_auto_reply_eligibility,
)
from .crm_update import (
    CrmUpdateExecutor,
    crm_update_executor,
    execute_crm_update,
)
from .bug_creation import (
    BugCreationExecutor,
    bug_creation_executor,
    check_bug_creation_criteria,
    create_bug_ticket,
)

__all__ = [
    # Auto-Reply (SOP-SUP-001)
    "AutoReplyChecker",
    "auto_reply_checker",
    "check_auto_reply_eligibility",
    # CRM Update (SOP-SUP-002)
    "CrmUpdateExecutor",
    "crm_update_executor",
    "execute_crm_update",
    # Bug Creation (SOP-SUP-003)
    "BugCreationExecutor",
    "bug_creation_executor",
    "check_bug_creation_criteria",
    "create_bug_ticket",
]
