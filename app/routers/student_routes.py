"""Student & Shared Portal Routes: 7 table-stakes features + fee payment."""

from datetime import datetime, timezone
import html
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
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


@router.get("/fees/{fee_id}/receipt", response_class=HTMLResponse)
def fee_receipt_html(
    fee_id: int,
    current_user: User = Depends(require_roles("student", "parent")),
    db: Session = Depends(get_db),
):
    target_usn = current_user.usn if current_user.role == "student" else current_user.parent_of_usn
    fee = db.query(FeeRecord).filter(FeeRecord.id == fee_id).first()
    if not fee or fee.student_usn != target_usn:
        raise HTTPException(status_code=404, detail="Fee record not found for your account.")
    if fee.status != "paid":
        raise HTTPException(status_code=400, detail="Receipt is available only for paid fees.")

    student = db.query(User).filter(User.usn == target_usn).first()
    stu_name = html.escape(student.full_name if student else target_usn or "")
    paid_str = fee.paid_at.strftime("%d %b %Y, %H:%M UTC") if fee.paid_at else "Recorded"
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>VVCE Fee Receipt - {html.escape(fee.receipt_no or '')}</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f8fafc;padding:32px;color:#0f172a}}
.sheet{{max-width:640px;margin:auto;background:#fff;border:1px solid #cbd5e1;border-radius:14px;padding:28px;box-shadow:0 10px 30px rgba(0,0,0,.06)}}
.head{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #2563eb;padding-bottom:14px;margin-bottom:18px}}
.badge{{background:#dcfce7;color:#166534;padding:4px 12px;border-radius:999px;font-weight:700;font-size:13px}}
table{{width:100%;border-collapse:collapse;margin-top:14px}}
td{{padding:10px 6px;border-bottom:1px solid #e2e8f0}}
.print-btn{{margin-top:20px;padding:10px 18px;border:none;border-radius:8px;background:#2563eb;color:#fff;font-weight:700;cursor:pointer}}
@media print{{.print-btn{{display:none}}body{{background:#fff;padding:0}}.sheet{{box-shadow:none;border:none}}}}
</style></head><body><div class="sheet">
<div class="head"><div><h2 style="margin:0">Vidyavardhaka College of Engineering</h2><div style="color:#64748b;font-size:13px">Dept. of CSE (AI &amp; ML) • Official E-Receipt</div></div><span class="badge">PAID</span></div>
<table>
<tr><td><strong>Receipt No</strong></td><td><code>{html.escape(fee.receipt_no or 'N/A')}</code></td></tr>
<tr><td><strong>Student Name</strong></td><td>{stu_name}</td></tr>
<tr><td><strong>USN</strong></td><td><code>{html.escape(fee.student_usn)}</code></td></tr>
<tr><td><strong>Academic Year</strong></td><td>{html.escape(fee.academic_year)}</td></tr>
<tr><td><strong>Fee Particulars</strong></td><td>{html.escape(fee.fee_type)}</td></tr>
<tr><td><strong>Amount Paid</strong></td><td><strong>₹{fee.paid_amount:,.2f}</strong></td></tr>
<tr><td><strong>Payment Timestamp</strong></td><td>{paid_str}</td></tr>
</table>
<button class="print-btn" onclick="window.print()">Print / Save PDF Receipt</button>
</div></body></html>"""
    return HTMLResponse(content=page)
