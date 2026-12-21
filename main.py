import os
import secrets
from hashlib import sha256
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.middleware.sessions import SessionMiddleware
from werkzeug.security import check_password_hash

from existing_auth import existing, verify_native
from models import Base, Grade, SchoolGroup, Session, Subject, User, engine
from schemas import (
    Account, AccountEdit, AccountRead, Credentials, GradeEdit, GradeInput, GradeRead, GroupInput,
    StudentPage, SubjectAssignment, SubjectInput, SubjectRead,
)

ROOT = Path(__file__).resolve().parent
script_version = sha256((ROOT / "static" / "app.js").read_bytes()).hexdigest()[:12]
demo = os.getenv("GRADETRACK_DEMO") == "1"
key_file = ROOT / (".session-key-demo" if demo else ".session-key")
try:
    with key_file.open("x", encoding="ascii") as file:
        file.write(secrets.token_hex(32))
except FileExistsError:
    pass

secret = key_file.read_text(encoding="ascii")
@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with Session.begin() as db:
        if existing.active:
            found = dict(db.execute(select(User.username, User.role)
                .where(User.username.in_(existing.actor_roles))).all())
            if found != existing.actor_roles:
                raise RuntimeError("A configured synthetic actor or role is unavailable.")
        current = {name.casefold() for name in db.scalars(select(SchoolGroup.name))}
        for name in db.scalars(select(User.class_name).where(User.role == "student", User.class_name != "").distinct()):
            if name.casefold() not in current:
                db.add(SchoolGroup(name=name))
                current.add(name.casefold())
    yield


app = FastAPI(title="GradeTrack API", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=secret, same_site="lax",
                   session_cookie="gradetrack_demo" if demo else "gradetrack",
                   https_only=os.getenv("RENDER") == "true" and os.getenv("GRADETRACK_PUBLIC_SHOWCASE") == "1")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/token", auto_error=False)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(env=Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True))


def database():
    with Session() as db:
        yield db


def viewer(request: Request, bearer=Depends(oauth2), db=Depends(database)):
    raw = bearer or request.session.get("access_token")
    if raw:
        try:
            claims = jwt.decode(raw, secret, algorithms=["HS256"], options={"require": ["sub", "exp"]})
            if claims.get("login_scope") == existing.scope(secret):
                user = db.get(User, int(claims["sub"]))
                if user and (not existing.active or existing.permits(user)):
                    return user
        except (jwt.InvalidTokenError, ValueError):
            pass
    if bearer:
        raise HTTPException(401, "Токен жарамсыз.", headers={"WWW-Authenticate": "Bearer"})
    return None


def roles(*allowed):
    def check(user=Depends(viewer)):
        if not user:
            raise HTTPException(401, "Жүйеге кіріңіз.")
        if user.role not in allowed:
            raise HTTPException(403, "Рұқсат жоқ.")
        return user
    return check


admin = roles("admin")
staff = roles("teacher", "admin")
member = roles("student", "teacher", "admin")


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": [
        {key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()
    ]})


def csrf(request: Request, supplied: str = Header("", alias="X-CSRF-Token"), bearer=Depends(oauth2)):
    if bearer and request.url.path not in ("/api/login", "/api/logout"):
        # Рөл тексерісі JWT-ны бөлек тексереді.
        return
    expected = request.session.get("csrf", "")
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        raise HTTPException(403, "Бетті жаңартып, қайта көріңіз.")


def token(request):
    return request.session.setdefault("csrf", secrets.token_hex(32))


def save(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Бұл атау қолданылып тұр немесе деректер басқа жазбамен байланысты.")


def require_record(db, model, record_id):
    record = db.get(model, record_id)
    if record is None:
        raise HTTPException(404, "Жазба табылмады.")
    return record


def account_json(user):
    return {key: getattr(user, key) for key in ("id", "full_name", "username", "role", "class_name")}


def subject_json(subject):
    return {"id": subject.id, "name": subject.name, "teacher_id": subject.teacher_id}


def grade_rows(db, user, student_id=None, subject_id=None, limit=None, class_name=None,
               start=None, end=None):
    stmt = select(Grade, Subject.name, User.full_name).join(Subject, Grade.subject_id == Subject.id).outerjoin(User, Grade.teacher_id == User.id)
    if user.role == "student":
        if student_id is not None and student_id != user.id:
            raise HTTPException(403, "Рұқсат жоқ.")
        student_id = user.id
    if user.role == "teacher":
        stmt = stmt.where(Subject.teacher_id == user.id)
    if student_id is not None:
        stmt = stmt.where(Grade.student_id == student_id)
    if subject_id is not None:
        stmt = stmt.where(Grade.subject_id == subject_id)
    if class_name is not None:
        pupils = select(User.id).where(User.role == "student", User.class_name == class_name)
        stmt = stmt.where(Grade.student_id.in_(pupils))
    if start is not None:
        stmt = stmt.where(Grade.grade_date >= start)
    if end is not None:
        stmt = stmt.where(Grade.grade_date <= end)
    stmt = stmt.order_by(Grade.grade_date.desc(), Grade.id.desc()).limit(limit)
    return [
        {"id": g.id, "student_id": g.student_id, "subject_id": g.subject_id, "subject_name": subject,
         "teacher_name": teacher, "value": g.value, "comment": g.comment, "grade_date": g.grade_date}
        for g, subject, teacher in db.execute(stmt)
    ]


def allowed_subject(db, user, subject_id):
    subject = require_record(db, Subject, subject_id)
    if user.role == "teacher" and subject.teacher_id != user.id:
        raise HTTPException(403, "Бұл пән сізге бекітілмеген.")
    return subject


@app.get("/api/session")
def session_info(request: Request, user=Depends(viewer)):
    return {"csrf": token(request), "user": account_json(user) if user else None}


def authenticate(db, username, password):
    if existing.active:
        bound = existing.resolve(username, password, verify_native) if len(password) <= 256 else None
        if bound:
            actor = db.scalar(select(User).where(User.username == bound.actor, User.role == bound.role))
            if actor is not None:
                return actor
        raise HTTPException(401, "Логин немесе құпиясөз қате.", headers={"WWW-Authenticate": "Bearer"})
    # An optional PRIVATE owner alias authenticates only into the synthetic showcase,
    # without importing the local account database or listing the alias to demo users.
    if os.getenv("GRADETRACK_PUBLIC_SHOWCASE") == "1":
        owner = os.getenv("GRADETRACK_OWNER_LOGIN", "")
        verifier = os.getenv("GRADETRACK_OWNER_BCRYPT", "")
        if owner and verifier and not owner.startswith("demo_") and username == owner:
            try:
                ok = len(password.encode()) <= 72 and bcrypt.checkpw(password.encode(), verifier.encode())
            except ValueError:
                ok = False
            if not ok:
                raise HTTPException(401, "Логин немесе құпиясөз қате.")
            return db.scalars(select(User).where(User.username == "demo_admin")).one()
    user = db.scalar(select(User).where(User.username == username))
    valid = False
    if user:
        try:
            if user.password_hash.startswith(("$2y$", "$2b$", "$2a$")):
                valid = bcrypt.checkpw(password.encode()[:72], user.password_hash.encode())
            elif user.password_hash.startswith(("scrypt:", "pbkdf2:")):
                valid = check_password_hash(user.password_hash, password)
        except ValueError:
            pass
    if not valid:
        raise HTTPException(401, "Логин немесе құпиясөз қате.", headers={"WWW-Authenticate": "Bearer"})
    return user


def access_token(user):
    claims = {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(hours=8)}
    if existing.active:
        claims["login_scope"] = existing.scope(secret)
    return jwt.encode(claims, secret, algorithm="HS256")


@app.post("/api/token")
def issue_token(data: OAuth2PasswordRequestForm = Depends(), db=Depends(database)):
    user = authenticate(db, data.username, data.password)
    return {"access_token": access_token(user), "token_type": "bearer"}


@app.post("/api/login", dependencies=[Depends(csrf)])
def login(data: Credentials, request: Request, db=Depends(database)):
    user = authenticate(db, data.username, data.password)
    request.session.clear()
    request.session["access_token"] = access_token(user)
    return account_json(user)


@app.post("/api/logout", dependencies=[Depends(csrf)])
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/statistics")
def statistics(db=Depends(database)):
    return {
        "students": db.scalar(select(func.count()).select_from(User).where(User.role == "student")),
        "subjects": db.scalar(select(func.count()).select_from(Subject)),
        "grades": db.scalar(select(func.count()).select_from(Grade)),
    }


@app.get("/api/students", response_model=StudentPage)
def students(search: str = Query("", max_length=120), class_name: str = Query("", max_length=30),
             page: int = Query(1, ge=1, le=100000), user=Depends(staff), db=Depends(database)):
    stmt = select(User).where(User.role == "student", User.full_name.contains(search, autoescape=True))
    if class_name:
        stmt = stmt.where(User.class_name == class_name)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(User.full_name, User.id).offset((page - 1) * 20).limit(20))
    return {"items": [account_json(item) for item in items], "page": page, "total": total}


@app.get("/api/grades", response_model=list[GradeRead])
def grades(student_id: int | None = Query(None, gt=0), subject_id: int | None = Query(None, gt=0),
           start: date | None = None, end: date | None = None,
           user=Depends(member), db=Depends(database)):
    if start and end and start > end:
        raise HTTPException(422, "Күндер аралығын тексеріңіз.")
    if subject_id is not None:
        allowed_subject(db, user, subject_id)
    return grade_rows(db, user, student_id, subject_id, start=start, end=end)


@app.get("/api/groups")
def groups(user=Depends(staff), db=Depends(database)):
    return list(db.scalars(select(SchoolGroup.name).order_by(SchoolGroup.name)))


@app.post("/api/groups", status_code=201, dependencies=[Depends(csrf)])
def create_group(data: GroupInput, user=Depends(admin), db=Depends(database)):
    if any(name.casefold() == data.name.casefold() for name in db.scalars(select(SchoolGroup.name))):
        raise HTTPException(409, "Бұл топ бұрыннан бар.")
    db.add(SchoolGroup(name=data.name))
    save(db)
    return data


@app.get("/api/journal")
def journal(class_name: str = Query(min_length=1, max_length=30),
            subject_id: int = Query(gt=0), user=Depends(staff), db=Depends(database)):
    allowed_subject(db, user, subject_id)
    require_record(db, SchoolGroup, class_name)
    pupils = db.scalars(select(User).where(User.role == "student", User.class_name == class_name)
                       .order_by(User.full_name, User.id))
    return {"students": [{"id": pupil.id, "full_name": pupil.full_name} for pupil in pupils],
            "grades": grade_rows(db, user, subject_id=subject_id, class_name=class_name)}


@app.post("/api/grades", status_code=201, dependencies=[Depends(csrf)])
def add_grade(data: GradeInput, user=Depends(staff), db=Depends(database)):
    allowed_subject(db, user, data.subject_id)
    if require_record(db, User, data.student_id).role != "student":
        raise HTTPException(422, "Оқушыны таңдаңыз.")
    grade = Grade(**data.model_dump(), teacher_id=user.id,
                  grade_date=datetime.now(timezone(timedelta(hours=5))).date())
    db.add(grade)
    save(db)
    return {"id": grade.id}


@app.patch("/api/grades/{record_id}", dependencies=[Depends(csrf)])
@app.delete("/api/grades/{record_id}", dependencies=[Depends(csrf)])
def change_grade(record_id: int, request: Request, data: GradeEdit | None = None,
                 user=Depends(staff), db=Depends(database)):
    grade = require_record(db, Grade, record_id)
    allowed_subject(db, user, grade.subject_id)
    if request.method == "DELETE":
        db.delete(grade)
    else:
        if data is None:
            raise HTTPException(422, "Бағаны енгізіңіз.")
        grade.value, grade.comment = data.value, data.comment
    save(db)
    return {"ok": True}


@app.get("/api/subjects", response_model=list[SubjectRead])
def subjects(user=Depends(member), db=Depends(database)):
    stmt = select(Subject).order_by(Subject.name)
    if user.role == "teacher":
        stmt = stmt.where(Subject.teacher_id == user.id)
    return [subject_json(item) for item in db.scalars(stmt)]


def validate_subject_teacher(db, teacher_id):
    if teacher_id is not None and require_record(db, User, teacher_id).role != "teacher":
        raise HTTPException(422, "Мұғалімді таңдаңыз.")


@app.post("/api/subjects", status_code=201, dependencies=[Depends(csrf)], response_model=SubjectRead)
@app.put("/api/subjects/{record_id}", dependencies=[Depends(csrf)], response_model=SubjectRead)
def save_subject(data: SubjectInput, record_id: int | None = None, user=Depends(admin), db=Depends(database)):
    validate_subject_teacher(db, data.teacher_id)
    subject = require_record(db, Subject, record_id) if record_id else Subject()
    subject.name, subject.teacher_id = data.name, data.teacher_id
    db.add(subject)
    save(db)
    return subject_json(subject)


@app.patch("/api/subjects/{record_id}/teacher", dependencies=[Depends(csrf)], response_model=SubjectRead)
def assign_teacher(record_id: int, data: SubjectAssignment, user=Depends(admin), db=Depends(database)):
    subject = require_record(db, Subject, record_id)
    validate_subject_teacher(db, data.teacher_id)
    subject.teacher_id = data.teacher_id
    save(db)
    return subject_json(subject)


@app.delete("/api/subjects/{record_id}", dependencies=[Depends(csrf)])
def delete_subject(record_id: int, user=Depends(admin), db=Depends(database)):
    db.delete(require_record(db, Subject, record_id))
    save(db)
    return {"ok": True}


@app.get("/api/users", response_model=list[AccountRead])
def users(user=Depends(admin), db=Depends(database)):
    return [account_json(item) for item in db.scalars(select(User).order_by(User.full_name))]


@app.post("/api/users", status_code=201, dependencies=[Depends(csrf)], response_model=AccountRead)
def create_user(data: Account, user=Depends(admin), db=Depends(database)):
    if data.role == "student" and not db.get(SchoolGroup, data.class_name):
        raise HTTPException(422, "Оқушының тобын таңдаңыз.")
    record = User(**data.model_dump(exclude={"password"}),
                  password_hash=bcrypt.hashpw(data.password.encode(), bcrypt.gensalt()).decode())
    db.add(record)
    save(db)
    return account_json(record)


@app.patch("/api/users/{record_id}", dependencies=[Depends(csrf)], response_model=AccountRead)
def edit_user(record_id: int, data: AccountEdit, user=Depends(admin), db=Depends(database)):
    record = require_record(db, User, record_id)
    if record.role == "admin" or (
            os.getenv("GRADETRACK_PUBLIC_SHOWCASE") == "1"
            and record.username in ("demo_teacher", "demo_student")
            and (data.password or data.role != record.role)):
        raise HTTPException(403, "Бұл демонстрациялық тіркелгі қорғалған.")
    if data.role == "student" and (data.class_name is not None or record.role != "student"):
        if not db.get(SchoolGroup, data.class_name or record.class_name):
            raise HTTPException(422, "Оқушының тобын таңдаңыз.")
        if data.class_name is not None:
            record.class_name = data.class_name
    if data.role != "teacher":
        for subject in db.scalars(select(Subject).where(Subject.teacher_id == record.id)):
            subject.teacher_id = None
    record.role = data.role
    if data.password:
        record.password_hash = bcrypt.hashpw(data.password.encode(), bcrypt.gensalt()).decode()
    save(db)
    return account_json(record)


@app.delete("/api/users/{record_id}", dependencies=[Depends(csrf)])
def delete_user(record_id: int, user=Depends(admin), db=Depends(database)):
    record = require_record(db, User, record_id)
    if record.role == "admin":
        raise HTTPException(403, "Әкімші тіркелгісі қорғалған.")
    db.delete(record)
    save(db)
    return {"ok": True}


@app.get("/")
@app.get("/{page}", include_in_schema=False)
def site(request: Request, page: str = "home", user=Depends(viewer), db=Depends(database)):
    if page == "dashboard":
        target = {"teacher": "/teacher", "admin": "/admin"}.get(user.role) if user else "/login"
        if target:
            return RedirectResponse(target)
    if page in ("dashboard", "teacher", "students", "subjects", "admin", "demo") and not user:
        return RedirectResponse("/login")
    if page in ("teacher", "students", "demo") and user.role not in ("teacher", "admin"):
        raise HTTPException(403, "Рұқсат жоқ.")
    if page == "admin" and user.role != "admin":
        raise HTTPException(403, "Рұқсат жоқ.")

    titles = {"home": "Басты бет", "login": "Жүйеге кіру", "dashboard": "Менің үлгерімім",
              "teacher": "Баға қою", "students": "Оқушылар", "subjects": "Пәндер",
              "admin": "Басқару панелі", "demo": "API көрмесі"}
    if page not in titles:
        raise HTTPException(404, "Бет табылмады.")
    return templates.TemplateResponse(request, "site.html.jinja", {
        "page": page, "title": titles[page], "user": user, "csrf": token(request), "demo": demo,
        "script_version": script_version, "public_showcase": os.getenv("GRADETRACK_PUBLIC_SHOWCASE") == "1",
    })
