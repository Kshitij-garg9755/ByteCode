"""Add richer study notes and per-test submission verdicts.

Revision ID: 0008_learning_and_judge_detail
Revises: 0007_student_accounts_and_notes
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_learning_and_judge_detail"
down_revision = "0007_student_accounts_and_notes"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    notes_columns = {column["name"] for column in sa.inspect(bind).get_columns("student_question_notes")}
    with op.batch_alter_table("student_question_notes") as batch:
        if "key_intuition" not in notes_columns:
            batch.add_column(sa.Column("key_intuition", sa.Text(), nullable=False, server_default=""))
        if "saved_code" not in notes_columns:
            batch.add_column(sa.Column("saved_code", sa.Text(), nullable=False, server_default=""))
    submission_columns = {column["name"] for column in sa.inspect(bind).get_columns("coding_submissions")}
    if "results_json" not in submission_columns:
        with op.batch_alter_table("coding_submissions") as batch:
            batch.add_column(sa.Column("results_json", sa.Text(), nullable=False, server_default="[]"))


def downgrade():
    with op.batch_alter_table("coding_submissions") as batch:
        batch.drop_column("results_json")
    with op.batch_alter_table("student_question_notes") as batch:
        batch.drop_column("saved_code")
        batch.drop_column("key_intuition")
