"""Add progressive hints and editorial text to legacy questions.

Revision ID: 0006_problem_learning_content
Revises: 0005_reconcile_legacy_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_problem_learning_content"
down_revision = "0005_reconcile_legacy_schema"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("questions")}
    with op.batch_alter_table("questions") as batch:
        if "hints_json" not in columns:
            batch.add_column(sa.Column("hints_json", sa.Text(), nullable=False, server_default="[]"))
        if "editorial" not in columns:
            batch.add_column(sa.Column("editorial", sa.Text(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("questions") as batch:
        batch.drop_column("editorial")
        batch.drop_column("hints_json")
