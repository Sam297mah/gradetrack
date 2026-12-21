"""Ойдан шығарылған деректермен жергілікті демонстрация."""
import argparse
import os
from datetime import date
from pathlib import Path

import bcrypt
import uvicorn

if os.getenv("GRADETRACK_PUBLIC_SHOWCASE") == "1":
    import tempfile
    private_demo_dir = Path(tempfile.gettempdir()) / "gradetrack-public-showcase-v1"
    private_demo_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = private_demo_dir / "showcase.db"
else:
    path = Path(__file__).resolve().with_name("gradetrack-demo.db")
os.environ["DATABASE_URL"] = f"sqlite:///{path.as_posix()}"
os.environ["GRADETRACK_DEMO"] = "1"

from sqlalchemy import select
from models import Base, Grade, SchoolGroup, Session, Subject, User, engine


def seed():
    Base.metadata.create_all(engine)
    with Session.begin() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            return
        password = bcrypt.hashpw(b"GradeDemo2026!", bcrypt.gensalt()).decode()
        admin = User(full_name="Демо әкімші", username="demo_admin", role="admin", password_hash=password)
        teacher = User(full_name="Демо мұғалім", username="demo_teacher", role="teacher", password_hash=password)
        pupils = [
            User(full_name=f"Демо оқушы {i}", username="demo_student" if i == 1 else f"demo_student{i}",
                 role="student", class_name="ДЕМО-101" if i <= 3 else "ДЕМО-102", password_hash=password)
            for i in range(1, 5)
        ]
        db.add_all([admin, teacher, *pupils, SchoolGroup(name="ДЕМО-101"), SchoolGroup(name="ДЕМО-102")])
        db.flush()
        subjects = [Subject(name=name, teacher_id=teacher.id) for name in ("Информатика", "Математика")]
        db.add_all(subjects)
        db.flush()
        today = date.today()
        year = today.year if today.month >= 9 else today.year - 1
        days = (date(year - 1, 10, 12), date(year, 2, 10), today)
        for i, pupil in enumerate(pupils):
            for subject in subjects:
                for j, day in enumerate(days):
                    db.add(Grade(student_id=pupil.id, subject_id=subject.id, teacher_id=teacher.id,
                                 grade_date=day, value=3 + (i + j) % 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8025)
    port = parser.parse_args().port
    seed()
    print(f"GradeTrack demo: http://127.0.0.1:{port}/login", flush=True)
    uvicorn.run("main:app", host="127.0.0.1", port=port)
