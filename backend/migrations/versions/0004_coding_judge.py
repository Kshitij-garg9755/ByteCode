"""Add coding test cases and judge result fields."""
from alembic import op
from sqlalchemy import inspect
from app.database import Base
from app import models  # noqa: F401

revision = "0004_coding_judge"
down_revision = "0003_assessment_proctoring_preferences"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("coding_submissions")}
    for name, sql_type in {"score": "FLOAT", "result_detail": "TEXT NOT NULL DEFAULT ''"}.items():
        if name not in columns:
            op.execute(f"ALTER TABLE coding_submissions ADD COLUMN {name} {sql_type}")
    Base.metadata.create_all(bind=bind, tables=[Base.metadata.tables["coding_test_cases"]], checkfirst=True)

def downgrade():
    pass
