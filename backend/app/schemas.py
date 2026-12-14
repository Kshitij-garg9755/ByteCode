from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    college_id: int | None = Field(default=None, gt=0)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    roll_number: str | None
    branch: str | None
    semester: str | None
    batch: str | None
    college_id: int
    is_active: bool
    avatar_filename: str | None = None

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class StudentSignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    roll_number: str = Field(min_length=1, max_length=40)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    college_id: int = Field(gt=0)
    confirm_password: str = Field(min_length=10, max_length=128)
    branch: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)
    batch: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("roll_number")
    @classmethod
    def normalize_roll_number(cls, value: str) -> str:
        return value.strip().upper()

class StudentQuestionNoteIn(BaseModel):
    approach: str = Field(default="", max_length=10000)
    key_intuition: str = Field(default="", max_length=10000)
    edge_cases: str = Field(default="", max_length=10000)
    complexity: str = Field(default="", max_length=2000)
    reminders: str = Field(default="", max_length=5000)
    saved_code: str = Field(default="", max_length=100000)

class QuestionIn(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    topic: str = Field(min_length=2, max_length=80)
    difficulty: str = "Medium"
    statement: str = ""
    input_format: str = ""
    output_format: str = ""
    constraints: str = ""
    examples: list[dict] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    solution_python: str = ""
    solution_java: str = ""
    solution_cpp: str = ""
    approach: str = ""
    hints: list[str] = Field(default_factory=list, max_length=5)
    editorial: str = Field(default="", max_length=20000)
    time_complexity: str = ""
    space_complexity: str = ""
    is_published: bool = True

    @field_validator("difficulty")
    @classmethod
    def valid_difficulty(cls, value: str) -> str:
        normalized = value.title()
        if normalized not in {"Easy", "Medium", "Hard"}:
            raise ValueError("difficulty must be Easy, Medium, or Hard")
        return normalized

class ProgressIn(BaseModel):
    status: str = "pending"
    code_python: str = ""
    code_java: str = ""
    code_cpp: str = ""
    note: str = ""

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in {"pending", "solved", "revision"}:
            raise ValueError("status must be pending, solved, or revision")
        return value

class AssessmentIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    kind: str = "DSA assessment"
    description: str = ""
    duration_minutes: int = Field(default=60, ge=1, le=600)
    total_marks: float = Field(default=100, gt=0)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_published: bool = True

    @model_validator(mode="after")
    def valid_window(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self

class CollegeSettingsIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    tagline: str = Field(default="", max_length=300)
    website: str | None = None
    logo_url: str | None = None
    primary_color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    academic_session: str = Field(min_length=4, max_length=20)

class StudentCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    roll_number: str = Field(min_length=1, max_length=40)
    branch: str = Field(min_length=1, max_length=120)
    semester: str = Field(min_length=1, max_length=40)
    batch: str = Field(default="2023-27", max_length=40)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_student_email(cls, value: str) -> str:
        return value.lower()

class StudentUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: EmailStr | None = None
    roll_number: str | None = Field(default=None, min_length=1, max_length=40)
    branch: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)
    batch: str | None = Field(default=None, max_length=40)
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def normalize_update_email(cls, value: str | None) -> str | None:
        return value.lower() if value else value

class FacultyCreateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_faculty_email(cls, value: str) -> str:
        return value.lower()

class NoteIn(BaseModel):
    note: str = Field(max_length=10000)

class AttemptSaveIn(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)
    submit: bool = False

    @field_validator("answers")
    @classmethod
    def bound_answers(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 500:
            raise ValueError("answers cannot contain more than 500 entries")
        return {str(key): str(answer)[:1000] for key, answer in value.items()}

class ProctorEventIn(BaseModel):
    event_type: str = Field(pattern=r"^(tab_hidden|copy|paste|fullscreen_exit)$")
    details: dict[str, str | int | bool] = Field(default_factory=dict)

class PreferenceIn(BaseModel):
    theme: str = Field(pattern=r"^(light|dark|system)$")

class SubmissionIn(BaseModel):
    question_id: int = Field(gt=0)
    language: str = Field(pattern=r"^(python|cpp|java|javascript)$")
    source_code: str = Field(min_length=1, max_length=100_000)

class RunCodeIn(BaseModel):
    language: str = Field(pattern=r"^(python|cpp|java|javascript)$")
    source_code: str = Field(min_length=1, max_length=100_000)

class TestCaseIn(BaseModel):
    input_data: str = Field(default="", max_length=100_000)
    expected_output: str = Field(min_length=1, max_length=100_000)
    is_hidden: bool = True
    time_limit_ms: int = Field(default=2000, ge=100, le=10000)

class TestCasesIn(BaseModel):
    cases: list[TestCaseIn] = Field(min_length=1, max_length=100)

class AssessmentQuestionsIn(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=100)
