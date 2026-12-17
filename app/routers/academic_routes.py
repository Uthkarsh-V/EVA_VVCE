"""Academic Innovation Routes: Universal Study Guides, Student Achievements & Awards, arXiv Research & Templates."""

import html
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ExamSchedule, Notice, StudentAchievement, StudyMaterial, Subject, UniversalStudyGuide, User
from app.schemas import AchievementCreateRequest, ArxivSearchRequest
from app.security.auth import get_current_user, require_roles
from app.security.rbac import build_rbac_context
from app.services.achievements import get_awards_leaderboard, submit_achievement
from app.services.research import get_conference_templates, search_arxiv
from app.services.study_guide import (
    approve_universal_guide,
    generate_universal_guide_for_subject,
)

router = APIRouter(prefix="/api/academic", tags=["Academic Features"])


@router.get("/materials")
def list_materials(
    subject_code: str | None = None,
    _current_user: User = Depends(require_roles("student", "staff", "management")),
    db: Session = Depends(get_db),
):
    q = db.query(StudyMaterial)
    if subject_code:
        q = q.filter(StudyMaterial.subject_code == subject_code)
    rows = q.order_by(StudyMaterial.subject_code, StudyMaterial.section).all()
    return {
        "materials": [
            {
                "id": m.id,
                "subject_code": m.subject_code,
                "section": m.section,
                "title": m.title,
                "material_type": m.material_type,
                "uploaded_by": m.uploaded_by_name,
                "topics": json.loads(m.topics_json or "[]"),
                "content": m.content,
            }
            for m in rows
        ]
    }


@router.get("/universal-guides")
def list_universal_guides(
    current_user: User = Depends(require_roles("student", "staff", "management")),
    db: Session = Depends(get_db),
):
    q = db.query(UniversalStudyGuide)
    # Students only see senior-professor-approved Universal Guides
    if current_user.role == "student":
        q = q.filter(UniversalStudyGuide.status == "approved")
    rows = q.order_by(UniversalStudyGuide.subject_code).all()
    return {
        "guides": [
            {
                "id": g.id,
                "subject_code": g.subject_code,
                "subject_name": g.subject_name,
                "merged_from_sections": g.merged_from_sections,
                "study_guide_md": g.study_guide_md,
                "ppt_outline": json.loads(g.ppt_outline_json or "[]"),
                "question_bank": json.loads(g.question_bank_json or "[]"),
                "status": g.status,
                "approved_by": g.approved_by_name,
            }
            for g in rows
        ]
    }


@router.post("/universal-guides/generate/{subject_code}")
def generate_guide(
    subject_code: str,
    _current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    try:
        g = generate_universal_guide_for_subject(db, subject_code)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": g.id, "subject_code": g.subject_code, "status": g.status}


@router.post("/universal-guides/{guide_id}/approve")
def approve_guide(
    guide_id: int,
    approve: bool = True,
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    try:
        g = approve_universal_guide(db, guide_id, current_user, approve=approve)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": g.id, "subject_code": g.subject_code, "status": g.status, "approved_by": g.approved_by_name}


@router.get("/achievements")
def list_achievements(
    current_user: User = Depends(require_roles("student", "staff", "management")),
    db: Session = Depends(get_db),
):
    if current_user.role == "student":
        own = (
            db.query(StudentAchievement)
            .filter(StudentAchievement.student_usn == current_user.usn)
            .order_by(StudentAchievement.created_at.desc())
            .all()
        )
    else:
        own = db.query(StudentAchievement).order_by(StudentAchievement.created_at.desc()).all()

    board = get_awards_leaderboard(db)
    return {
        "entries": [
            {
                "id": a.id,
                "student_usn": a.student_usn,
                "student_name": a.student_name,
                "title": a.title,
                "category": a.category,
                "level": a.level,
                "description": a.description,
                "evidence_url": a.evidence_url,
                "points": a.points,
                "status": a.status,
                "verified_by": a.verified_by_name,
            }
            for a in own
        ],
        **board,
    }


@router.post("/achievements")
def create_achievement(
    payload: AchievementCreateRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    item = submit_achievement(
        db,
        current_user,
        title=payload.title,
        category=payload.category,
        level=payload.level,
        description=payload.description,
        evidence_url=payload.evidence_url,
    )
    return {"id": item.id, "status": item.status, "message": "Submitted for staff verification."}


@router.post("/research/arxiv")
def research_arxiv(
    payload: ArxivSearchRequest,
    _current_user: User = Depends(get_current_user),
):
    return search_arxiv(payload.query, payload.max_results)


@router.get("/research/templates")
def research_templates(_current_user: User = Depends(get_current_user)):
    return {"templates": get_conference_templates()}


@router.get("/universal-guides/{guide_id}/slides", response_class=HTMLResponse)
def export_guide_slides_html(
    guide_id: int,
    current_user: User = Depends(require_roles("student", "staff", "management")),
    db: Session = Depends(get_db),
):
    guide = db.query(UniversalStudyGuide).filter(UniversalStudyGuide.id == guide_id).first()
    if not guide:
        raise HTTPException(status_code=404, detail="Universal study guide not found.")
    if current_user.role == "student" and guide.status != "approved":
        raise HTTPException(status_code=403, detail="Guide is awaiting Senior-Most Professor approval.")

    slides = json.loads(guide.ppt_outline_json or "[]")
    slide_blocks = []
    for s in slides:
        bullets = "".join(f"<li>{html.escape(b)}</li>" for b in s.get("bullets", []))
        slide_blocks.append(
            f'<section class="slide"><div class="num">Slide {s.get("slide_no", "")}</div>'
            f'<h2>{html.escape(s.get("title", ""))}</h2><ul>{bullets}</ul></section>'
        )
    doc_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{html.escape(guide.subject_code)} Universal Deck</title>
<style>
body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;padding:28px;margin:0}}
.bar{{max-width:920px;margin:0 auto 20px;display:flex;justify-content:space-between;align-items:center}}
.slide{{max-width:920px;margin:0 auto 22px;background:#1e293b;border:1px solid #334155;border-radius:16px;padding:34px;min-height:240px}}
.num{{color:#38bdf8;font-weight:700;font-size:13px;text-transform:uppercase;margin-bottom:8px}}
h2{{margin:0 0 14px;color:#fff}} ul{{line-height:1.75;font-size:17px}}
button{{padding:9px 16px;border:none;border-radius:8px;background:#2563eb;color:#fff;font-weight:700;cursor:pointer}}
@media print{{.bar button{{display:none}}body{{background:#fff;color:#0f172a}}.slide{{background:#fff;border:1px solid #cbd5e1;page-break-after:always}}h2{{color:#0f172a}}}}
</style></head><body>
<div class="bar"><div><strong>{html.escape(guide.subject_code)} — {html.escape(guide.subject_name)}</strong> (Sections {html.escape(guide.merged_from_sections)})</div>
<button onclick="window.print()">Print / Export PDF Slides</button></div>
{''.join(slide_blocks)}</body></html>"""
    return HTMLResponse(content=doc_html)


@router.get("/search")
def global_rbac_search(
    q: str = Query(..., min_length=1, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Global Command-Palette search strictly filtered by user RBAC namespaces."""
    ctx = build_rbac_context(current_user)
    ql = q.strip().lower()
    results = []

    for s in db.query(Subject).all():
        if ql in s.code.lower() or ql in s.name.lower() or ql in (s.syllabus_json or "").lower():
            results.append({"kind": "subject", "title": f"{s.code} — {s.name}", "subtitle": f"{s.credits} Credits • {s.lead_faculty_name}", "tab": "portal"})

    for n in db.query(Notice).filter(Notice.namespace.in_(ctx.allowed_doc_namespaces)).all():
        if ql in n.title.lower() or ql in n.body.lower():
            results.append({"kind": "notice", "title": n.title, "subtitle": f"Notice • {n.category} ({n.namespace})", "tab": "portal"})

    for e in db.query(ExamSchedule).all():
        if ql in e.subject_code.lower() or ql in e.subject_name.lower() or ql in e.exam_type.lower():
            results.append({"kind": "exam", "title": f"{e.exam_type}: {e.subject_code} ({e.exam_date})", "subtitle": f"{e.start_time}–{e.end_time} • {e.room}", "tab": "portal"})

    if current_user.role in {"student", "staff", "management"}:
        gq = db.query(UniversalStudyGuide)
        if current_user.role == "student":
            gq = gq.filter(UniversalStudyGuide.status == "approved")
        for g in gq.all():
            if ql in g.subject_code.lower() or ql in g.subject_name.lower():
                results.append({"kind": "guide", "title": f"Universal Guide: {g.subject_code}", "subtitle": f"{g.subject_name} ({g.status})", "tab": "guides"})

    return {"query": q, "results": results[:12]}
