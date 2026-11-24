"""Бұрынғы MySQL деректерін бос SQLite базасына көшіріңіз."""
import os

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session as SourceSession

from models import Base, Grade, Session, Subject, User, engine

if engine.dialect.name != "sqlite":
    raise SystemExit("Мақсатты дерекқор SQLite болуы керек.")
source = create_engine(os.getenv("LEGACY_DATABASE_URL") or
                       "mysql+pymysql://root@127.0.0.1:3306/student_progress?charset=utf8mb4")
Base.metadata.create_all(engine)
with SourceSession(source) as old, Session() as new, new.begin():
    if any(new.scalar(select(model.id).limit(1)) is not None for model in (User, Subject, Grade)):
        raise SystemExit("SQLite базасында деректер бар. Көшіру тоқтатылды.")
    for model in (User, Subject, Grade):
        fields = [column.name for column in model.__table__.columns]
        rows = old.scalars(select(model).order_by(model.id)).all()
        new.add_all(model(**{field: getattr(row, field) for field in fields}) for row in rows)
        new.flush()
        print(f"{model.__tablename__}: {len(rows)}")
