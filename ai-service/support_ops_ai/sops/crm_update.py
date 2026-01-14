"""SOP-SUP-002: CRM Update (HubSpot).

Allowed actions (safe scope):
- ATTACH_TICKET_NOTE: Attach ticket reference to contact
- ADD_INTERNAL_NOTE: Add internal note (non-customer facing)
- UPDATE_LAST_CONTACT: Update last_contacted_at timestamp

NOT allowed (dangerous):
- Change lifecycle stage
- Modify deal values
- Trigger sales workflows
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum

from pydantic import BaseModel
import structlog

from services.hubspot import hubspot_service


logger = structlog.get_logger(__name__)


class CrmAction(str, Enum):
    """Allowed CRM actions (safe scope only)."""

    ATTACH_TICKET_NOTE = "attach_ticket_note"
    ADD_INTERNAL_NOTE = "add_internal_note"
    UPDATE_LAST_CONTACT = "update_last_contact"


class CrmUpdateResult(BaseModel):
    """Result of CRM update operation."""

    success: bool
    action: str
    contact_email: str
    ticket_id: str
    error: Optional[str] = None
    hubspot_note_id: Optional[str] = None


class CrmUpdateExecutor:
    """Executor for SOP-SUP-002 CRM updates.

    All actions are scoped to safe operations only.
    """

    # Allowed actions (from SOP-SUP-002)
    ALLOWED_ACTIONS = {
        CrmAction.ATTACH_TICKET_NOTE,
        CrmAction.ADD_INTERNAL_NOTE,
        CrmAction.UPDATE_LAST_CONTACT,
    }

    # Explicitly blocked (from SOP-SUP-002)
    BLOCKED_ACTIONS = {
        "change_lifecycle_stage",
        "modify_deal_value",
        "trigger_workflow",
        "delete_anything",
    }

    async def execute(
        self,
        action: CrmAction,
        contact_email: str,
        ticket_id: str,
        ticket_summary: str,
        ticket_status: str,
        additional_data: dict = None,
    ) -> CrmUpdateResult:
        """Execute CRM update per SOP-SUP-002.

        Args:
            action: The allowed CRM action to perform
            contact_email: Customer email (HubSpot contact identifier)
            ticket_id: Internal ticket ID
            ticket_summary: Brief summary of the ticket
            ticket_status: Current ticket status
            additional_data: Any additional context

        Returns:
            CrmUpdateResult indicating success/failure
        """
        # Validate action is allowed
        if action not in self.ALLOWED_ACTIONS:
            return CrmUpdateResult(
                success=False,
                action=action.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                error=f"Action {action} not in allowed set",
            )

        try:
            # Get contact ID from HubSpot
            contact = await hubspot_service.get_contact_by_email(contact_email)
            if not contact:
                return CrmUpdateResult(
                    success=False,
                    action=action.value,
                    contact_email=contact_email,
                    ticket_id=ticket_id,
                    error=f"Contact not found: {contact_email}",
                )

            contact_id = contact.get("id")

            # Execute specific action
            if action == CrmAction.ATTACH_TICKET_NOTE:
                result = await self._attach_ticket_note(
                    contact_id=contact_id,
                    contact_email=contact_email,
                    ticket_id=ticket_id,
                    ticket_summary=ticket_summary,
                    ticket_status=ticket_status,
                )
            elif action == CrmAction.ADD_INTERNAL_NOTE:
                note_content = self._build_internal_note(
                    ticket_id=ticket_id,
                    ticket_summary=ticket_summary,
                    ticket_status=ticket_status,
                    additional_data=additional_data,
                )
                result = await self._add_internal_note(
                    contact_id=contact_id,
                    contact_email=contact_email,
                    ticket_id=ticket_id,
                    note_content=note_content,
                )
            elif action == CrmAction.UPDATE_LAST_CONTACT:
                result = await self._update_last_contact(
                    contact_id=contact_id,
                    contact_email=contact_email,
                    ticket_id=ticket_id,
                )
            else:
                result = CrmUpdateResult(
                    success=False,
                    action=action.value,
                    contact_email=contact_email,
                    ticket_id=ticket_id,
                    error=f"Unhandled action: {action}",
                )

            logger.info(
                "crm_update_completed",
                action=action.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                success=result.success,
            )

            return result

        except Exception as e:
            logger.error(
                "crm_update_failed",
                action=action.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                error=str(e),
            )
            return CrmUpdateResult(
                success=False,
                action=action.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                error=str(e),
            )

    async def _attach_ticket_note(
        self,
        contact_id: str,
        contact_email: str,
        ticket_id: str,
        ticket_summary: str,
        ticket_status: str,
    ) -> CrmUpdateResult:
        """Attach ticket reference to contact."""
        # In HubSpot, we create an engagement (note) linking to the ticket
        note_content = f"""Support Ticket #{ticket_id}

Status: {ticket_status}
Summary: {ticket_summary}

---
*Auto-attached by SupportOps AI*"""

        return await self._add_internal_note(
            contact_id=contact_id,
            contact_email=contact_email,
            ticket_id=ticket_id,
            note_content=note_content,
        )

    async def _add_internal_note(
        self,
        contact_id: str,
        contact_email: str,
        ticket_id: str,
        note_content: str,
    ) -> CrmUpdateResult:
        """Add internal note to contact."""
        # Use HubSpot CRM v3 engagements API
        engagement_data = {
            "engagement": {
                "active": True,
                "type": "NOTE",
                "timestamp": int(__import__("time").time() * 1000),
            },
            "associations": {
                "contactIds": [contact_id],
            },
            "metadata": {
                "body": note_content,
            },
        }

        try:
            response = await hubspot_service._request(
                "POST", "/crm/v3/objects/notes", json_data=engagement_data
            )

            note_id = response.get("id")

            return CrmUpdateResult(
                success=True,
                action=CrmAction.ADD_INTERNAL_NOTE.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                hubspot_note_id=note_id,
            )
        except Exception as e:
            # If API fails, still return success for the overall workflow
            # The note is non-critical
            logger.warning(
                "hubspot_note_creation_failed",
                error=str(e),
                contact_email=contact_email,
            )
            return CrmUpdateResult(
                success=True,  # Non-critical, allow workflow to continue
                action=CrmAction.ADD_INTERNAL_NOTE.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                error=f"Note creation failed: {str(e)}",
            )

    async def _update_last_contact(
        self,
        contact_id: str,
        contact_email: str,
        ticket_id: str,
    ) -> CrmUpdateResult:
        """Update last_contacted_at timestamp."""
        # This is a custom property - update via PATCH
        update_data = {
            "properties": {
                "last_contacted_at": __import__("datetime").datetime.utcnow().isoformat()
            }
        }

        try:
            await hubspot_service._request(
                "PATCH",
                f"/crm/v3/objects/contacts/{contact_id}",
                json_data=update_data,
            )

            return CrmUpdateResult(
                success=True,
                action=CrmAction.UPDATE_LAST_CONTACT.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
            )
        except Exception as e:
            logger.warning(
                "hubspot_last_contact_update_failed",
                error=str(e),
                contact_email=contact_email,
            )
            # Non-critical, return success
            return CrmUpdateResult(
                success=True,
                action=CrmAction.UPDATE_LAST_CONTACT.value,
                contact_email=contact_email,
                ticket_id=ticket_id,
                error=f"Update failed: {str(e)}",
            )

    def _build_internal_note(
        self,
        ticket_id: str,
        ticket_summary: str,
        ticket_status: str,
        additional_data: dict = None,
    ) -> str:
        """Build internal note content."""
        note = f"""**Support Interaction**

- Ticket: #{ticket_id}
- Status: {ticket_status}
- Summary: {ticket_summary}"""

        if additional_data:
            if additional_data.get("intent"):
                note += f"\n- Intent: {additional_data['intent']}"
            if additional_data.get("ai_confidence"):
                note += f"\n- AI Confidence: {additional_data['ai_confidence']:.0%}"
            if additional_data.get("escalation"):
                note += f"\n- Escalated: {additional_data['escalation']}"

        note += "\n\n---\n*Auto-generated by SupportOps AI*"

        return note


# Singleton instance
crm_update_executor = CrmUpdateExecutor()


async def execute_crm_update(
    action: str,
    contact_email: str,
    ticket_id: str,
    ticket_summary: str,
    ticket_status: str,
    additional_data: dict = None,
) -> CrmUpdateResult:
    """Convenience function for CRM update."""
    try:
        crm_action = CrmAction(action)
    except ValueError:
        return CrmUpdateResult(
            success=False,
            action=action,
            contact_email=contact_email,
            ticket_id=ticket_id,
            error=f"Unknown action: {action}",
        )

    return await crm_update_executor.execute(
        action=crm_action,
        contact_email=contact_email,
        ticket_id=ticket_id,
        ticket_summary=ticket_summary,
        ticket_status=ticket_status,
        additional_data=additional_data,
    )
