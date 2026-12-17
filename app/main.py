"""FastAPI Application Entrypoint for E.V.A (Educational Virtual Assistant)."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import (
    academic_routes,
    auth_routes,
    chat_routes,
    mgmt_routes,
    parent_routes,
    staff_routes,
    student_routes,
    survey_routes,
    system_routes,
)
from app.seed import seed_database

settings = get_settings()
BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQL tables and seed VVCE AIML pilot data on startup."""
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Role-Isolated Campus Intelligence Core for VVCE Dept. of CSE (AI & ML)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Register all API routers
app.include_router(auth_routes.router)
app.include_router(chat_routes.router)
app.include_router(student_routes.router)
app.include_router(survey_routes.router)
app.include_router(staff_routes.router)
app.include_router(mgmt_routes.router)
app.include_router(parent_routes.router)
app.include_router(academic_routes.router)
app.include_router(system_routes.router)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/health")
def health():
    from app.config import get_settings as _get_settings
    curr = _get_settings()
    return {
        "status": "ok",
        "app": curr.app_name,
        "database_backend": "sqlite" if curr.is_sqlite else "postgresql_supabase",
        "gemini_configured": bool(curr.gemini_api_key),
        "gemini_model": curr.gemini_model,
    }
