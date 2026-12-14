"""Create the CampusPrep schema without deleting existing tables or records.

Revision ID: 0001_initial_schema
Revises:
"""
from alembic import op
from sqlalchemy import inspect
from app.database import Base
from app import models  # noqa: F401

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # MySQL installations receive the complete schema, including constraints.
    # Existing SQLite installations keep all data; create_all adds missing
    # tables, while the additive compatibility block supplies newly mapped
    # nullable/defaultable columns to legacy tables (create_all never alters).
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    inspector = inspect(bind)
    additions = {
        "colleges": {"updated_at": "DATETIME", "is_active": "BOOLEAN NOT NULL DEFAULT 1"},
        "users": {"branch_id": "INTEGER", "batch_id": "INTEGER", "semester_id": "INTEGER", "updated_at": "DATETIME"},
        "questions": {"topic_id": "INTEGER", "updated_at": "DATETIME", "companies_json": "TEXT NOT NULL DEFAULT '[]'", "examples_json": "TEXT NOT NULL DEFAULT '[]'"},
        "assessments": {"updated_at": "DATETIME"},
        "assessment_attempts": {"updated_at": "DATETIME"},
        "problem_progress": {"updated_at": "DATETIME"},
        "activity_events": {"metadata_json": "TEXT NOT NULL DEFAULT '{}'"},
    }
    for table, columns in additions.items():
        if table not in inspector.get_table_names():
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, sql_type in columns.items():
            if column not in existing:
                op.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
    # SQLite can enforce the same composite tenant reference as MySQL once
    # the legacy question table has its referenced candidate key.
    if bind.dialect.name == "sqlite" and "questions" in inspector.get_table_names():
        question_indexes = {i["name"] for i in inspector.get_indexes("questions")}
        question_uniques = {u.get("name") for u in inspector.get_unique_constraints("questions")}
        if "uq_legacy_question_college_id" not in question_uniques and "uq_legacy_question_college_id" not in question_indexes:
            op.create_index("uq_legacy_question_college_id", "questions", ["college_id", "id"], unique=True)

def downgrade():
    # Deliberately non-destructive. Schema rollback requires an explicit,
    # reviewed backup/restore procedure and is never an automatic table drop.
    pass
