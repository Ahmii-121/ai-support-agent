"""Initial schema.

Creates the pgvector extension and all tables from the ORM metadata, so the
schema stays a single source of truth with the models (including the vector
column dimension, driven by EMBEDDING_DIM).

Revision ID: 0001
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

import app.db.models  # noqa: F401 — register tables on the metadata
from app.db.base import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
    op.execute("DROP EXTENSION IF EXISTS vector")
