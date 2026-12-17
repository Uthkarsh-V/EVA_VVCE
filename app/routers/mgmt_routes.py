"""Management Tier Routes: Read-Only Aggregated Analytics, NBA/NAAC Report, Timetable Generator, Audit Logs."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, User
from app.schemas import TimetableGenerateRequest
from app.security.auth import require_roles
from app.security.rbac import log_audit_event
from app.services.analytics import generate_nba_naac_report, get_management_analytics
from app.services.timetable_gen import generate_clash_free_timetable

router = APIRouter(prefix="/api/management", tags=["Management Tier"])


@router.get("/analytics")
def management_analytics(
    _current_user: User = Depends(require_roles("management")),
    db: Session = Depends(get_db),
):
    return get_management_analytics(db)


@router.get("/accreditation-report")
def accreditation_report(
    _current_user: User = Depends(require_roles("management")),
    db: Session = Depends(get_db),
):
    return generate_nba_naac_report(db)


@router.post("/timetable/generate")
def run_timetable_generator(
    payload: TimetableGenerateRequest,
    current_user: User = Depends(require_roles("management", "staff")),
    db: Session = Depends(get_db),
):
    result = generate_clash_free_timetable(
        db,
        sections=payload.sections,
        leave_faculty=payload.leave_faculty,
        prioritize_lagging=payload.prioritize_lagging,
    )
    log_audit_event(
        db,
        user=current_user,
        action="timetable_generate",
        namespace_requested="management_analytics",
        namespaces_allowed=["management_analytics"],
        intent="timetable_generate",
        route_taken="timetable_generator",
        detail=f"Batch={result['batch_id']} Clashes={result['clash_count']} Leave={payload.leave_faculty}",
    )
    return result


@router.get("/audit-logs")
def view_audit_logs(
    limit: int = 50,
    _current_user: User = Depends(require_roles("management")),
    db: Session = Depends(get_db),
):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "logs": [
            {
                "id": r.id,
                "username": r.username,
                "role": r.role,
                "action": r.action,
                "namespace_requested": r.namespace_requested,
                "namespaces_allowed": r.namespaces_allowed,
                "intent": r.intent,
                "route_taken": r.route_taken,
                "rbac_status": r.rbac_status,
                "detail": r.detail,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
