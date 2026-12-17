"""E.V.A Core Conversational Chat & Proactive Nudges Routes."""

import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.router import process_eva_query
from app.core.tools import tool_proactive_nudges
from app.database import get_db
from app.models import ChatMessage, User
from app.schemas import ChatRequest, ChatResponse
from app.security.auth import get_current_user
from app.security.rbac import build_rbac_context, log_audit_event

router = APIRouter(prefix="/api/chat", tags=["E.V.A Core Chat"])


@router.post("/ask", response_model=ChatResponse)
def ask_eva(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return process_eva_query(db, current_user, payload.query, persona=payload.persona)


@router.get("/history")
def chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(30)
        .all()
    )
    rows.reverse()
    return {
        "messages": [
            {
                "id": r.id,
                "user_query": r.user_query,
                "eva_response": r.eva_response,
                "intent": r.intent,
                "route_taken": r.route_taken,
                "citations": json.loads(r.citations_json or "[]"),
                "is_llm_fallback": r.is_llm_fallback,
                "rbac_blocked": r.rbac_blocked,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.delete("/history")
def clear_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted = db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id).delete()
    db.commit()
    ctx = build_rbac_context(current_user)
    log_audit_event(
        db,
        user=current_user,
        action="chat_history_cleared",
        namespace_requested="own_chat",
        namespaces_allowed=ctx.all_namespaces_display,
        route_taken="chat_routes",
        detail=f"Cleared {deleted} messages",
    )
    return {"deleted": deleted, "message": "Chat history cleared."}


@router.get("/nudges")
def get_nudges(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = build_rbac_context(current_user)
    summary, data = tool_proactive_nudges(db, ctx)
    return {"summary": summary, **data}
