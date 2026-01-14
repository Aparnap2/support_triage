"""HubSpot CRM integration service for customer data.

Provides:
- Contact lookup with MRR and lifecycle stage
- Company data for enterprise detection
- Deal history for customer value scoring
"""

from typing import Optional
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

import httpx
from pydantic import BaseModel

from support_ops_ai.config import settings


class Tier(str, Enum):
    """Customer tier classification."""

    FREE = "free"
    STANDARD = "standard"
    ENTERPRISE = "enterprise"
    CONTRACT = "contract"


class LifecycleStage(str, Enum):
    """HubSpot lifecycle stages relevant to support."""

    SUBSCRIBER = "subscriber"
    CUSTOMER = "customer"
    EVANGELIST = "evangelist"
    OTHER = "other"
    CHURN_THREATENING = "churn_threatening"  # Not native, derived


@dataclass
class CustomerData:
    """Customer data from HubSpot."""

    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None

    # Tier detection
    tier: Tier = Tier.FREE
    is_enterprise: bool = False
    is_contract: bool = False

    # Revenue data
    mrr: float = 0.0
    ltv: Optional[float] = None

    # Lifecycle
    lifecycle_stage: LifecycleStage = LifecycleStage.OTHER

    # Risk flags
    is_at_risk: bool = False
    is_churn_watch: bool = False

    # Support history
    total_tickets: int = 0
    open_tickets: int = 0
    escalation_count_30d: int = 0
    last_ticket_at: Optional[datetime] = None

    # Raw properties for audit
    raw_properties: dict = None

    def __post_init__(self):
        if self.raw_properties is None:
            self.raw_properties = {}


class HubSpotService:
    """Service for interacting with HubSpot CRM API."""

    def __init__(self):
        """Initialize HubSpot service."""
        self.base_url = "https://api.hubapi.com"
        self.access_token = settings.hubspot_access_token
        self.timeout = 30.0

    def _get_headers(self) -> dict[str, str]:
        """Get authorization headers."""
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[dict] = None,
        json_data: Optional[dict] = None,
    ) -> dict:
        """Make HTTP request to HubSpot API."""
        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if method.upper() == "GET":
                response = await client.get(url, headers=headers, params=params)
            elif method.upper() == "POST":
                response = await client.post(
                    url, headers=headers, params=params, json=json_data
                )
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            response.raise_for_status()
            return response.json()

    async def get_contact_by_email(self, email: str) -> Optional[dict]:
        """Get contact by email address."""
        # Use CRM v3 search endpoint
        search_data = {
            "filterGroups": [
                {
                    "filters": [
                        {"propertyName": "email", "operator": "EQ", "value": email}
                    ]
                }
            ],
            "properties": [
                "email",
                "firstname",
                "lastname",
                "lifecyclestage",
                "hs_lead_status",
                "customer_tier",  # Custom property
                "mrr",  # Custom property (if exists)
                "total_revenue",
                "num_notes",
                "createdate",
                "lastmodifieddate",
            ],
            "limit": 1,
        }

        try:
            result = await self._request("POST", "/crm/v3/objects/contacts/search", json_data=search_data)
            results = result.get("results", [])
            return results[0] if results else None
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_associated_company(self, contact_id: str) -> Optional[dict]:
        """Get company associated with a contact."""
        try:
            associations = await self._request(
                "GET",
                f"/crm/v3/objects/contacts/{contact_id}/associations/companies",
            )
            company_ids = [a["id"] for a in associations.get("results", [])]
            if not company_ids:
                return None

            # Get first company
            company_id = company_ids[0]
            company = await self._request(
                "GET",
                f"/crm/v3/objects/companies/{company_id}",
                params={
                    "properties": "name,industry,company_tier,annual_revenue,total_revenue"
                },
            )
            return company
        except (httpx.HTTPStatusError, KeyError):
            return None

    async def get_contact_notes_count(self, contact_id: str) -> int:
        """Get count of notes (tickets/interactions) for contact."""
        # Search for engagements associated with contact
        search_data = {
            "filterGroups": [
                {
                    "filters": [
                        {
                            "propertyName": "associations.contact",
                            "operator": "EQ",
                            "value": contact_id,
                        }
                    ]
                }
            ],
            "limit": 100,
        }

        try:
            result = await self._request(
                "POST", "/crm/v3/objects/notes/search", json_data=search_data
            )
            return len(result.get("results", []))
        except httpx.HTTPStatusError:
            return 0

    def parse_customer_data(self, contact: dict, company: Optional[dict] = None) -> CustomerData:
        """Parse HubSpot response into CustomerData."""
        props = contact.get("properties", {})

        # Basic info
        email = props.get("email", "")
        first_name = props.get("firstname")
        last_name = props.get("lastname")

        # Tier detection from custom properties
        tier_str = props.get("customer_tier", "").lower()
        if tier_str in ["enterprise", "business"]:
            tier = Tier.ENTERPRISE
            is_enterprise = True
        elif tier_str in ["contract", "premium"]:
            tier = Tier.CONTRACT
            is_contract = True
        elif tier_str in ["paid", "starter"]:
            tier = Tier.STANDARD
        else:
            tier = Tier.FREE

        # MRR from custom property or calculate from deal data
        mrr_str = props.get("mrr", "0")
        try:
            mrr = float(mrr_str) if mrr_str else 0.0
        except ValueError:
            mrr = 0.0

        # Lifecycle stage
        lifecycle = props.get("lifecyclestage", "other").lower()
        if lifecycle in ["customer", "subscriber"]:
            stage = LifecycleStage.CUSTOMER
        elif lifecycle in ["lead", "marketingqualifiedlead"]:
            stage = LifecycleStage.OTHER
        else:
            stage = LifecycleStage.OTHER

        # Risk flags from lead status
        lead_status = props.get("hs_lead_status", "").lower()
        is_at_risk = "churn" in lead_status or "at risk" in lead_status
        is_churn_watch = "watch" in lead_status

        # Override with company data if available
        if company:
            company_props = company.get("properties", {})
            company_tier = company_props.get("company_tier", "").lower()
            if company_tier in ["enterprise", "business"]:
                tier = Tier.ENTERPRISE
                is_enterprise = True
            elif company_tier in ["contract", "premium"]:
                tier = Tier.CONTRACT
                is_contract = True

        return CustomerData(
            email=email,
            first_name=first_name,
            last_name=last_name,
            tier=tier,
            is_enterprise=is_enterprise,
            is_contract=is_contract,
            mrr=mrr,
            lifecycle_stage=stage,
            is_at_risk=is_at_risk,
            is_churn_watch=is_churn_watch,
            raw_properties=props,
        )


# Convenience functions


async def get_customer_by_email(email: str) -> Optional[CustomerData]:
    """Get complete customer data from HubSpot by email."""
    service = HubSpotService()
    contact = await service.get_contact_by_email(email)

    if not contact:
        return None

    # Get associated company
    contact_id = contact.get("id")
    company = None
    if contact_id:
        company = await service.get_associated_company(contact_id)

    # Parse into CustomerData
    return service.parse_customer_data(contact, company)


async def check_customer_exists(email: str) -> bool:
    """Check if customer exists in HubSpot."""
    service = HubSpotService()
    contact = await service.get_contact_by_email(email)
    return contact is not None


# Singleton instance
hubspot_service = HubSpotService()
