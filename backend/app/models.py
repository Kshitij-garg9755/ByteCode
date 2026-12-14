"""CampusPrep SQLAlchemy 2 models.

Tenant-owned rows carry college_id and use composite foreign keys where a
reference must remain inside the same college. Legacy model names and columns
remain available for the currently deployed API while services are migrated.
"""
from datetime import datetime
from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint,
                        Index, Integer, JSON, String, Text, UniqueConstraint, func, text, true)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now(), nullable=False)

class College(Base, TimestampMixin):
    __tablename__ = "colleges"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    tagline: Mapped[str] = mapped_column(String(300), default="Prepare Smarter. Practice Better. Get Placed.")
    website: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(200))
    state: Mapped[str | None] = mapped_column(String(100))
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    primary_color: Mapped[str] = mapped_column(String(7), default="#3158dd")
    secondary_color: Mapped[str] = mapped_column(String(7), default="#0f172a")
    academic_session: Mapped[str] = mapped_column(String(20), default="2026-27")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    users: Mapped[list["User"]] = relationship(back_populates="college")
    settings: Mapped["CollegeSettings | None"] = relationship(back_populates="college", cascade="all, delete-orphan", uselist=False)

class CollegeSettings(Base, TimestampMixin):
    __tablename__ = "college_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), unique=True, index=True)
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    college: Mapped[College] = relationship(back_populates="settings")

class Branch(Base, TimestampMixin):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("college_id", "name", name="uq_branch_college_name"), UniqueConstraint("college_id", "id", name="uq_branch_college_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)

class Batch(Base, TimestampMixin):
    __tablename__ = "batches"
    __table_args__ = (UniqueConstraint("college_id", "name", name="uq_batch_college_name"), UniqueConstraint("college_id", "id", name="uq_batch_college_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    start_year: Mapped[int | None] = mapped_column(Integer)
    end_year: Mapped[int | None] = mapped_column(Integer)

class Semester(Base, TimestampMixin):
    __tablename__ = "semesters"
    __table_args__ = (UniqueConstraint("college_id", "number", name="uq_semester_college_number"), UniqueConstraint("college_id", "id", name="uq_semester_college_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)

class User(Base, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("college_id", "email", name="uq_user_college_email"),
        UniqueConstraint("college_id", "roll_number", name="uq_user_college_roll"),
        UniqueConstraint("college_id", "id", name="uq_user_college_id"),
        ForeignKeyConstraint(["college_id", "branch_id"], ["branches.college_id", "branches.id"], ondelete="RESTRICT", name="fk_user_branch_tenant"),
        ForeignKeyConstraint(["college_id", "batch_id"], ["batches.college_id", "batches.id"], ondelete="RESTRICT", name="fk_user_batch_tenant"),
        ForeignKeyConstraint(["college_id", "semester_id"], ["semesters.college_id", "semesters.id"], ondelete="RESTRICT", name="fk_user_semester_tenant"),
        Index("ix_users_college_role_active", "college_id", "role", "is_active"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254), index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="student", index=True, nullable=False)
    roll_number: Mapped[str | None] = mapped_column(String(40))
    branch: Mapped[str | None] = mapped_column(String(120))
    semester: Mapped[str | None] = mapped_column(String(40))
    batch: Mapped[str | None] = mapped_column(String(40))
    branch_id: Mapped[int | None] = mapped_column(Integer)
    batch_id: Mapped[int | None] = mapped_column(Integer)
    semester_id: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    avatar_filename: Mapped[str | None] = mapped_column(String(80))
    college: Mapped[College] = relationship(back_populates="users")
    progress: Mapped[list["ProblemProgress"]] = relationship(back_populates="user", cascade="all, delete-orphan")

class DSATopic(Base, TimestampMixin):
    __tablename__ = "dsa_topics"
    __table_args__ = (UniqueConstraint("college_id", "name", name="uq_topic_college_name"), UniqueConstraint("college_id", "id", name="uq_topic_college_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

class DSAQuestion(Base, TimestampMixin):
    __tablename__ = "dsa_questions"
    __table_args__ = (
        UniqueConstraint("college_id", "slug", name="uq_question_college_slug"),
        UniqueConstraint("college_id", "id", name="uq_question_college_id"),
        ForeignKeyConstraint(["college_id", "topic_id"], ["dsa_topics.college_id", "dsa_topics.id"], ondelete="RESTRICT", name="fk_question_topic_tenant"),
        Index("ix_dsa_questions_college_published", "college_id", "is_published"),
        Index("ix_dsa_questions_college_difficulty", "college_id", "difficulty"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    slug: Mapped[str] = mapped_column(String(280), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(Text, default="", nullable=False)
    input_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    constraints: Mapped[str] = mapped_column(Text, default="", nullable=False)
    examples_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

# Backward-compatible question mapping used by existing API handlers.
class Question(Base, TimestampMixin):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("college_id", "slug", name="uq_legacy_question_college_slug"),
        UniqueConstraint("college_id", "id", name="uq_legacy_question_college_id"),
        Index("ix_questions_college_published", "college_id", "is_published"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), nullable=True, index=True)
    topic_id: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(250), index=True)
    slug: Mapped[str] = mapped_column(String(280), index=True)
    topic: Mapped[str] = mapped_column(String(100), index=True)
    difficulty: Mapped[str] = mapped_column(String(20), index=True)
    statement: Mapped[str] = mapped_column(Text, default="")
    input_format: Mapped[str] = mapped_column(Text, default="")
    output_format: Mapped[str] = mapped_column(Text, default="")
    constraints: Mapped[str] = mapped_column(Text, default="")
    examples_json: Mapped[str] = mapped_column(Text, default="[]")
    companies_json: Mapped[str] = mapped_column(Text, default="[]")
    solution_python: Mapped[str] = mapped_column(Text, default="")
    solution_java: Mapped[str] = mapped_column(Text, default="")
    solution_cpp: Mapped[str] = mapped_column(Text, default="")
    approach: Mapped[str] = mapped_column(Text, default="")
    hints_json: Mapped[str] = mapped_column(Text, default="[]", server_default=text("'[]'"), nullable=False)
    editorial: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    time_complexity: Mapped[str] = mapped_column(String(50), default="")
    space_complexity: Mapped[str] = mapped_column(String(50), default="")
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

class QuestionSolution(Base, TimestampMixin):
    __tablename__ = "question_solutions"
    __table_args__ = (UniqueConstraint("college_id", "question_id", "language", name="uq_solution_question_language"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_solution_question_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(30), nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)

class Company(Base, TimestampMixin):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("college_id", "name", name="uq_company_college_name"), UniqueConstraint("college_id", "id", name="uq_company_college_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    website: Mapped[str | None] = mapped_column(String(300))

class QuestionCompany(Base):
    __tablename__ = "question_companies"
    __table_args__ = (UniqueConstraint("college_id", "question_id", "company_id", name="uq_question_company"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_qc_question_tenant"), ForeignKeyConstraint(["college_id", "company_id"], ["companies.college_id", "companies.id"], ondelete="CASCADE", name="fk_qc_company_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    company_id: Mapped[int] = mapped_column(Integer, nullable=False)

class StudentProgress(Base, TimestampMixin):
    __tablename__ = "student_progress"
    __table_args__ = (UniqueConstraint("college_id", "user_id", "question_id", name="uq_progress_student_question"), ForeignKeyConstraint(["college_id", "user_id"], ["users.college_id", "users.id"], ondelete="CASCADE", name="fk_progress_user_tenant"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_progress_question_tenant"), Index("ix_progress_college_status", "college_id", "status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="todo", nullable=False)
    solved_at: Mapped[datetime | None] = mapped_column(DateTime)
class ProblemProgress(Base):
    """Legacy progress table retained for existing routes/data imports."""
    __tablename__ = "problem_progress"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_user_problem_progress"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    code_python: Mapped[str] = mapped_column(Text, default="")
    code_java: Mapped[str] = mapped_column(Text, default="")
    code_cpp: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    solved_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user: Mapped[User] = relationship(back_populates="progress")

class StudentQuestionNote(Base, TimestampMixin):
    __tablename__ = "student_question_notes"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_student_question_note"),
        Index("ix_question_notes_user_updated", "user_id", "updated_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    approach: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    key_intuition: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    edge_cases: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    complexity: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    reminders: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    saved_code: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)

class StudentNote(Base, TimestampMixin):
    __tablename__ = "student_notes"
    __table_args__ = (ForeignKeyConstraint(["college_id", "user_id"], ["users.college_id", "users.id"], ondelete="CASCADE", name="fk_note_user_tenant"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_note_question_tenant"), Index("ix_notes_student", "college_id", "user_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

class StudentStreak(Base, TimestampMixin):
    __tablename__ = "student_streaks"
    __table_args__ = (UniqueConstraint("college_id", "user_id", "activity_date", name="uq_streak_student_date"), ForeignKeyConstraint(["college_id", "user_id"], ["users.college_id", "users.id"], ondelete="CASCADE", name="fk_streak_user_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    activity_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

class MockTest(Base, TimestampMixin):
    __tablename__ = "mock_tests"
    __table_args__ = (UniqueConstraint("college_id", "id", name="uq_mock_test_college_id"), Index("ix_mock_tests_college_published", "college_id", "is_published"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

class Assessment(Base, TimestampMixin):
    __tablename__ = "assessments"
    __table_args__ = (UniqueConstraint("college_id", "id", name="uq_assessment_college_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(50), default="DSA assessment")
    description: Mapped[str] = mapped_column(Text, default="")
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    total_marks: Mapped[float] = mapped_column(Float, default=100)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True)

class MockTestQuestion(Base):
    __tablename__ = "mock_test_questions"
    __table_args__ = (UniqueConstraint("college_id", "mock_test_id", "question_id", name="uq_mock_question"), ForeignKeyConstraint(["college_id", "mock_test_id"], ["mock_tests.college_id", "mock_tests.id"], ondelete="CASCADE", name="fk_mtq_test_tenant"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_mtq_question_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    mock_test_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    points: Mapped[float] = mapped_column(Float, default=1, nullable=False)

class AssessmentQuestion(Base):
    __tablename__ = "assessment_questions"
    __table_args__ = (UniqueConstraint("college_id", "assessment_id", "question_id", name="uq_assessment_question"), ForeignKeyConstraint(["college_id", "assessment_id"], ["assessments.college_id", "assessments.id"], ondelete="CASCADE", name="fk_aq_assessment_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    points: Mapped[float] = mapped_column(Float, default=1)
    position: Mapped[int] = mapped_column(Integer, default=0)

class MCQQuestion(Base, TimestampMixin):
    __tablename__ = "mcq_questions"
    __table_args__ = (UniqueConstraint("college_id", "id", name="uq_mcq_college_id"), Index("ix_mcq_college_topic", "college_id", "topic"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    topic: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    correct_option: Mapped[str] = mapped_column(String(20), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)

class TestAttempt(Base, TimestampMixin):
    __tablename__ = "test_attempts"
    __table_args__ = (UniqueConstraint("college_id", "id", name="uq_attempt_college_id"), ForeignKeyConstraint(["college_id", "user_id"], ["users.college_id", "users.id"], ondelete="CASCADE", name="fk_attempt_user_tenant"), ForeignKeyConstraint(["college_id", "mock_test_id"], ["mock_tests.college_id", "mock_tests.id"], ondelete="CASCADE", name="fk_attempt_test_tenant"), Index("ix_attempts_student", "college_id", "user_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    mock_test_id: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="in_progress", nullable=False)
    score: Mapped[float | None] = mapped_column(Float)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)

class AssessmentAttempt(Base, TimestampMixin):
    __tablename__ = "assessment_attempts"
    __table_args__ = (UniqueConstraint("assessment_id", "user_id", name="uq_assessment_user_attempt"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    answers_json: Mapped[str] = mapped_column(Text, default="{}")
    score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="in_progress")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    tab_switch_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    proctoring_state: Mapped[str] = mapped_column(String(30), default="clear", server_default=text("'clear'"), nullable=False)

class ProctoringEvent(Base):
    __tablename__ = "proctoring_events"
    __table_args__ = (Index("ix_proctor_events_assessment_user", "assessment_id", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

class UserPreference(Base, TimestampMixin):
    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_preferences_user"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    theme: Mapped[str] = mapped_column(String(10), default="light", nullable=False)
    settings_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

class TestAnswer(Base):
    __tablename__ = "test_answers"
    __table_args__ = (UniqueConstraint("college_id", "attempt_id", "question_id", name="uq_test_answer"), ForeignKeyConstraint(["college_id", "attempt_id"], ["test_attempts.college_id", "test_attempts.id"], ondelete="CASCADE", name="fk_answer_attempt_tenant"), ForeignKeyConstraint(["college_id", "mcq_question_id"], ["mcq_questions.college_id", "mcq_questions.id"], ondelete="CASCADE", name="fk_answer_mcq_tenant"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    attempt_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    mcq_question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    selected_option: Mapped[str | None] = mapped_column(String(20))
    is_correct: Mapped[bool | None] = mapped_column(Boolean)

class CodingSubmission(Base, TimestampMixin):
    __tablename__ = "coding_submissions"
    __table_args__ = (ForeignKeyConstraint(["college_id", "user_id"], ["users.college_id", "users.id"], ondelete="CASCADE", name="fk_submission_user_tenant"), ForeignKeyConstraint(["college_id", "question_id"], ["dsa_questions.college_id", "dsa_questions.id"], ondelete="CASCADE", name="fk_submission_question_tenant"), Index("ix_submissions_student_created", "college_id", "user_id", "created_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(30), nullable=False)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    runtime_ms: Mapped[int | None] = mapped_column(Integer)
    memory_kb: Mapped[int | None] = mapped_column(Integer)
    score: Mapped[float | None] = mapped_column(Float)
    result_detail: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    results_json: Mapped[str] = mapped_column(Text, default="[]", server_default=text("'[]'"), nullable=False)

class CodingTestCase(Base, TimestampMixin):
    __tablename__ = "coding_test_cases"
    __table_args__ = (Index("ix_coding_cases_question", "question_id", "is_hidden"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    input_data: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_output: Mapped[str] = mapped_column(Text, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    time_limit_ms: Mapped[int] = mapped_column(Integer, default=2000, nullable=False)

class RefreshToken(Base, TimestampMixin):
    __tablename__ = "refresh_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_refresh_token_hash"), Index("ix_refresh_tokens_user_expiry", "user_id", "expires_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    replaced_by_id: Mapped[int | None] = mapped_column(ForeignKey("refresh_tokens.id", ondelete="SET NULL"))

class Announcement(Base, TimestampMixin):
    __tablename__ = "announcements"
    __table_args__ = (Index("ix_announcement_college_published", "college_id", "is_published", "published_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_college_created", "college_id", "created_at"), Index("ix_audit_actor_created", "actor_user_id", "created_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id", ondelete="SET NULL"), index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, server_default=func.now(), nullable=False)

class Bookmark(Base):
    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_user_bookmark"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class ActivityEvent(Base):
    __tablename__ = "activity_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    body: Mapped[str] = mapped_column(Text, default="")
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CampusMessage(Base, TimestampMixin):
    __tablename__ = "campus_messages"
    __table_args__ = (Index("ix_campus_message_thread", "college_id", "student_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    image_filename: Mapped[str | None] = mapped_column(String(40))
    hidden_for_student: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    deleted_for_everyone: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
