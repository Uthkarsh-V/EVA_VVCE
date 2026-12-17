"""Student & Shared Portal Routes: 7 table-stakes features + fee payment."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.tools import (
    tool_attendance_lookup,
    tool_exam_schedule,
    tool_fee_dues,
    tool_internal_marks,
    tool_notices_lookup,
    tool_syllabus_lookup,
    tool_timetable_lookup,
)
from app.database import get_db
from app.models import FeeRecord, User
from app.schemas import FeePaymentRequest
from app.security.auth import get_current_user, require_roles
from app.security.rbac import build_rbac_context, log_audit_event

router = APIRouter(prefix="/api/student", tags=["Student Tier"])


@router.get("/dashboard")
def student_dashboard(
    section: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = build_rbac_context(current_user)
    sec_query = f"section {section}" if section else ""
    _, tt = tool_timetable_lookup(db, current_user, sec_query)
    _, exams = tool_exam_schedule(db, current_user, "")
    _, att = tool_attendance_lookup(db, ctx, "")
    _, marks = tool_internal_marks(db, ctx, "")
    _, fees = tool_fee_dues(db, ctx, "")
    _, notices = tool_notices_lookup(db, ctx, "")
    _, syllabus = tool_syllabus_lookup(db, current_user, "")

    return {
        "role": current_user.role,
        "usn": current_user.usn or current_user.parent_of_usn,
        "timetable": tt,
        "exams": exams,
        "attendance": att,
        "marks": marks,
        "fees": fees,
        "notices": notices,
        "syllabus": syllabus,
    }


@router.post("/fees/pay")
def pay_fee(
    payload: FeePaymentRequest,
    current_user: User = Depends(require_roles("student", "parent")),
    db: Session = Depends(get_db),
):
    target_usn = current_user.usn if current_user.role == "student" else current_user.parent_of_usn
    fee = db.query(FeeRecord).filter(FeeRecord.id == payload.fee_id).first()
    if not fee or fee.student_usn != target_usn:
        raise HTTPException(status_code=404, detail="Fee record not found for your account.")
    if fee.status == "paid":
        return {"message": "Fee already paid.", "receipt_no": fee.receipt_no}

    fee.paid_amount = fee.amount
    fee.status = "paid"
    fee.receipt_no = f"VVCE-RCPT-{uuid.uuid4().hex[:6].upper()}"
    fee.paid_at = datetime.now(timezone.utc)
    db.commit()

    log_audit_event(
        db,
        user=current_user,
        action="fee_payment",
        namespace_requested=f"student_own:{target_usn}",
        namespaces_allowed=[f"student_own:{target_usn}"],
        intent="fee_dues",
        route_taken="scripted_tool",
        rbac_status="allowed",
        detail=f"Paid {fee.fee_type} ₹{fee.amount} Receipt={fee.receipt_no}",
    )
    return {"message": "Payment recorded successfully.", "receipt_no": fee.receipt_no, "fee_id": fee.id}
