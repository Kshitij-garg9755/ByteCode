"""Persist assessment expiry/proctoring and user theme preferences.

Revision ID: 0003_assessment_proctoring_preferences
Revises: 0002_additive_backend_compat
"""
from alembic import op
from sqlalchemy import String, inspect
from app.database import Base
from app import models  # noqa: F401

revision = "0003_assessment_proctoring_preferences"
down_revision = "0002_additive_backend_compat"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.alter_column(
            "alembic_version",
            "version_num",
            existing_type=String(length=32),
            type_=String(length=64),
        )
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("assessment_attempts")}
    for name, sql in {
        "expires_at": "DATETIME",
        "tab_switch_count": "INTEGER NOT NULL DEFAULT 0",
        "proctoring_state": "VARCHAR(30) NOT NULL DEFAULT 'clear'",
    }.items():
        if name not in columns:
            op.execute(f"ALTER TABLE assessment_attempts ADD COLUMN {name} {sql}")
    Base.metadata.create_all(bind=bind, tables=[Base.metadata.tables["proctoring_events"], Base.metadata.tables["user_preferences"]], checkfirst=True)


def downgrade():
    pass
