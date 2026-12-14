"""Normalize legacy SQLite tables to the current ORM schema.

Revision ID: 0005_reconcile_legacy_schema
Revises: 0004_coding_judge

This revision preflights ownership and duplicate assumptions, backfills nullable
timestamps/tenant IDs, then rebuilds drifted tables from ORM metadata while
copying their existing rows. It is deliberately SQLite-only; MySQL/PostgreSQL
deployments must use their engine-specific online DDL plan rather than running
SQLite batch semantics against a production server.
"""
from alembic import op
from sqlalchemy import inspect, text
from app.database import Base
from app import models  # noqa: F401

revision = "0005_reconcile_legacy_schema"
down_revision = "0004_coding_judge"
branch_labels = None
depends_on = None

REBUILD = (
    "colleges", "users", "questions", "assessments", "assessment_attempts",
    "assessment_questions", "coding_submissions", "mock_test_questions",
    "question_companies", "question_solutions", "student_notes", "student_progress",
)

def _count(bind, query):
    return bind.execute(text(query)).scalar_one()

def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        # Fresh MySQL/PostgreSQL schemas were created from ORM metadata in 0001.
        # Do not attempt SQLite's copy/rename algorithm on a server database.
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        differences=compare_metadata(MigrationContext.configure(bind,opts={"compare_type":True,"compare_server_default":True}),Base.metadata)
        if differences:
            raise RuntimeError(f"0005 server-database preflight found {len(differences)} differences. Back up first and apply engine-specific online DDL; refusing unsafe automatic table rebuild.")
        return
    tables = set(inspect(bind).get_table_names())
    # Rows in old association tables can be retargeted only if their question
    # also exists in the normalized dsa_questions catalog. Refuse to orphan data.
    for table in ("coding_submissions", "mock_test_questions", "question_companies", "question_solutions", "student_notes", "student_progress"):
        if table not in tables or "dsa_questions" not in tables:
            continue
        if "question_id" not in {c["name"] for c in inspect(bind).get_columns(table)}:
            continue
        invalid = _count(bind, f"SELECT count(*) FROM {table} x LEFT JOIN dsa_questions q ON q.id=x.question_id WHERE x.question_id IS NOT NULL AND q.id IS NULL")
        if invalid:
            raise RuntimeError(f"Preflight stopped: {table} contains {invalid} question references with no dsa_questions mapping")
    if "assessment_questions" in tables:
        unresolved = _count(bind, "SELECT count(*) FROM assessment_questions aq LEFT JOIN assessments a ON a.id=aq.assessment_id WHERE aq.college_id IS NULL AND a.id IS NULL")
        if unresolved:
            raise RuntimeError(f"Preflight stopped: {unresolved} assessment questions have no parent assessment")
        bind.execute(text("UPDATE assessment_questions SET college_id=(SELECT college_id FROM assessments WHERE assessments.id=assessment_questions.assessment_id) WHERE college_id IS NULL"))
    # Backfill before applying NOT NULL from TimestampMixin.
    for table in ("colleges", "users", "questions", "assessments", "assessment_attempts"):
        if table not in tables: continue
        cols={c["name"] for c in inspect(bind).get_columns(table)}
        if "updated_at" in cols:
            source="created_at" if "created_at" in cols else "CURRENT_TIMESTAMP"
            bind.execute(text(f"UPDATE {table} SET updated_at=COALESCE(updated_at,{source},CURRENT_TIMESTAMP)"))
        if table=="assessment_attempts" and "created_at" in cols:
            bind.execute(text("UPDATE assessment_attempts SET created_at=COALESCE(created_at,started_at,CURRENT_TIMESTAMP)"))
    # Enable deferred validation for references that temporarily point at a
    # table while SQLite batch mode swaps in its normalized replacement.
    bind.execute(text("PRAGMA defer_foreign_keys=ON"))
    for name in REBUILD:
        if name not in tables: continue
        desired=Base.metadata.tables[name]
        with op.batch_alter_table(name, copy_from=desired, recreate="always"):
            pass
    # SQLite batch table-copying recreates constraints, but explicit index
    # recreation keeps metadata-only indexes (including simple FK indexes).
    inspector=inspect(bind)
    for name in REBUILD:
        if name not in tables: continue
        existing={idx["name"] for idx in inspect(bind).get_indexes(name)}
        for index in Base.metadata.tables[name].indexes:
            if index.name and index.name not in existing:
                op.create_index(index.name,name,[column.name for column in index.columns],unique=index.unique)
                existing.add(index.name)
    fk_errors=list(bind.execute(text("PRAGMA foreign_key_check")))
    if fk_errors:
        raise RuntimeError(f"Post-rebuild foreign-key check failed: {fk_errors[:10]}")

def downgrade():
    raise RuntimeError("Schema normalization is forward-only; restore a pre-migration backup to reverse it.")
