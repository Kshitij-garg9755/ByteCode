"""Add columns required by current backend handlers to legacy installations.

Revision ID: 0002_additive_backend_compat
Revises: 0001_initial_schema
"""
from alembic import op
from sqlalchemy import inspect

revision = "0002_additive_backend_compat"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    additions = {
        "assessment_questions": {"college_id": "INTEGER"},
        "assessment_attempts": {"created_at": "DATETIME", "updated_at": "DATETIME"},
        "assessments": {"created_at": "DATETIME"},
        "colleges": {"created_at": "DATETIME"},
        "users": {"created_at": "DATETIME"},
        "questions": {"created_at": "DATETIME"},
        "bookmarks": {"created_at": "DATETIME"},
    }
    for table, columns in additions.items():
        if table not in inspector.get_table_names():
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for column, sql_type in columns.items():
            if column not in existing:
                op.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")


def downgrade():
    # Forward-only compatibility: deleting newly added data-bearing columns
    # during downgrade would be unsafe on both SQLite and production MySQL.
    pass
