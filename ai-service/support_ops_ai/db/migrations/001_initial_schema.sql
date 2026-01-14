-- SupportOps AI PostgreSQL + pgvector Schema
-- Version: 3.0 (Portfolio Spec)
-- Date: 2026-01-14

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================
-- CUSTOMERS TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255),
    tier VARCHAR(50) DEFAULT 'free' CHECK (tier IN ('free', 'starter', 'professional', 'enterprise')),
    mrr DECIMAL(10, 2) DEFAULT 0.00,
    is_enterprise BOOLEAN DEFAULT FALSE,
    is_contract BOOLEAN DEFAULT FALSE,
    is_at_risk BOOLEAN DEFAULT FALSE,
    is_churn_watch BOOLEAN DEFAULT FALSE,
    escalation_count_30d INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for customer lookups
CREATE INDEX IF NOT EXISTS idx_customers_email ON customers(email);
CREATE INDEX IF NOT EXISTS idx_customers_tier ON customers(tier);
CREATE INDEX IF NOT EXISTS idx_customers_mrr ON customers(mrr DESC);

-- ============================================
-- TICKETS TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS tickets (
    id SERIAL PRIMARY KEY,
    external_id VARCHAR(255),
    source VARCHAR(50) NOT NULL CHECK (source IN ('email', 'slack', 'freshdesk', 'web_form', 'api')),

    -- Customer info
    customer_email VARCHAR(255) NOT NULL,
    customer_name VARCHAR(255),

    -- Content
    subject VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    raw_body TEXT,

    -- Processing state
    status VARCHAR(50) DEFAULT 'new' CHECK (status IN ('new', 'open', 'pending', 'resolved', 'closed', 'escalated', 'hitl')),
    priority VARCHAR(20) DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'urgent')),

    -- AI Analysis
    intent VARCHAR(50),
    intent_confidence DECIMAL(5,4),
    sentiment VARCHAR(20) CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    sentiment_score DECIMAL(5,4),
    priority_score INTEGER,
    risk_score DECIMAL(5,4),
    is_escalated BOOLEAN DEFAULT FALSE,

    -- Routing
    queue VARCHAR(100),
    assigned_to VARCHAR(255),

    -- Metadata
    received_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    resolved_at TIMESTAMP WITH TIME ZONE,
    channel_data JSONB DEFAULT '{}',

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for ticket queries
CREATE INDEX IF NOT EXISTS idx_tickets_customer ON tickets(customer_email);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority);
CREATE INDEX IF NOT EXISTS idx_tickets_intent ON tickets(intent);
CREATE INDEX IF NOT EXISTS idx_tickets_received ON tickets(received_at DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_escalated ON tickets(is_escalated) WHERE is_escalated = TRUE;

-- ============================================
-- TICKET EMBEDDINGS TABLE (pgvector)
-- ============================================
CREATE TABLE IF NOT EXISTS ticket_embeddings (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    embedding vector(768),  -- OpenAI text-embedding-3-small dimensions
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for similarity search using cosine distance
CREATE INDEX IF NOT EXISTS idx_embeddings_cosine ON ticket_embeddings USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- Index for ticket lookups
CREATE INDEX IF NOT EXISTS idx_embeddings_ticket ON ticket_embeddings(ticket_id);

-- ============================================
-- DECISIONS TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS decisions (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    request_id VARCHAR(100) NOT NULL,

    -- Decision details
    decision VARCHAR(50) NOT NULL CHECK (decision IN ('auto_sent', 'hitl_approved', 'hitl_rejected', 'escalated', 'failed_safe')),
    confidence DECIMAL(5,4) NOT NULL,
    risk_score DECIMAL(5,4),
    risk_factors JSONB DEFAULT '{}',

    -- Rationale
    rationale TEXT,
    intent VARCHAR(50),
    sentiment VARCHAR(20),

    -- Processing metadata
    model_used VARCHAR(100),
    processing_time_ms INTEGER,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for decision queries
CREATE INDEX IF NOT EXISTS idx_decisions_ticket ON decisions(ticket_id);
CREATE INDEX IF NOT EXISTS idx_decisions_request ON decisions(request_id);
CREATE INDEX IF NOT EXISTS idx_decisions_decision ON decisions(decision);
CREATE INDEX IF NOT EXISTS idx_decisions_created ON decisions(created_at DESC);

-- ============================================
-- ACTIONS TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS actions (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    decision_id INTEGER REFERENCES decisions(id) ON DELETE SET NULL,

    -- Action details
    action_type VARCHAR(50) NOT NULL CHECK (action_type IN ('reply_sent', 'reply_edited', 'escalated', 'hitl_created', 'hitl_approved', 'hitl_rejected', 'failed_safe')),
    status VARCHAR(50) DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed', 'failed')),

    -- Payload
    payload JSONB DEFAULT '{}',
    reply_content TEXT,

    -- External references
    external_ticket_id VARCHAR(255),
    external_ticket_url VARCHAR(500),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    executed_at TIMESTAMP WITH TIME ZONE
);

-- Indexes for action queries
CREATE INDEX IF NOT EXISTS idx_actions_ticket ON actions(ticket_id);
CREATE INDEX IF NOT EXISTS idx_actions_type ON actions(action_type);
CREATE INDEX IF NOT EXISTS idx_actions_status ON actions(status);

-- ============================================
-- HITL QUEUE TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS hitl_queue (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    decision_id INTEGER NOT NULL REFERENCES decisions(id) ON DELETE CASCADE,

    -- Status tracking
    status VARCHAR(50) DEFAULT 'pending' CHECK (status IN ('pending', 'in_review', 'approved', 'rejected', 'edited', 'expired')),
    priority VARCHAR(20) DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'urgent')),

    -- Reviewer info
    reviewer_email VARCHAR(255),
    reviewed_at TIMESTAMP WITH TIME ZONE,

    -- Review content
    original_content TEXT NOT NULL,
    edited_content TEXT,
    rejection_reason TEXT,

    -- Draft metadata
    ai_confidence DECIMAL(5,4),
    auto_reply_eligible BOOLEAN,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE DEFAULT (NOW() + INTERVAL '7 days')
);

-- Indexes for HITL queue
CREATE INDEX IF NOT EXISTS idx_hitl_status ON hitl_queue(status);
CREATE INDEX IF NOT EXISTS idx_hitl_priority ON hitl_queue(priority);
CREATE INDEX IF NOT EXISTS idx_hitl_created ON hitl_queue(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_hitl_expires ON hitl_queue(expires_at);

-- ============================================
-- AUDIT LOGS TABLE
-- ============================================
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    request_id VARCHAR(100) NOT NULL,
    ticket_id INTEGER REFERENCES tickets(id) ON DELETE SET NULL,

    -- Step tracking
    step_name VARCHAR(100) NOT NULL,
    step_order INTEGER NOT NULL,

    -- Log data
    step_logs JSONB DEFAULT '[]',
    errors JSONB DEFAULT '[]',
    timings JSONB DEFAULT '{}',

    -- State snapshot (for replay)
    state_snapshot JSONB,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for audit logs
CREATE INDEX IF NOT EXISTS idx_audit_request ON audit_logs(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_ticket ON audit_logs(ticket_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);

-- ============================================
-- FEEDBACK TABLE (Outcome Tracker)
-- ============================================
CREATE TABLE IF NOT EXISTS feedback (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    hitl_queue_id INTEGER REFERENCES hitl_queue(id) ON DELETE SET NULL,
    draft_reply_id INTEGER,

    -- Feedback details
    action VARCHAR(50) NOT NULL CHECK (action IN ('approved', 'rejected', 'edited')),
    original_content TEXT NOT NULL,
    edited_content TEXT,
    rejection_reason TEXT,

    -- AI context
    ai_confidence DECIMAL(5,4),
    intent VARCHAR(50),
    sentiment VARCHAR(20),

    -- Reviewer
    reviewed_by VARCHAR(255),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for feedback
CREATE INDEX IF NOT EXISTS idx_feedback_ticket ON feedback(ticket_id);
CREATE INDEX IF NOT EXISTS idx_feedback_action ON feedback(action);
CREATE INDEX IF NOT EXISTS idx_feedback_created ON feedback(created_at DESC);

-- ============================================
-- FUNCTIONS
-- ============================================

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers for updated_at
CREATE TRIGGER update_customers_updated_at BEFORE UPDATE ON customers
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_tickets_updated_at BEFORE UPDATE ON tickets
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- VIEWS
-- ============================================

-- View for pending HITL items
CREATE OR REPLACE VIEW v_hitl_pending AS
SELECT
    hq.id,
    hq.ticket_id,
    hq.status,
    hq.priority,
    hq.ai_confidence,
    hq.original_content,
    hq.created_at,
    t.subject,
    t.customer_email,
    t.intent,
    t.sentiment,
    t.priority_score
FROM hitl_queue hq
JOIN tickets t ON hq.ticket_id = t.id
WHERE hq.status = 'pending'
ORDER BY
    CASE hq.priority
        WHEN 'urgent' THEN 1
        WHEN 'high' THEN 2
        WHEN 'medium' THEN 3
        WHEN 'low' THEN 4
    END,
    hq.created_at ASC;

-- View for escalation metrics
CREATE OR REPLACE VIEW v_escalation_metrics AS
SELECT
    DATE(created_at) as date,
    COUNT(*) as total_escalations,
    COUNT(CASE WHEN decision = 'escalated' THEN 1 END) as actual_escalations,
    COUNT(CASE WHEN decision = 'failed_safe' THEN 1 END) as failed_safe_count,
    AVG(processing_time_ms) as avg_processing_time_ms
FROM decisions
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY DATE(created_at)
ORDER BY date DESC;

-- View for auto-reply performance
CREATE OR REPLACE VIEW v_auto_reply_performance AS
SELECT
    d.intent,
    COUNT(*) as total_tickets,
    COUNT(CASE WHEN d.decision = 'auto_sent' THEN 1 END) as auto_replies,
    COUNT(CASE WHEN d.decision = 'auto_sent' THEN 1 END)::DECIMAL / COUNT(*) as auto_reply_rate,
    AVG(d.confidence) as avg_confidence
FROM decisions d
WHERE d.created_at >= NOW() - INTERVAL '30 days'
GROUP BY d.intent
ORDER BY auto_reply_rate DESC;
