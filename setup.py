from getpass import getpass

import bcrypt
from sqlalchemy import select

from models import Base, Session, Subject, User, engine

Base.metadata.create_all(engine)
with Session() as db:
    if db.scalar(select(User.id).where(User.role == "admin")) is None:
        if db.scalar(select(User.id).where(User.username == "admin")):
            raise SystemExit("Логин admin бос емес. Басқа дерекқорды таңдаңыз.")
        password = getpass("Әкімші құпиясөзі: ")
        if len(password) < 8 or len(password.encode()) > 72:
            raise SystemExit("Құпиясөз: кемінде 8 таңба, ең көбі 72 байт.")
        db.add(User(full_name="Әкімші", username="admin", role="admin", class_name="",
                    password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()))
    existing = set(db.scalars(select(Subject.name)))
    for name in ("Математика", "Информатика", "Қазақ тілі", "Қазақ әдебиеті",
                 "Қазақстан тарихы", "Физика", "Ағылшын тілі"):
        if name not in existing:
            db.add(Subject(name=name))
    db.commit()
print("Дерекқор дайын.")
