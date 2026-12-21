"""Server-only public teaching demo. This entry point never opens a user's local DB."""
import os
os.environ["GRADETRACK_PUBLIC_SHOWCASE"] = "1"
from demo import seed
seed()
from main import app
from fastapi.responses import JSONResponse
from models import Session
from sqlalchemy import text

@app.middleware("http")
async def protect_showcase(request, call_next):
    if request.method == "DELETE":
        return JSONResponse({"detail": "Демонстрацияда жазбаларды жоюға болмайды."}, status_code=405)
    if request.url.path == "/health" and request.method in ("GET", "HEAD"):
        with Session() as db:
            db.scalar(text("SELECT 1"))
        return JSONResponse({"status": "ok"})
    return await call_next(request)
