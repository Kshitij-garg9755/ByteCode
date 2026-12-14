"""Add private student-to-admin chat messages.

Revision ID: 0010_campus_chat_messages
Revises: 0009_college_tenant_metadata
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_campus_chat_messages"
down_revision = "0009_college_tenant_metadata"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "campus_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column("image_filename", sa.String(length=40), nullable=True),
        sa.Column("hidden_for_student", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("deleted_for_everyone", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_campus_messages_college_id", "campus_messages", ["college_id"])
    op.create_index("ix_campus_messages_student_id", "campus_messages", ["student_id"])
    op.create_index("ix_campus_messages_sender_id", "campus_messages", ["sender_id"])
    op.create_index("ix_campus_message_thread", "campus_messages", ["college_id", "student_id", "id"])


def downgrade():
    op.drop_index("ix_campus_message_thread", table_name="campus_messages")
    op.drop_index("ix_campus_messages_sender_id", table_name="campus_messages")
    op.drop_index("ix_campus_messages_student_id", table_name="campus_messages")
    op.drop_index("ix_campus_messages_college_id", table_name="campus_messages")
    op.drop_table("campus_messages")
