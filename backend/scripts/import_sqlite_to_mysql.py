"""Import legacy CampusPrep SQLite data into a migrated SQLAlchemy database.

The source is read-only. Destination writes run in one transaction, and tables
are copied in foreign-key dependency order. Existing primary keys are skipped,
so rerunning after a successful import is safe.
"""
import argparse
import logging
import os
from urllib.parse import urlsplit, urlunsplit, quote, unquote
import sys
from pathlib import Path
from sqlalchemy import MetaData, create_engine, inspect, select, func

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("sqlite_to_mysql")
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
from app.database import DEFAULT_DB  # noqa: E402

# Parents always precede their dependent rows.
TABLES = (
    "colleges", "branches", "batches", "semesters", "college_settings",
    "users", "dsa_topics", "questions", "dsa_questions", "question_solutions",
    "companies", "question_companies", "problem_progress", "student_progress",
    "student_notes", "student_streaks", "mock_tests", "assessments",
    "assessment_questions", "mock_test_questions", "mcq_questions", "test_attempts",
    "assessment_attempts", "test_answers", "coding_submissions", "refresh_tokens",
    "announcements", "audit_logs", "bookmarks", "activity_events", "notifications",
    "user_preferences", "proctoring_events", "coding_test_cases",
)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(DEFAULT_DB), help="SQLite database path")
    parser.add_argument("--target-url", default=os.getenv("DATABASE_URL"), help="Destination SQLAlchemy URL")
    args = parser.parse_args()
    if not args.target_url or args.target_url.startswith("sqlite"):
        parser.error("Set DATABASE_URL to the MySQL or PostgreSQL destination URL")
    target_url = args.target_url
    if target_url.startswith("mysql://"):
        target_url = target_url.replace("mysql://", "mysql+pymysql://", 1)
    source_path = Path(args.source).resolve()
    if not source_path.is_file():
        parser.error(f"SQLite source does not exist: {source_path}")
    source = create_engine(f"sqlite:///{source_path.as_posix()}", connect_args={"check_same_thread": False})
    target = create_engine(target_url, pool_pre_ping=True, pool_recycle=300)
    reports = []
    try:
        with source.connect() as src, target.begin() as dst:
            src_meta, dst_meta = MetaData(), MetaData()
            src_meta.reflect(bind=src)
            dst_meta.reflect(bind=dst)
            inspector = inspect(dst)
            foreign_keys = {table: [fk["referred_table"] for fk in inspector.get_foreign_keys(table) if fk.get("referred_table")] for table in inspector.get_table_names()}
            for name in TABLES:
                if name not in src_meta.tables or name not in dst_meta.tables:
                    continue
                missing_parents = [parent for parent in foreign_keys.get(name, []) if parent in src_meta.tables and parent in TABLES and parent not in {r[0] for r in reports}]
                if missing_parents:
                    raise RuntimeError(f"Cannot import {name} before referenced tables: {', '.join(missing_parents)}")
                source_table, target_table = src_meta.tables[name], dst_meta.tables[name]
                rows = [dict(row) for row in src.execute(select(source_table)).mappings()]
                source_count = len(rows)
                destination_columns = {column.name for column in target_table.columns}
                rows = [{key: value for key, value in row.items() if key in destination_columns} for row in rows]
                pk = [column.name for column in target_table.primary_key.columns]
                if rows and pk:
                    existing = set(dst.execute(select(*(target_table.c[key] for key in pk))).all())
                    pending = [row for row in rows if tuple(row.get(key) for key in pk) not in existing]
                    if pending:
                        dst.execute(target_table.insert(), pending)
                target_count = dst.execute(select(func.count()).select_from(target_table)).scalar_one()
                if rows and pk:
                    target_keys = set(dst.execute(select(*(target_table.c[key] for key in pk))).all())
                    missing = {tuple(row.get(key) for key in pk) for row in rows} - target_keys
                    if missing:
                        raise RuntimeError(f"Verification failed for {name}: {len(missing)} source primary keys missing")
                reports.append((name, source_count, target_count))
                logger.info("%s: source=%d destination=%d", name, source_count, target_count)
    except Exception:
        logger.exception("SQLite import failed; destination transaction rolled back")
        raise
    finally:
        source.dispose()
        target.dispose()
    logger.info("Imported and verified %d tables", len(reports))
    print("table,source_rows,target_rows")
    for name, source_count, target_count in reports:
        print(f"{name},{source_count},{target_count}")

if __name__ == "__main__":
    main()
