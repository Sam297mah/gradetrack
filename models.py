import os
from datetime import date
from pathlib import Path

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

database_file = Path(__file__).resolve().with_name("gradetrack.db")
engine = create_engine(os.getenv("DATABASE_URL") or f"sqlite:///{database_file.as_posix()}", pool_pre_ping=True)
Session = sessionmaker(engine)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))
    class_name: Mapped[str] = mapped_column(String(30), default="")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SchoolGroup(Base):
    __tablename__ = "school_groups"
    name: Mapped[str] = mapped_column(String(30), primary_key=True)


class Grade(Base):
    __tablename__ = "grades"
    __table_args__ = (CheckConstraint("value BETWEEN 2 AND 5"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    value: Mapped[int]
    comment: Mapped[str] = mapped_column(String(500), default="")
    grade_date: Mapped[date] = mapped_column(Date)
