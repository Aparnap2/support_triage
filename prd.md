# SupportOps AI — Portfolio-Grade PRD

**Version:** 3.0 (Final Portfolio Spec)
**Date:** 2026-01-14
**Status:** Single Source of Truth

---

## 1. One-Line Definition

SupportOps AI is a **stateful support triage agent** that ingests tickets, enriches them with customer context + semantic memory, decides **auto-reply vs. HITL vs. escalate**, executes the chosen action, and logs every decision for replay/audit.

---

## 2. Portfolio Persona

| Persona | Description |
|---------|-------------|
| **Founder/CTO doing support** | Wants to see auto-reply work for simple tickets |
| **Support lead reviewing escalations** | Uses HITL queue to catch edge cases |

---

## 3. Goals (Must Ship)

| Goal | Description |
|------|-------------|
| **Triage** | Intent/category, sentiment, priority classification |
| **Context-Aware Decisioning** | Customer tier + recent history + similar tickets via pgvector semantic search |
| **Safe Automation** | Confidence bands + HITL queue + escalation path (never blind autonomy) |
| **Auditability** | Every input, retrieved context, model output, action, and human override stored |
| **Reliability** | Retries with backoff for transient failures using LangGraph retry policies |

---

## 4. Non-Goals (Explicit)

| Non-Goal | Reason |
|----------|--------|
| No full CRM/billing integrations | Use mock adapters (portfolio scope) |
| No learned model training pipeline | Only feedback logging + prompt/example updates |
| No omnichannel helpdesk parity | Start with webhook/API simulator |

---

## 5. Success Metrics (Portfolio KPIs)

| Metric | Description |
|--------|-------------|
| **Auto-action rate** | % of tickets auto-replied |
| **Human override rate** | % of HITL reviews that reject/edit |
| **Escalation precision** | % of escalations marked "correct" by reviewer |
| **Latency per ticket** | Time from ingest to action |
| **Cost per ticket** | LLM tokens used |

---

## 6. Workflow + Process Map

### Process Map (Text)

```
[Ticket Ingest]
    ↓
[Normalize + Validate]
    ↓
[Classify Intent + Extract Entities + Sentiment]
    ↓
[Fetch Context: customer profile + recent tickets + KB + similar cases via pgvector]
    ↓
[Score: risk + priority + confidence band]
    ↓
[Decide Path]
    ├─ Low risk + high confidence → Auto-reply (draft + send)
    ├─ Medium → HITL review queue (approve/edit/reject)
    └─ High risk or low confidence → Escalate (route + internal note)
    ↓
[Execute Action]
    ↓
[Log + Metrics + Feedback capture]
```

### Exit Conditions

| Exit State | Description |
|------------|-------------|
| `AUTO_SENT` | Auto-reply delivered successfully |
| `HITL_APPROVED_SENT` | HITL reviewed and approved, reply sent |
| `ESCALATED` | Routed to human queue |
| `FAILED_SAFE` | Node failed after retries, escalation created |

### Entry Points

| Entry Point | Description |
|-------------|-------------|
| HTTP webhook | Receives ticket JSON payload |
| CLI replay | "replay ticket" for debugging |
| Batch simulate | "batch simulate" for tests |

---

## 7. Standard Operating Procedures (SOPs)

### SOP-SUP-001: Confidence Bands

| Confidence | Risk Level | Action |
|------------|------------|--------|
| ≥ 0.90 | Low | **Auto-execute** |
| 0.70–0.89 | Medium | **HITL review** |
| < 0.70 | Any | **Escalate** |

### SOP-SUP-002: What is "High Risk"

Escalate if **ANY** of:
- Billing/refund/charge dispute keywords
- Security/privacy keywords
- Angry sentiment + enterprise tier
- Model requests account access or destructive action

### SOP-SUP-003: HITL Reviewer Checklist

Reviewer UI must show:
- [ ] Original ticket text
- [ ] Retrieved context (customer tier, last 3 tickets)
- [ ] Top-3 similar past tickets (pgvector results)
- [ ] Proposed action + confidence + risk rationale

### SOP-SUP-004: Failure Safe Mode

If any node fails after retries:
1. Do **NOT** send customer message
2. Create escalation record `FAILED_SAFE`
3. Store error + last known state (audit)

---

## 8. Tech Stack (Portfolio-Optimized)

### Core

| Component | Technology | Purpose |
|-----------|------------|---------|
| **Python Service** | FastAPI | Ingestion + API |
| **Orchestrator** | LangGraph | State machine, retries, branching |
| **Database** | PostgreSQL + pgvector | Semantic memory, ticket history |
| **Cache** | Redis (optional) | Ephemeral state, rate limiting |

### LLM + Embeddings

| Component | Technology | Purpose |
|-----------|------------|---------|
| **LLM** | OpenAI (structured outputs) | Classification, reply generation |
| **Embeddings** | Stored in pgvector | Similarity search |

### Demo UI

| Component | Technology | Purpose |
|-----------|------------|---------|
| **HITL Queue** | Streamlit | Review queue + ticket replay |
| **Trace Viewer** | Streamlit | Replay decision chain |

### Observability

| Component | Description |
|-----------|-------------|
| **Structured Logs** | JSON logs with request_id / ticket_id |
| **Trace Page** | Read from Postgres to replay decisions |

---

## 9. System Design

### Key Services/Modules

```
┌─────────────────────────────────────────────────────────────┐
│                    SupportOps AI                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────┐    ┌─────────────────┐                │
│  │ Ingestion API   │───▶│ Graph Runner    │                │
│  │ (FastAPI)       │    │ (LangGraph)     │                │
│  └────────┬────────┘    └────────┬────────┘                │
│           │                      │                          │
│           ▼                      ▼                          │
│  ┌─────────────────┐    ┌─────────────────┐                │
│  │ Schema          │    │ Context Service │                │
│  │ Validation      │    │ ├─ Customer Store│                │
│  └─────────────────┘    │ ├─ Ticket Memory │                │
│                         │ │   (pgvector)    │                │
│                         │ └─────────────────┘                │
│                         │                                    │
│                         ▼                                    │
│  ┌─────────────────────────────────────────────────┐        │
│  │ Action Service                                   │        │
│  │ ├─ Send Reply Adapter (mock email)              │        │
│  │ ├─ Escalation Adapter (Postgres + Slack mock)   │        │
│  │ └─ HITL Service                                 │        │
│  └─────────────────────────────────────────────────┘        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### LangGraph State (Pydantic Schema)

```python
class SupportTriageState(BaseModel):
    """LangGraph state for support triage workflow."""

    # Request tracking
    request_id: str
    ticket: Optional[NormalizedTicket] = None

    # AI Analysis
    classification: Optional[ClassificationResult] = None
    sentiment: Optional[SentimentResult] = None

    # Context
    context: Optional[ContextResult] = None

    # Decision
    decision: Optional[DecisionResult] = None

    # Action
    action: Optional[ActionResult] = None

    # Audit
    step_logs: list[dict] = []
    errors: list[dict] = []
    timings: dict[str, int] = {}

    # Metadata
    model_used: str = "unknown"
    processing_time_ms: int = 0
```

### Node Graph

```
N1_normalize ──▶ N2_classify ──▶ N3_retrieve_context (pgvector)
                                        │
                                        ▼
                               N4_score_and_decide
                                        │
                    ┌────────────────────┼────────────────────┐
                    │                    │                    │
                    ▼                    ▼                    ▼
           N5_auto_reply    N6_create_hitl_item    N7_escalate
                    │                    │                    │
                    └────────────────────┴────────────────────┘
                                        │
                                        ▼
                               N8_log_finalize
```

### Per-Node Retry Policy

| Node | Retry | Backoff |
|------|-------|---------|
| N2_classify | 3x | exponential (1s, 2s, 4s) |
| N3_retrieve_context | 2x | linear (1s) |
| N5_auto_reply | 2x | linear (1s) |

---

## 10. Data Model (Minimum Tables)

| Table | Description |
|-------|-------------|
| `tickets` | Raw + normalized ticket data |
| `ticket_embeddings` | ticket_id, embedding vector (768-dim), metadata JSONB |
| `customers` | tier, flags, plan (mock data) |
| `decisions` | ticket_id, decision, confidence, risk, rationale |
| `actions` | sent/escalated/reviewed, payload |
| `hitl_queue` | status, reviewer edits, outcome |
| `audit_logs` | step_logs, errors, timings |

---

## 11. Tech Stack References

### LangGraph
- **State Management**: LangGraph uses typed `StateGraph` with explicit state, branching, and retries [1][2]
- **Retry Policies**: Per-node retry with max attempts + exponential backoff for transient failures [1]
- **Checkpoints**: Save/restore state for replayability [2]

### pgvector
- **Semantic Search**: Store embeddings alongside metadata, query with cosine similarity [4][5]
- **Performance**: pgvector 0.8.0+ improves performance on PostgreSQL [12]

### Confidence Bands + Safety
- **HITL Pattern**: Confidence bands prevent blind autonomy [6]
- **Audit Trail**: Every decision logged for replay/verification [3]

---

## 12. Checklist (Ship Order)

### Week 1 — Core Loop

| Task | Description |
|------|-------------|
| [ ] FastAPI ingest endpoint + schema validation | POST /tickets endpoint |
| [ ] PostgreSQL + migrations | Tickets, customers, decisions tables |
| [ ] LangGraph graph with 3 nodes | classify → decide → finalize |
| [ ] Decision logging + basic UI | View logs in Streamlit |

### Week 2 — Context + pgvector

| Task | Description |
|------|-------------|
| [ ] Embedding generation and storage | Store ticket embeddings in pgvector |
| [ ] Similar-ticket retrieval | Top-k semantic search in context node |
| [ ] Risk scoring + confidence bands | Implement SOP-SUP-001, 002 |

### Week 3 — HITL + Reliability

| Task | Description |
|------|-------------|
| [ ] HITL queue table + Streamlit review screen | Approve/edit/reject |
| [ ] Retry policies on LLM/context nodes | Safe failure mode (SOP-SUP-004) |
| [ ] Replay endpoint | Deterministic re-runs for debugging |

### Week 4 — Polish (Optional)

| Task | Description |
|------|-------------|
| [ ] Slack escalation webhook | Mock or real |
| [ ] Metrics dashboard | Auto-rate, override-rate, latency, cost |
| [ ] Docker compose | One-command run |

---

## 13. Tests (Portfolio-Grade)

### Unit Tests

| Test | Description |
|------|-------------|
| Risk scoring determinism | Given inputs → expected band |
| Routing logic | Confidence thresholds → correct path |
| Context retrieval | pgvector returns expected top-k for fixtures |

### Contract Tests

| Test | Description |
|------|-------------|
| Ingestion schema | Invalid payload rejected |
| Action adapters | "send reply" never called when decision = escalate/HITL |

### Integration Tests

| Test | Description |
|------|-------------|
| Golden path | Ticket → auto reply logged + action stored |
| HITL path | Ticket → HITL created → approve → reply sent |
| Failure path | LLM throws → retries → `FAILED_SAFE` created |

### Evaluation Tests (Offline)

| Test | Description |
|------|-------------|
| 30–50 synthetic tickets | Labeled for intent, sentiment |
| Metrics | Classification accuracy + override rate trend |

---

## 14. Deliverables

### Code Structure

```
support_ops_ai/
├── services/
│   ├── api/           # FastAPI ingestion
│   ├── graph/         # LangGraph definitions
│   ├── context/       # pgvector + customer store
│   ├── actions/       # Reply/escalation adapters
│   └── ui/            # Streamlit app
├── db/
│   ├── migrations/    # Prisma/Django migrations
│   └── seed/          # Sample data
├── tests/
│   ├── unit/
│   ├── integration/
│   └── evaluation/
└── fixtures/
    ├── tickets.jsonl
    └── customers.json
```

### Artifacts

| Artifact | Description |
|----------|-------------|
| README | Demo script, architecture diagram, SOPs |
| Sample dataset | 30-50 synthetic tickets, customer profiles |
| Demo video | 2-4 min showing auto, HITL, escalate, failure-safe |

---

## 15. Timeline (2-4 Weeks)

| Timeline | Scope |
|----------|-------|
| **2 weeks** | Core loop + pgvector + basic UI (no Redis, no HITL UI = API-only) |
| **3 weeks** | Add Streamlit HITL queue |
| **4 weeks** | Polish, metrics dashboard, Docker |

---

## References

[1] [LangGraph Enhanced State Management + Retries](https://changelog.langchain.com/announcements/enhanced-state-management-retries-in-langgraph-python)
[2] [LangGraph State Machines for Agent Workflows](https://jetthoughts.com/blog/langgraph-workflows-state-machines-ai-agents/)
[3] [AI Ticket Triage with Eesel](https://www.eesel.ai/blog/ticket-triage)
[4] [pgvector Semantic Search in PostgreSQL](https://www.red-gate.com/simple-talk/databases/postgresql/how-to-build-an-ai-powered-semantic-search-in-postgresql-with-pgvector/)
[5] [pgvector GitHub](https://github.com/pgvector/pgvector)
[6] [Safe Human-in-the-Loop AI Guide](https://www.mymobilelyfe.com/artificial-intelligence/when-bots-make-mistakes-a-practical-guide-to-safe-human%E2%80%91in%E2%80%91the%E2%80%91loop-ai-for-smbs/)
[7] [LangGraph State Machines in Production](https://dev.to/jamesli/langgraph-state-machines-managing-complex-agent-task-flows-in-production-36f4)
[8] [LangGraph Reference](https://langchain-ai.github.io/langgraph/reference/types/)
[9] [LangGraph YouTube Overview](https://www.youtube.com/watch?v=AVsCAkaeEn4)
[10] [Email Support Triage Algorithms](https://www.linkedin.com/pulse/email-support-triage-role-auto-routing-prioritization-algorithms-x3llc)
[11] [LangGraph State Graphs for Agentic Workflows](https://vanducng.dev/2025/05/29/LangGraph-State-Graphs-for-Agentic-Workflows/)
[12] [pgvector 0.8.0 Performance](https://aws.amazon.com/blogs/database/supercharging-vector-search-performance-and-relevance-with-pgvector-0-8-0-on-amazon-aurora-postgresql/)
