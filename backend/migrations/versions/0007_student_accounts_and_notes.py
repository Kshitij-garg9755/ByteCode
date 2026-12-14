"""Add student avatar references and structured per-question notes.

Revision ID: 0007_student_accounts_and_notes
Revises: 0006_problem_learning_content
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_student_accounts_and_notes"
down_revision = "0006_problem_learning_content"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("avatar_filename", sa.String(length=80), nullable=True))
    op.create_table(
        "student_question_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("approach", sa.Text(), nullable=False, server_default=""),
        sa.Column("edge_cases", sa.Text(), nullable=False, server_default=""),
        sa.Column("complexity", sa.Text(), nullable=False, server_default=""),
        sa.Column("reminders", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "question_id", name="uq_student_question_note"),
    )
    op.create_index("ix_question_notes_user_updated", "student_question_notes", ["user_id", "updated_at"])


def downgrade():
    op.drop_index("ix_question_notes_user_updated", table_name="student_question_notes")
    op.drop_table("student_question_notes")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("avatar_filename")
