# Services
from support_ops_ai.services.freshdesk import FreshdeskService, freshdesk_service
from support_ops_ai.services.hubspot import HubSpotService, hubspot_service, get_customer_by_email, CustomerData
from support_ops_ai.services.customer_risk import (
    CustomerRiskService,
    customer_risk_service,
    RiskAssessment,
    BusinessRiskFactors,
    SentimentRiskFactors,
    OperationalRiskFactors,
)
from support_ops_ai.services.knowledge_graph import (
    KnowledgeGraphService,
    knowledge_graph_service,
    SimilarTicket,
    KnownIssue,
)
from support_ops_ai.services.bug_creator import (
    BugCreatorService,
    bug_creator_service,
    BugTicketData,
    BugTicketResult,
    BugIntegration,
)
from support_ops_ai.services.outcome_tracker import (
    OutcomeTracker,
    outcome_tracker,
    FeedbackRecord,
    FeedbackAction,
)

__all__ = [
    # Freshdesk
    "FreshdeskService",
    "freshdesk_service",
    # HubSpot
    "HubSpotService",
    "hubspot_service",
    "get_customer_by_email",
    "CustomerData",
    # Customer Risk
    "CustomerRiskService",
    "customer_risk_service",
    "RiskAssessment",
    "BusinessRiskFactors",
    "SentimentRiskFactors",
    "OperationalRiskFactors",
    # Knowledge Graph
    "KnowledgeGraphService",
    "knowledge_graph_service",
    "SimilarTicket",
    "KnownIssue",
    # Bug Creator
    "BugCreatorService",
    "bug_creator_service",
    "BugTicketData",
    "BugTicketResult",
    "BugIntegration",
    # Outcome Tracker
    "OutcomeTracker",
    "outcome_tracker",
    "FeedbackRecord",
    "FeedbackAction",
]
