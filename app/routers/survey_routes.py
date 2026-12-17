"""Conversational Faculty Feedback Survey Routes (IonCUDOS Replacement)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FeedbackSurveySession, Subject, User
from app.schemas import SurveyReplyRequest, SurveyStartRequest
from app.security.auth import get_current_user, require_roles
from app.services.survey_engine import (
    get_obe_survey_summary,
    process_survey_reply,
    start_survey,
)

router = APIRouter(prefix="/api/surveys", tags=["Conversational Feedback Surveys"])


@router.get("/subjects")
def list_survey_subjects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subjects = db.query(Subject).order_by(Subject.code).all()
    my_sessions = []
    if current_user.usn:
        my_sessions = (
            db.query(FeedbackSurveySession)
            .filter(FeedbackSurveySession.student_usn == current_user.usn)
            .all()
        )
    status_by_subj = {s.subject_code: s.status for s in my_sessions}
    return {
        "subjects": [
            {
                "code": s.code,
                "name": s.name,
                "faculty": s.lead_faculty_name,
                "my_status": status_by_subj.get(s.code, "not_started"),
            }
            for s in subjects
        ]
    }


@router.post("/start")
def api_start_survey(
    payload: SurveyStartRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    try:
        return start_survey(db, current_user, payload.subject_code)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/reply")
def api_reply_survey(
    payload: SurveyReplyRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    try:
        return process_survey_reply(db, current_user, payload.session_id, payload.message)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/obe-summary")
def api_obe_summary(
    _current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    return {"courses": get_obe_survey_summary(db)}
