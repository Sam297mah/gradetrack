from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=1, max_length=255, repr=False)


class Account(Credentials):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,50}$")
    full_name: str = Field(min_length=1, max_length=120)
    class_name: str = Field(default="", max_length=30)
    role: Literal["student", "teacher"] = "student"

    @field_validator("full_name", "class_name", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        if len(value) < 8 or len(value.encode()) > 72:
            raise ValueError("Құпиясөз: кемінде 8 таңба, ең көбі 72 байт.")
        return value


class SubjectAssignment(BaseModel):
    teacher_id: int | None = Field(gt=0)


class SubjectInput(SubjectAssignment):
    name: str = Field(min_length=1, max_length=100)
    teacher_id: int | None = Field(default=None, gt=0)

    @field_validator("name", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class GradeEdit(BaseModel):
    value: int = Field(ge=2, le=5)
    comment: str = Field(default="", max_length=500)


class GradeInput(GradeEdit):
    student_id: int = Field(gt=0)
    subject_id: int = Field(gt=0)


class AccountEdit(BaseModel):
    role: Literal["student", "teacher"]
    class_name: str | None = Field(None, max_length=30)
    password: str | None = Field(None, repr=False)

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        return Account.password_length(value) if value is not None else None


class GroupInput(BaseModel):
    name: str = Field(min_length=1, max_length=30)

    @field_validator("name", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class AccountRead(BaseModel):
    id: int
    full_name: str
    username: str
    role: Literal["student", "teacher", "admin"]
    class_name: str


class StudentPage(BaseModel):
    items: list[AccountRead]
    page: int
    total: int


class SubjectRead(SubjectInput):
    id: int


class GradeRead(GradeInput):
    id: int
    subject_name: str
    teacher_name: str | None
    grade_date: date
