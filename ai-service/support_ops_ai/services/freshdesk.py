"""Freshdesk API integration service."""

import httpx
import base64
from typing import Optional, List, Dict, Any
from datetime import datetime

from support_ops_ai.config import settings, get_freshdesk_url
from support_ops_ai.models.ticket import (
    RawTicketInput,
    NormalizedTicket,
    TicketSource,
    TicketStatus,
    TicketPriority,
)


class FreshdeskService:
    """Service for interacting with Freshdesk API."""

    def __init__(self) -> None:
        """Initialize Freshdesk service with credentials."""
        self.base_url = get_freshdesk_url()
        self.api_key = settings.freshdesk_api_key
        self.timeout = 30.0

    def _get_auth_headers(self) -> Dict[str, str]:
        """Get authorization headers for API requests."""
        if not self.api_key:
            raise ValueError("Freshdesk API key not configured")

        # Freshdesk uses API key as password with "X" as username
        auth = f"{self.api_key}:X"
        encoded = base64.b64encode(auth.encode()).decode()

        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Make HTTP request to Freshdesk API."""
        url = f"{self.base_url}{endpoint}"
        headers = self._get_auth_headers()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if method.upper() == "GET":
                response = await client.get(url, headers=headers)
            elif method.upper() == "POST":
                response = await client.post(url, json=data, headers=headers)
            elif method.upper() == "PUT":
                response = await client.put(url, json=data, headers=headers)
            elif method.upper() == "DELETE":
                response = await client.delete(url, headers=headers)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            response.raise_for_status()
            return response.json()

    # ============================================
    # TICKET OPERATIONS
    # ============================================

    async def get_ticket(self, ticket_id: int) -> Dict[str, Any]:
        """Fetch a ticket by ID."""
        return await self._request("GET", f"/tickets/{ticket_id}")

    async def list_tickets(
        self,
        status: Optional[List[int]] = None,
        priority: Optional[List[int]] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List tickets with optional filters."""
        params: Dict[str, Any] = {}
        if status:
            params["status"] = ",".join(map(str, status))
        if priority:
            params["priority"] = ",".join(map(str, priority))
        params["page_size"] = min(limit, 100)

        # Build query string
        query = "&".join(f"{k}={v}" for k, v in params.items())
        result = await self._request("GET", f"/tickets?{query}")
        # The list endpoint returns a list directly
        return result if isinstance(result, list) else []

    async def create_ticket(
        self,
        subject: str,
        description: str,
        email: str,
        priority: int = 2,
        status: int = 2,
        tags: Optional[List[str]] = None,
        custom_fields: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new ticket."""
        data = {
            "subject": subject,
            "description": description,
            "email": email,
            "priority": priority,
            "status": status,
        }
        if tags:
            data["tags"] = tags
        if custom_fields:
            data["custom_fields"] = custom_fields

        return await self._request("POST", "/tickets", data)

    async def update_ticket(
        self,
        ticket_id: int,
        priority: Optional[int] = None,
        status: Optional[int] = None,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Update ticket priority/status/tags."""
        data: Dict[str, Any] = {}
        if priority is not None:
            data["priority"] = priority
        if status is not None:
            data["status"] = status
        if tags:
            data["tags"] = tags

        return await self._request("PUT", f"/tickets/{ticket_id}", data)

    # ============================================
    # REPLY OPERATIONS
    # ============================================

    async def add_reply(
        self,
        ticket_id: int,
        body: str,
        is_private: bool = False,
    ) -> Dict[str, Any]:
        """Add a reply to a ticket."""
        data = {
            "body": body,
            "private": is_private,
        }
        return await self._request("POST", f"/tickets/{ticket_id}/reply", data)

    async def add_note(
        self,
        ticket_id: int,
        body: str,
    ) -> Dict[str, Any]:
        """Add a private note to a ticket."""
        data = {"body": body}
        return await self._request("POST", f"/tickets/{ticket_id}/note", data)

    # ============================================
    # CONVERSATION / TIME ENTRIES
    # ============================================

    async def get_conversations(self, ticket_id: int) -> List[Dict[str, Any]]:
        """Get all conversations for a ticket."""
        result = await self._request("GET", f"/tickets/{ticket_id}/conversations")
        return result if isinstance(result, list) else []

    # ============================================
    # CONTACTS
    # ============================================

    async def get_contact(self, contact_id: int) -> Dict[str, Any]:
        """Get contact details."""
        return await self._request("GET", f"/contacts/{contact_id}")

    async def search_contacts(self, email: str) -> List[Dict[str, Any]]:
        """Search contacts by email."""
        result = await self._request("GET", f"/contacts?email={email}")
        return result if isinstance(result, list) else []

    # ============================================
    # WEBHOOK HANDLING
    # ============================================

    @staticmethod
    def parse_webhook_payload(payload: Dict[str, Any]) -> RawTicketInput:
        """Parse Freshdesk webhook payload into RawTicketInput."""
        ticket = payload.get("ticket", {})

        # Determine source
        source_map = {
            1: TicketSource.EMAIL,
            2: TicketSource.WEB_FORM,
            3: TicketSource.CHAT,
            7: TicketSource.API,
        }
        source = source_map.get(ticket.get("source"), TicketSource.FRESHDESK)

        return RawTicketInput(
            source=source,
            external_id=str(ticket.get("id")),
            customer_email=ticket.get("email", ""),
            customer_name=ticket.get("name"),
            subject=ticket.get("subject", ""),
            body=ticket.get("description_text", ""),
            body_html=ticket.get("description"),
            timestamp=datetime.fromisoformat(ticket.get("created_at").replace("Z", "+00:00"))
            if ticket.get("created_at")
            else None,
            channel_data={"freshdesk_ticket_id": ticket.get("id")},
        )


# ============================================
# CONVERSION HELPERS
# ============================================

def freshdesk_priority_to_internal(freshdesk_priority: int) -> TicketPriority:
    """Convert Freshdesk priority to internal priority."""
    priority_map = {
        1: TicketPriority.LOW,
        2: TicketPriority.MEDIUM,
        3: TicketPriority.HIGH,
        4: TicketPriority.URGENT,
    }
    return priority_map.get(freshdesk_priority, TicketPriority.MEDIUM)


def internal_priority_to_freshdesk(priority: TicketPriority) -> int:
    """Convert internal priority to Freshdesk priority."""
    priority_map = {
        TicketPriority.LOW: 1,
        TicketPriority.MEDIUM: 2,
        TicketPriority.HIGH: 3,
        TicketPriority.URGENT: 4,
    }
    return priority_map.get(priority, 2)


def freshdesk_status_to_internal(freshdesk_status: int) -> TicketStatus:
    """Convert Freshdesk status to internal status."""
    status_map = {
        2: TicketStatus.OPEN,
        3: TicketStatus.PENDING,
        4: TicketStatus.RESOLVED,
        5: TicketStatus.CLOSED,
    }
    return status_map.get(freshdesk_status, TicketStatus.NEW)


def internal_status_to_freshdesk(status: TicketStatus) -> int:
    """Convert internal status to Freshdesk status."""
    status_map = {
        TicketStatus.NEW: 2,
        TicketStatus.OPEN: 2,
        TicketStatus.PENDING: 3,
        TicketStatus.RESOLVED: 4,
        TicketStatus.CLOSED: 5,
    }
    return status_map.get(status, 2)


# Singleton instance
freshdesk_service = FreshdeskService()
