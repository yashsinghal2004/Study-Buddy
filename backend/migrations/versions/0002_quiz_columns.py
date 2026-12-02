"""quiz summary columns (history list without parsing JSON payloads)

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.add_column(
            sa.Column("difficulty", sa.String(length=16), nullable=False, server_default="medium")
        )
        batch.add_column(
            sa.Column("question_type", sa.String(length=16), nullable=False, server_default="mcq")
        )
        batch.add_column(
            sa.Column("num_questions", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(sa.Column("document_id", sa.String(length=32), nullable=True))
        batch.create_index(batch.f("ix_quizzes_created_at"), ["created_at"], unique=False)

    # Backfill rows written before this revision from their JSON payload.
    quizzes = sa.table(
        "quizzes",
        sa.column("id", sa.String),
        sa.column("payload", sa.JSON),
        sa.column("difficulty", sa.String),
        sa.column("question_type", sa.String),
        sa.column("num_questions", sa.Integer),
        sa.column("document_id", sa.String),
    )
    bind = op.get_bind()
    for row in bind.execute(sa.select(quizzes.c.id, quizzes.c.payload)).all():
        payload = row.payload or {}
        bind.execute(
            quizzes.update()
            .where(quizzes.c.id == row.id)
            .values(
                difficulty=payload.get("difficulty", "medium"),
                question_type=payload.get("question_type", "mcq"),
                num_questions=len(payload.get("questions", [])),
                document_id=payload.get("document_id"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_index(batch.f("ix_quizzes_created_at"))
        batch.drop_column("document_id")
        batch.drop_column("num_questions")
        batch.drop_column("question_type")
        batch.drop_column("difficulty")
