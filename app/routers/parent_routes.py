"""Parent Loop Routes: Consent-First Multilingual Alerts (EN/KN/HI), Quiet Hours & Daily Cap."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.tools import tool_attendance_lookup, tool_fee_dues, tool_internal_marks
from app.database import get_db
from app.models import ParentAlert, ParentPreference, User
from app.schemas import ParentAlertTriggerRequest, ParentPreferenceUpdate
from app.security.auth import require_roles
from app.security.rbac import build_rbac_context
from app.services.parent_loop import dispatch_parent_alert

router = APIRouter(prefix="/api/parent", tags=["Parent WhatsApp Loop"])


@router.get("/dashboard")
def parent_dashboard(
    current_user: User = Depends(require_roles("parent", "staff", "management")),
    db: Session = Depends(get_db),
):
    if current_user.role == "parent":
        pref = db.query(ParentPreference).filter(ParentPreference.parent_user_id == current_user.id).first()
        alerts = (
            db.query(ParentAlert)
            .filter(ParentAlert.parent_user_id == current_user.id)
            .order_by(ParentAlert.created_at.desc())
            .limit(20)
            .all()
        )
        ctx = build_rbac_context(current_user)
        _, att = tool_attendance_lookup(db, ctx, "")
        _, marks = tool_internal_marks(db, ctx, "")
        _, fees = tool_fee_dues(db, ctx, "")
        return {
            "student_usn": current_user.parent_of_usn,
            "preferences": {
                "opt_in": pref.opt_in if pref else False,
                "preferred_language": pref.preferred_language if pref else "en",
                "quiet_start_hour": pref.quiet_start_hour if pref else 21,
                "quiet_end_hour": pref.quiet_end_hour if pref else 7,
                "daily_cap": pref.daily_cap if pref else 3,
                "phone": pref.phone if pref else "",
            },
            "attendance": att,
            "marks": marks,
            "fees": fees,
            "alerts": [
                {
                    "id": a.id,
                    "alert_type": a.alert_type,
                    "language": a.language,
                    "message_text": a.message_text,
                    "status": a.status,
                    "reason": a.reason,
                    "created_at": a.created_at.isoformat(),
                }
                for a in alerts
            ],
        }

    # Staff/Management summary of parent alert gateway logs
    alerts = db.query(ParentAlert).order_by(ParentAlert.created_at.desc()).limit(25).all()
    prefs = db.query(ParentPreference).all()
    return {
        "registered_parents": [
            {
                "student_usn": p.student_usn,
                "phone": p.phone,
                "opt_in": p.opt_in,
                "language": p.preferred_language,
                "quiet_hours": f"{p.quiet_start_hour:02d}:00-{p.quiet_end_hour:02d}:00",
                "daily_cap": p.daily_cap,
            }
            for p in prefs
        ],
        "alerts": [
            {
                "id": a.id,
                "student_usn": a.student_usn,
                "alert_type": a.alert_type,
                "language": a.language,
                "message_text": a.message_text,
                "status": a.status,
                "reason": a.reason,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
    }


@router.put("/preferences")
def update_preferences(
    payload: ParentPreferenceUpdate,
    current_user: User = Depends(require_roles("parent")),
    db: Session = Depends(get_db),
):
    pref = db.query(ParentPreference).filter(ParentPreference.parent_user_id == current_user.id).first()
    if not pref:
        raise HTTPException(status_code=404, detail="Parent preference profile not found.")
    pref.opt_in = payload.opt_in
    pref.preferred_language = payload.preferred_language
    pref.quiet_start_hour = payload.quiet_start_hour
    pref.quiet_end_hour = payload.quiet_end_hour
    pref.daily_cap = payload.daily_cap
    current_user.preferred_language = payload.preferred_language
    db.commit()
    return {"message": "Parent communication preferences updated.", "preferred_language": pref.preferred_language}


@router.post("/alerts/trigger")
def trigger_parent_alert(
    payload: ParentAlertTriggerRequest,
    current_user: User = Depends(require_roles("parent", "staff", "management")),
    db: Session = Depends(get_db),
):
    if current_user.role == "parent" and payload.student_usn != current_user.parent_of_usn:
        raise HTTPException(status_code=403, detail="Parent can only trigger test alerts for their linked ward.")
    try:
        alert = dispatch_parent_alert(
            db,
            actor=current_user,
            student_usn=payload.student_usn,
            alert_type=payload.alert_type,
            custom_remark=payload.custom_remark,
            simulate_hour=payload.simulate_hour,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": alert.id,
        "status": alert.status,
        "language": alert.language,
        "message_text": alert.message_text,
        "reason": alert.reason,
    }
