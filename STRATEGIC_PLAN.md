# SupportOps AI — Strategic Refactor Plan

**Version:** 2.0
**Date:** 2026-01-11
**Status:** Draft for Review

---

## 1. Executive Summary

Refactor the existing support triage agent into **SupportOps AI** — a proactive, context-aware agent that:
- Triages tickets with semantic understanding
- Scores customer risk (business + sentiment + operational)
- Auto-replies to low-risk tickets (SOP-SUP-001)
- Creates bug tickets in Linear/Jira when threshold met (SOP-SUP-003)
- Learns from HITL feedback via outcome loop
- Uses Graphiti + Neo4j for temporal knowledge graphs
- Integrates HubSpot for customer MRR/tier data

**Key Differentiation**: Defensible, auditable, safe. Everything is scoped and blocked.

---

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        SupportOps AI v2                              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  [Email/Freshdesk/Form]                                             │
│         ↓                                                           │
│  [Ingestion Service] ───→ [HubSpot Service]                         │
│         ↓                        ↓                                  │
│  [Agent Orchestrator (LangGraph)]                                   │
│         ↓                        ↓                                  │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              Context Layer                                   │   │
│  │  ┌─────────────┐  ┌──────────────┐  ┌───────────────────┐   │   │
│  │  │ Graphiti    │  │ Redis Cache  │  │ PostgreSQL        │   │   │
│  │  │ + Neo4j     │  │ (sessions,   │  │ (tickets, users,  │   │   │
│  │  │ Temporal    │  │  rate limits)│  │  drafts, audit)   │   │   │
│  │  │ Knowledge   │  │              │  │  + pgvector       │   │   │
│  │  │ Graph       │  │              │  │                   │   │   │
│  │  └─────────────┘  └──────────────┘  └───────────────────┘   │   │
│  └─────────────────────────────────────────────────────────────┘   │
│         ↓                        ↓                                  │
│  [Execution Layer] ───→ [HITL Queue]                               │
│         ↓                                                           │
│  [Freshdesk] ←────→ [HubSpot] ←────→ [Linear/Jira]                 │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.1 Component Responsibilities

| Component | Responsibility |
|-----------|---------------|
| Ingestion | Normalize tickets from all sources |
| HubSpot Service | Fetch customer MRR, tier, lifecycle stage |
| Graphiti + Neo4j | Store temporal knowledge, similarity search |
| Redis | Session cache, rate limiting, task queue |
| PostgreSQL + pgvector | Tickets, users, drafts, embeddings |
| LangGraph Orchestrator | SOP execution, routing logic |
| Execution Layer | Safe actions: status updates, notes, tags |
| HITL Queue | Pending drafts awaiting human review |

---

## 3. Data Models

### 3.1 Core Entities (PostgreSQL + Prisma)

```prisma
// Customer Risk Profile (derived from HubSpot)
model CustomerRiskProfile {
  id              String   @id @default(cuid())
  customerEmail   String   @unique
  mrr             Float    // Monthly Recurring Revenue
  tier            Tier     // FREE, STANDARD, ENTERPRISE, CONTRACT
  lifecycleStage  String   // customer, subscriber, churn_threatening

  // Risk flags
  isAtRisk        Boolean  @default(false)
  isChurnWatch    Boolean  @default(false)
  escalationCount Int      @default(0) // Last 30 days
  lastEscalationAt DateTime?

  // Learning data
  autoReplySuccessRate Float @default(0.5)
  totalAutoReplies     Int   @default(0)

  updatedAt       DateTime @updatedAt
}

enum Tier {
  FREE
  STANDARD
  ENTERPRISE
  CONTRACT
}

// Ticket with AI Analysis
model Ticket {
  id              String   @id @default(cuid())
  externalId      String?  @unique // Freshdesk ID

  // Content
  subject         String
  description     String
  customerEmail   String

  // AI Analysis
  intent          String   // bug, billing, account, etc.
  intentConfidence Float
  sentimentScore  Float    // -1 to 1
  priorityScore   Int      // 0-100

  // Risk Assessment (SOP-SUP-001)
  businessRiskScore   Float // 0-1
  sentimentRiskScore  Float // 0-1
  operationalRiskScore Float // 0-1
  compositeRiskScore   Float // 0-1 (weighted avg)

  // Decision
  autoReplyEligible Boolean @default(false)
  requiresHITL      Boolean @default(true)
  escalationReason  String?

  // Knowledge Graph Links
  graphitiEpisodeId String? // Reference to Graphiti episode
  similarTicketIds  String[] // pgvector similarity results

  // Bug creation tracking
  bugTicketCreated  Boolean @default(false)
  bugTicketUrl      String?
  repeatCount       Int     @default(1) // Same issue count

  // ... existing fields (status, priority, etc.)
}

// Outcome Feedback (for learning loop)
model OutcomeFeedback {
  id          String   @id @default(cuid())
  draftReplyId String
  ticketId    String

  // What happened
  action      FeedbackAction // APPROVED, REJECTED, EDITED
  editedContent String?
  rejectionReason String?

  // AI analysis at time of decision
  aiConfidence    Float
  autoReplyEligible Boolean

  // Outcome (later filled by agent)
  resolutionTime  Int?    // Minutes to resolution
  customerSatScore Float? // Post-resolution survey

  createdAt   DateTime @default(now())
  reviewedBy  String?  // User ID
}

enum FeedbackAction {
  APPROVED
  REJECTED
  EDITED_AND_APPROVED
}

// Known Safe Intents (for SOP-SUP-001)
model KnownSafeIntent {
  id          String   @id @default(cuid())
  intent      String   @unique
  description String
  autoReplyCount Int   @default(0)
  successRate Float    @default(0.5) // Approved drafts / total
  isActive    Boolean  @default(true)

  // Embedding for similarity matching
  embedding   Unsupported("vector(768)")? // pgvector

  createdAt   DateTime @default(now())
  updatedAt   DateTime @updatedAt
}
```

### 3.2 Graphiti + Neo4j Schema

```python
# Entity Types in Graphiti

class CustomerEpisode(BaseModel):
    """Customer interaction history with temporal edges"""
    entity_id: str  # email
    type: str = "customer_episode"
    properties: dict = {
        "mrr": float,
        "tier": str,
        "lifecycle_stage": str,
        "total_tickets": int,
        "escalation_count_30d": int,
    }

class TicketResolution(BaseModel):
    """Resolved ticket with outcome"""
    entity_id: str  # ticket_id
    type: str = "ticket_resolution"
    properties: dict = {
        "intent": str,
        "sentiment": float,
        "auto_reply_used": bool,
        "outcome": str,  # resolved, escalated, reopened
        "resolution_time_hours": float,
        "customer_satisfaction": float,
    }

class KnownIssue(BaseModel):
    """Documented issue with auto-reply solution"""
    entity_id: str  # issue_hash
    type: str = "known_issue"
    properties: dict = {
        "intent_category": str,
        "keywords": list[str],
        "resolution_template": str,
        "success_count": int,
        "failure_count": int,
    }

# Edge Types

class CAUSES(BaseModel):
    """Ticket causes escalation"""
    from_id: str
    to_id: str
    properties: dict = {
        "reason": str,
        "sentiment_threshold": float,
    }

class SIMILAR_TO(BaseModel):
    """Similar ticket relationship"""
    from_id: str
    to_id: str
    properties: dict = {
        "similarity_score": float,
        "common_intent": str,
    }
```

---

## 4. SOP Implementations

### 4.1 SOP-SUP-001: Auto-Reply Eligibility Check

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class AutoReplyEligibility:
    customer_risk_score: float  # < 0.3 required
    sentiment_score: float      # >= 0.4 required
    issue_intent: str           # IN known_safe_intents
    no_escalation_30d: bool     # True required
    confidence_score: float     # >= 0.8 required

    def is_eligible(self) -> bool:
        return (
            self.customer_risk_score < 0.3 and
            self.sentiment_score >= 0.4 and
            self.issue_intent in KNOWN_SAFE_INTENTS and
            self.no_escalation_30d and
            self.confidence_score >= 0.8
        )

# Exact blocking keywords (auto-reply NOT allowed)
BLOCKED_KEYWORDS = [
    "cancel", "refund", "lawsuit", "angry", "broken",
    "outage", "downtime", "fraud", "security", "data loss"
]

@dataclass
class RiskAssessment:
    """Complete risk assessment per SOP-SUP-001"""
    business_risk: float      # 0-1, higher = riskier
    sentiment_risk: float     # 0-1, higher = riskier
    operational_risk: float   # 0-1, higher = riskier
    composite_score: float    # 0-1

    # Details for audit
    tier: str
    mrr_contribution_pct: float
    sentiment_raw: float
    intent_category: str
    has_blocked_keywords: bool
    escalation_count_30d: int
    similar_issue_success_rate: float

    def to_dict(self) -> dict:
        return {
            "business_risk": self.business_risk,
            "sentiment_risk": self.sentiment_risk,
            "operational_risk": self.operational_risk,
            "composite_score": self.composite_score,
            "is_low_risk": self.composite_score < 0.3,
            "auto_reply_eligible": self._check_auto_reply(),
            **self._details_dict()
        }
```

### 4.2 SOP-SUP-002: CRM Update (HubSpot)

```python
# Allowed actions only (safe scope)
ALLOWED_HUBSPOT_ACTIONS = {
    "ATTACH_TICKET_NOTE": "attach ticket reference to contact",
    "ADD_INTERNAL_NOTE": "add internal note (non-customer facing)",
    "UPDATE_LAST_CONTACT": "update last_contacted_at timestamp",
}

# Explicitly NOT allowed
BLOCKED_HUBSPOT_ACTIONS = {
    "CHANGE_LIFECYCLE_STAGE",
    "MODIFY_DEAL_VALUE",
    "TRIGGER_WORKFLOW",
    "DELETE_ANYTHING",
}

async def sop_sup_002_crm_update(
    ticket_id: str,
    contact_email: str,
    action: str,
    note_content: str
) -> dict:
    """Execute CRM update per SOP-SUP-002"""

    if action not in ALLOWED_HUBSPOT_ACTIONS:
        raise ValueError(f"Action {action} not in allowed set")

    if action == "ATTACH_TICKET_NOTE":
        # Attach ticket reference to HubSpot contact
        # GET contact, add custom property support_ticket_refs
        pass

    elif action == "ADD_INTERNAL_NOTE":
        # Add internal note (engagement note, not timeline)
        pass

    elif action == "UPDATE_LAST_CONTACT":
        # Update last_contacted_at timestamp
        pass

    return {
        "action": action,
        "contact": contact_email,
        "ticket_id": ticket_id,
        "success": True
    }
```

### 4.3 SOP-SUP-003: Bug Ticket Creation

```python
@dataclass
class BugCreationCriteria:
    """Criteria for bug ticket creation (SOP-SUP-003)"""
    issue_type_is_bug: bool
    reproduction_confidence: float  # >= 0.7 required
    repeat_count: int               # >= 3 OR severity=high
    severity: str                   # low, medium, high, critical

    def should_create_bug(self) -> bool:
        if not self.issue_type_is_bug:
            return False
        if self.reproduction_confidence < 0.7:
            return False
        return (
            self.repeat_count >= 3 or
            self.severity in ("high", "critical")
        )

BUG_TICKET_SCHEMA = {
    "title": "[Support] {issue_title}",
    "description": {
        "summary": "{customer_description}",
        "steps_to_reproduce": "{extracted_steps}",
        "expected": "{expected_behavior}",
        "actual": "{actual_behavior}",
        "impact": "{business_impact}",
        "support_context": ["Ticket #{id}"]  # Link to tickets
    },
    "labels": ["support", "bug", "auto-generated"],
    "priority": "medium"  # Escalated by support if critical
}

# Supported integrations
BUG_INTEGRATIONS = ["linear", "jira", "github_issues"]

async def create_bug_ticket(
    integration: str,
    ticket_id: str,
    issue_data: dict,
    linked_ticket_ids: list[str]
) -> dict:
    """Create bug ticket per SOP-SUP-003"""

    if integration not in BUG_INTEGRATIONS:
        raise ValueError(f"Unsupported integration: {integration}")

    payload = BUG_TICKET_SCHEMA.copy()
    payload["title"] = f"[Support] {issue_data['title']}"
    payload["description"]["support_context"] = [
        f"Ticket #{tid}" for tid in linked_ticket_ids
    ]

    # Call respective API
    if integration == "linear":
        return await create_linear_bug(payload)
    elif integration == "jira":
        return await create_jira_bug(payload)
    elif integration == "github_issues":
        return await create_github_issue(payload)
```

---

## 5. Implementation Phases

### Phase 1: Foundation (Week 1)

**Goal:** Infrastructure + HubSpot integration + Graphiti setup

| Task | Files | Dependencies |
|------|-------|--------------|
| HubSpot service | `ai-service/src/services/hubspot.py` | httpx, hubspot-api-client |
| Customer risk profile fetcher | `ai-service/src/services/customer_risk.py` | HubSpot service |
| Graphiti + Neo4j setup | `ai-service/src/services/knowledge_graph.py` | graphiti, neo4j |
| pgvector extension setup | `prisma/schema.prisma` | PostgreSQL |
| Risk assessment calculator | `ai-service/src/services/risk_assessment.py` | Pydantic |

**Deliverables:**
- `POST /api/v1/customer/{email}/risk-profile` - Get customer risk data
- `POST /api/v1/knowledge/search` - Similar tickets search via Graphiti
- Updated Prisma schema with CustomerRiskProfile

### Phase 2: Core SOPs (Week 2)

**Goal:** Implement SOP-SUP-001, -002, -003

| Task | Files | Dependencies |
|------|-------|--------------|
| Auto-reply eligibility checker | `ai-service/src/sops/auto_reply_eligibility.py` | Risk assessment, known intents |
| Bug creation service | `ai-service/src/services/bug_creator.py` | Linear/Jira API clients |
| CRM update executor | `ai-service/src/sops/crm_update.py` | HubSpot service |
| Updated LangGraph workflow | `ai-service/src/graphs/support_triage_v2.py` | All above |

**Deliverables:**
- `POST /api/v1/tickets/{id}/check-auto-reply` - SOP-SUP-001 check
- `POST /api/v1/tickets/{id}/create-bug` - SOP-SUP-003 bug creation
- `POST /api/v1/tickets/{id}/update-crm` - SOP-SUP-002 CRM update

### Phase 3: Learning Loop (Week 3)

**Goal:** Outcome feedback + similarity learning

| Task | Files | Dependencies |
|------|-------|--------------|
| Feedback collection endpoint | `fullstack/app/api/feedback/route.ts` | Prisma |
| Outcome tracking service | `ai-service/src/services/outcome_tracker.py` | PostgreSQL |
| Known issue similarity updater | `ai-service/src/services/knowledge_updater.py` | pgvector, Graphiti |
| Embedding generation | `ai-service/src/services/embeddings.py` | OpenAI embeddings |

**Deliverables:**
- `POST /api/v1/drafts/{id}/feedback` - Record HITL outcome
- `GET /api/v1/knowledge/known-issues` - List known safe intents
- Auto-update KnownSafeIntent.success_rate on feedback

### Phase 4: Integration & Testing (Week 4)

| Task | Files | Dependencies |
|------|-------|--------------|
| End-to-end workflow test | `tests/e2e/support_ops_flow.spec.ts` | Pytest |
| HITL UI improvements | `fullstack/components/tickets/draft-review.tsx` | React Query |
| Audit logging | `ai-service/src/services/audit_logger.py` | PostgreSQL |
| Performance benchmarking | `tests/load/ticket_processing.spec.ts` | Locust |

---

## 6. New Service Architecture

```
ai-service/src/
├── main.py                    # FastAPI entry
├── config.py                  # Settings (env vars)
├── models/
│   └── ticket.py             # Pydantic models (updated)
├── services/
│   ├── freshdesk.py          # Existing - ticket ingestion
│   ├── hubspot.py            # NEW - CRM integration
│   ├── customer_risk.py      # NEW - Risk scoring from HubSpot
│   ├── knowledge_graph.py    # NEW - Graphiti + Neo4j
│   ├── embeddings.py         # NEW - OpenAI embeddings
│   ├── risk_assessment.py    # NEW - SOP-SUP-001 calculator
│   ├── bug_creator.py        # NEW - Linear/Jira integration
│   └── audit_logger.py       # NEW - Audit trail
├── sops/
│   ├── __init__.py
│   ├── auto_reply.py         # SOP-SUP-001 logic
│   ├── crm_update.py         # SOP-SUP-002 logic
│   └── bug_creation.py       # SOP-SUP-003 logic
├── graphs/
│   ├── support_triage_v2.py  # REFACTORED - Full workflow
│   └── states.py             # LangGraph state definitions
└── tasks/
    └── celery_app.py         # Async task processing
```

---

## 7. Environment Variables

### ai-service/.env

```bash
# App
APP_NAME="SupportOps AI v2"
LOG_LEVEL=INFO

# Database (PostgreSQL + pgvector)
DATABASE_URL="postgresql://user:pass@localhost:5432/support_triage"

# Redis (Celery broker + cache)
REDIS_URL="redis://localhost:6379/0"

# Neo4j (Graphiti)
NEO4J_URI="bolt://localhost:7687"
NEO4J_USER="neo4j"
NEO4J_PASSWORD="your_password"
NEO4J_DATABASE="neo4j"

# OpenAI (Embeddings + LLM)
OPENAI_API_KEY="sk-..."
OPENAI_BASE_URL="https://api.openai.com/v1"
OPENAI_MODEL="gpt-4o-mini"

# Freshdesk (Primary ticketing)
FRESHDESK_DOMAIN="yourcompany.freshdesk.com"
FRESHDESK_API_KEY="your_api_key"
FRESHDESK_WEBHOOK_SECRET="optional"

# HubSpot (CRM)
HUBSPOT_ACCESS_TOKEN="pat-..."
HUBSPOT_CLIENT_ID="..."
HUBSPOT_CLIENT_SECRET="..."

# Linear (Bug tickets)
LINEAR_API_KEY="lin_api_..."
LINEAR_TEAM_ID="..."

# Jira (Optional alternative)
JIRA_API_TOKEN="..."
JIRA_BASE_URL="https://yourcompany.atlassian.net"
JIRA_EMAIL="admin@company.com"
JIRA_PROJECT_KEY="SUPPORT"

# Auth
BETTER_AUTH_SECRET="your_secret"
```

### fullstack/.env

```bash
# Database
DATABASE_URL="postgresql://user:pass@localhost:5432/support_triage"

# Better Auth
BETTER_AUTH_URL="http://localhost:3000"
BETTER_AUTH_SECRET="your_secret"
GOOGLE_CLIENT_ID="..."
GOOGLE_CLIENT_SECRET="..."

# AI Service
AI_SERVICE_URL="http://localhost:8000"

# HubSpot (optional frontend read access)
NEXT_PUBLIC_HUBSPOT_PORTAL_ID="..."
```

---

## 8. Success Metrics (KPIs)

| Metric | Target (v1) | Measurement |
|--------|-------------|-------------|
| Auto-closed tickets | > 20% | `COUNT(tickets WHERE auto_reply_eligible=true AND status=RESOLVED)` |
| HITL frequency | < 50% | `COUNT(pending_drafts) / total_drafts` |
| SLA adherence | > 95% | `COUNT(tickets WHERE resolved_at <= sla_due_at) / total` |
| Time to resolution | < 4 hrs avg | `AVG(resolved_at - created_at)` |
| Bug ticket accuracy | > 80% | `COUNT(bugs where confirmed) / total_created` |
| False positive rate | < 5% | `COUNT(auto_replies where reopened) / total_auto_replies` |

---

## 9. Existing Code to Leverage

| File | Status | Action |
|------|--------|--------|
| `ai-service/src/models/ticket.py` | Keep | Extend with risk models |
| `ai-service/src/graphs/support_triage_graph.py` | Refactor | Add SOP-SUP-001/002/003 nodes |
| `ai-service/src/services/freshdesk.py` | Keep | No changes needed |
| `ai-service/src/tasks/celery_app.py` | Keep | Add new async tasks |
| `fullstack/prisma/schema.prisma` | Refactor | Add CustomerRiskProfile, OutcomeFeedback |
| `fullstack/app/api/tickets/*` | Refactor | Add risk endpoints |
| `fullstack/components/tickets/draft-review.tsx` | Keep | Add feedback collection |

---

## 10. Security & Safety Checklist

- [ ] All HubSpot actions scoped to ALLOWED list
- [ ] Bug creation requires at least 3 similar tickets OR high severity
- [ ] No auto-reply for tickets with blocked keywords
- [ ] Audit log for every action taken
- [ ] Rate limiting on all write endpoints
- [ ] Webhook signature verification for Freshdesk
- [ ] No credentials in code or logs
- [ ] Human-in-the-loop for all enterprise customers (override)

---

## 11. Immediate Next Steps

1. **Today**: Set up Neo4j instance (Docker or Neo4j Desktop)
2. **Day 1-2**: HubSpot service + customer risk profile fetcher
3. **Day 3-4**: Graphiti integration + similarity search
4. **Day 5-6**: SOP-SUP-001 eligibility checker
5. **Week 2**: Bug creation + CRM update SOPs
6. **Week 3**: Learning loop + feedback collection
7. **Week 4**: Testing + documentation

---

## 12. Questions for Clarification

1. **Linear vs Jira**: Which bug tracker does the customer use, or support both?

2. **pgvector vs Graphiti embeddings**: Use Graphiti's built-in embeddings or pgvector directly for KnownSafeIntent?

3. **HubSpot private app vs OAuth**: Prefer private app (simpler, no user login)?

4. **Auto-reply throttle**: Any limit on auto-replies per customer per day?

5. **SLA defaults**: What are the target response/resolution hours by priority?

---

*This plan is defensible, auditable, and scoped for safe autonomous operation.*
