"""Add college tenant metadata and approval state.

Revision ID: 0009_college_tenant_metadata
Revises: 0008_learning_and_judge_detail
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_college_tenant_metadata"
down_revision = "0008_learning_and_judge_detail"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("colleges")}
    with op.batch_alter_table("colleges") as batch:
        if "location" not in columns:
            batch.add_column(sa.Column("location", sa.String(length=200), nullable=True))
        if "state" not in columns:
            batch.add_column(sa.Column("state", sa.String(length=100), nullable=True))
        if "is_approved" not in columns:
            batch.add_column(sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.true()))

    op.execute("UPDATE colleges SET is_approved = TRUE WHERE is_approved IS NULL")


def downgrade():
    with op.batch_alter_table("colleges") as batch:
        batch.drop_column("is_approved")
        batch.drop_column("state")
        batch.drop_column("location")
