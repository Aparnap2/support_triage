"""Database package for SupportOps AI."""

from support_ops_ai.db.connection import get_pool, init_database, get_db
from support_ops_ai.db.operations import (
    TicketDB,
    CustomerDB,
    DecisionDB,
    ActionDB,
    HitlQueueDB,
    AuditDB,
    EmbeddingDB,
)

__all__ = [
    "get_pool",
    "init_database",
    "get_db",
    "TicketDB",
    "CustomerDB",
    "DecisionDB",
    "ActionDB",
    "HitlQueueDB",
    "AuditDB",
    "EmbeddingDB",
]
