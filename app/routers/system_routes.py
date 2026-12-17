"""System Integration Routes: In-App Supabase Connector & Website Embed Widget."""

from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import BASE_DIR, get_settings
from app.core.agent_spec import EVA_SYSTEM_SPEC
from app.core.router import process_eva_query
from app.database import SessionLocal, get_db, init_db, normalize_db_url, reconfigure_database
from app.models import AuditLog, DocumentChunk, Notice, Subject, User
from app.security.auth import require_roles
from app.seed import seed_database

router = APIRouter(tags=["System & Integrations"])


class SupabaseConnectRequest(BaseModel):
    database_url: str = Field(..., min_length=12, max_length=500)
    supabase_url: str = ""
    supabase_anon_key: str = ""


class BotpressConnectRequest(BaseModel):
    bot_id: str = Field("", max_length=120)
    webchat_url: str = Field("", max_length=500)
    webhook_secret: str = Field("", max_length=120)


class BotpressWebhookRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    query: str = Field(..., min_length=1, max_length=2000)
    persona: str = Field("auto", pattern="^(auto|teacher|friend|resource)$")


def _mask_db_url(raw_url: str) -> str:
    if raw_url.startswith("sqlite"):
        return "sqlite:///./eva_vvce.db"
    parsed = urlparse(raw_url)
    host = parsed.hostname or "postgres-host"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path or "/postgres"
    user = parsed.username or "postgres"
    return f"{parsed.scheme}://{user}:****@{host}{port}{db_name}"


def _write_env_values(updates: dict[str, str]) -> None:
    env_path = BASE_DIR / ".env"
    existing_lines: list[str] = []
    if env_path.exists():
        existing_lines = env_path.read_text(encoding="utf-8").splitlines()
    elif (BASE_DIR / ".env.example").exists():
        existing_lines = (BASE_DIR / ".env.example").read_text(encoding="utf-8").splitlines()

    seen_keys: set[str] = set()
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                seen_keys.add(k)
                continue
        new_lines.append(line)

    for k, v in updates.items():
        if k not in seen_keys:
            new_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get("/api/system/db-status")
def get_db_status(
    _current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    return {
        "backend": "sqlite" if settings.is_sqlite else "postgresql_supabase",
        "database_preview": _mask_db_url(settings.database_url),
        "supabase_url": settings.supabase_url,
        "counts": {
            "users": db.query(User).count(),
            "subjects": db.query(Subject).count(),
            "notices": db.query(Notice).count(),
            "document_chunks": db.query(DocumentChunk).count(),
            "audit_logs": db.query(AuditLog).count(),
        },
    }


@router.post("/api/system/supabase/test")
def test_supabase_connection(
    payload: SupabaseConnectRequest,
    _current_user: User = Depends(require_roles("staff", "management")),
):
    norm_url = normalize_db_url(payload.database_url)
    if not norm_url.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")):
        raise HTTPException(status_code=400, detail="Please enter a valid postgresql:// or postgres:// Supabase URI.")

    try:
        test_eng = create_engine(norm_url, connect_args={"connect_timeout": 6}, pool_pre_ping=True, future=True)
        with test_eng.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar_one()
        test_eng.dispose()
        return {"ok": True, "postgres_version": ver}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Supabase connection failed: {exc}") from exc


@router.post("/api/system/supabase/connect")
def connect_and_seed_supabase(
    payload: SupabaseConnectRequest,
    _current_user: User = Depends(require_roles("staff", "management")),
):
    norm_url = normalize_db_url(payload.database_url)
    if not norm_url.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")):
        raise HTTPException(status_code=400, detail="Please enter a valid postgresql:// or postgres:// Supabase URI.")

    try:
        test_eng = create_engine(norm_url, connect_args={"connect_timeout": 6}, pool_pre_ping=True, future=True)
        with test_eng.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar_one()
        test_eng.dispose()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not reach Supabase database: {exc}") from exc

    # Save to .env so restarts persist Supabase connection
    _write_env_values({
        "DATABASE_URL": norm_url,
        "SUPABASE_URL": payload.supabase_url.strip(),
        "SUPABASE_ANON_KEY": payload.supabase_anon_key.strip(),
    })

    # Hot-swap live engine, create all 19 SQL tables, and seed VVCE data
    new_engine = reconfigure_database(norm_url)
    init_db(new_engine)
    db = SessionLocal()
    try:
        seed_database(db)
        user_count = db.query(User).count()
        subject_count = db.query(Subject).count()
    finally:
        db.close()

    return {
        "ok": True,
        "backend": "postgresql_supabase",
        "postgres_version": ver,
        "seeded_users": user_count,
        "seeded_subjects": subject_count,
        "message": "Connected to Supabase PostgreSQL, created all tables, and seeded VVCE AIML data.",
    }


@router.get("/embed.js")
def embed_widget_script(request: Request):
    """Drop-in script to attach the E.V.A floating agent onto any external college website."""
    base_url = str(request.base_url).rstrip("/")
    js = f"""(function() {{
  if (window.__evaEmbedded) return;
  window.__evaEmbedded = true;
  var origin = "{base_url}";
  var wrap = document.createElement("div");
  wrap.style.cssText = "position:fixed;right:20px;bottom:20px;z-index:999999;font-family:system-ui,sans-serif;";
  var btn = document.createElement("button");
  btn.textContent = "E.V.A";
  btn.title = "Open E.V.A Campus Assistant";
  btn.style.cssText = "width:58px;height:58px;border-radius:50%;border:3px solid #06b6d4;background:#0f172a;color:#fff;font-weight:800;cursor:pointer;box-shadow:0 10px 28px rgba(0,0,0,0.35);";
  var frame = document.createElement("iframe");
  frame.src = origin + "/";
  frame.style.cssText = "display:none;position:fixed;right:20px;bottom:90px;width:410px;max-width:calc(100vw - 24px);height:620px;max-height:calc(100vh - 110px);border:1px solid #cbd5e1;border-radius:16px;box-shadow:0 20px 50px rgba(0,0,0,0.3);background:#fff;z-index:999999;";
  btn.onclick = function() {{
    frame.style.display = frame.style.display === "none" ? "block" : "none";
  }};
  wrap.appendChild(btn);
  document.body.appendChild(wrap);
  document.body.appendChild(frame);
}})();
"""
    return Response(content=js, media_type="application/javascript")


@router.get("/api/system/botpress/public-config")
def botpress_public_config():
    """Return non-sensitive Botpress Webchat configuration for the frontend."""
    s = get_settings()
    return {
        "enabled": bool(s.botpress_webchat_url.strip()),
        "bot_id": s.botpress_bot_id,
        "webchat_url": s.botpress_webchat_url,
    }


@router.post("/api/system/botpress/connect")
def connect_botpress(
    payload: BotpressConnectRequest,
    _current_user: User = Depends(require_roles("staff", "management")),
):
    """Save Botpress Bot ID, Webchat URL, and optional Webhook Secret into .env."""
    _write_env_values({
        "BOTPRESS_BOT_ID": payload.bot_id.strip(),
        "BOTPRESS_WEBCHAT_URL": payload.webchat_url.strip(),
        "BOTPRESS_WEBHOOK_SECRET": payload.webhook_secret.strip(),
    })
    get_settings.cache_clear()
    return {
        "ok": True,
        "enabled": bool(payload.webchat_url.strip()),
        "bot_id": payload.bot_id.strip(),
        "message": "Botpress integration updated.",
    }


@router.post("/api/botpress/webhook")
def botpress_webhook_bridge(
    payload: BotpressWebhookRequest,
    x_botpress_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """
    Botpress Cloud -> E.V.A Core Webhook Bridge.
    Routes Botpress Execute Code / Webhook calls strictly through E.V.A's RBAC Gate.
    """
    s = get_settings()
    if s.botpress_webhook_secret and x_botpress_secret != s.botpress_webhook_secret:
        raise HTTPException(status_code=401, detail="Invalid X-Botpress-Secret header.")

    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"Unknown VVCE user '{payload.username}'.")

    res = process_eva_query(db, user, payload.query, persona=payload.persona)
    return {
        "reply": res.answer,
        "intent": res.intent,
        "route_taken": res.route_taken,
        "persona_used": res.persona_used,
        "quick_replies": res.follow_ups,
        "citations": [c.model_dump() for c in res.citations],
        "rbac_blocked": res.rbac_blocked,
    }


@router.get("/api/system/agent-spec")
def get_eva_agent_spec():
    """Return E.V.A's structured System Specification (Identity, Scope, Guardrails, & Instructions)."""
    return {"name": "E.V.A — VVCE CSE (AI & ML)", "spec": EVA_SYSTEM_SPEC}
