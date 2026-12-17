"""Academic Innovation Routes: Universal Study Guides, Student Achievements & Awards, arXiv Research & Templates."""

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StudentAchievement, StudyMaterial, UniversalStudyGuide, User
from app.schemas import AchievementCreateRequest, ArxivSearchRequest
from app.security.auth import get_current_user, require_roles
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
