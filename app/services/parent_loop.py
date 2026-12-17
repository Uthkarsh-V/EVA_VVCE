"""Consent-First Multilingual Parent WhatsApp Loop (English, Kannada, Hindi)."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    ExamSchedule,
    FeeRecord,
    InternalMark,
    ParentAlert,
    ParentPreference,
    User,
)
from app.security.rbac import log_audit_event


TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "attendance": "[VVCE E.V.A] Attendance Alert for {name} ({usn}): Overall attendance is {att_pct}%. Please ensure regular attendance (>=85% required).",
        "marks": "[VVCE E.V.A] CIE Marks Update for {name} ({usn}): Average CIE is {avg_cie}/50 across {subj_count} subjects.",
        "fee": "[VVCE E.V.A] Fee Reminder for {name} ({usn}): Outstanding balance is ₹{fee_due:,.0f}. Next due date: {due_date}.",
        "exam": "[VVCE E.V.A] Exam Circular for {name} ({usn}): {exam_line}.",
        "remark": "[VVCE E.V.A] Faculty Remark for {name} ({usn}): {remark}",
    },
    "kn": {
        "attendance": "[VVCE E.V.A] ಹಾಜರಾತಿ ಸೂಚನೆ ({name} - {usn}): ಒಟ್ಟು ಹಾಜರಾತಿ {att_pct}% ಆಗಿದೆ. ದಯವಿಟ್ಟು ನಿಯಮಿತವಾಗಿ ತರಗತಿಗಳಿಗೆ ಹಾಜರಾಗಲು ತಿಳಿಸಿ (ಕನಿಷ್ಠ 85% ಅಗತ್ಯ).",
        "marks": "[VVCE E.V.A] ಆಂತರಿಕ ಅಂಕಗಳ ಮಾಹಿತಿ ({name} - {usn}): {subj_count} ವಿಷಯಗಳಲ್ಲಿ ಸರಾಸರಿ CIE ಅಂಕಗಳು {avg_cie}/50 ಆಗಿದೆ.",
        "fee": "[VVCE E.V.A] ಶುಲ್ಕ ಜ್ಞಾಪನೆ ({name} - {usn}): ಬಾಕಿ ಶುಲ್ಕ ₹{fee_due:,.0f}. ಕೊನೆಯ ದಿನಾಂಕ: {due_date}.",
        "exam": "[VVCE E.V.A] ಪರೀಕ್ಷಾ ವೇಳಾಪಟ್ಟಿ ({name} - {usn}): {exam_line}.",
        "remark": "[VVCE E.V.A] ಅಧ್ಯಾಪಕರ ಟಿಪ್ಪಣಿ ({name} - {usn}): {remark}",
    },
    "hi": {
        "attendance": "[VVCE E.V.A] उपस्थिति सूचना ({name} - {usn}): कुल उपस्थिति {att_pct}% है। कृपया नियमित कक्षा उपस्थिति सुनिश्चित करें (न्यूनतम 85% आवश्यक)।",
        "marks": "[VVCE E.V.A] आंतरिक अंक अपडेट ({name} - {usn}): {subj_count} विषयों में औसत CIE अंक {avg_cie}/50 हैं।",
        "fee": "[VVCE E.V.A] शुल्क अनुस्मारक ({name} - {usn}): बकाया शुल्क ₹{fee_due:,.0f} है। अंतिम तिथि: {due_date}।",
        "exam": "[VVCE E.V.A] परीक्षा सूचना ({name} - {usn}): {exam_line}.",
        "remark": "[VVCE E.V.A] शिक्षक टिप्पणी ({name} - {usn}): {remark}",
    },
}


def _is_quiet_hour(hour: int, start_h: int, end_h: int) -> bool:
    if start_h == end_h:
        return False
    if start_h > end_h:  # wraps midnight, e.g., 21 to 07
        return hour >= start_h or hour < end_h
    return start_h <= hour < end_h


def dispatch_parent_alert(
    db: Session,
    *,
    actor: User,
    student_usn: str,
    alert_type: str,
    custom_remark: str | None = None,
    simulate_hour: int | None = None,
) -> ParentAlert:
    """
    Build a localized parent alert and enforce:
    1. Verified phone & explicit opt-in consent
    2. Quiet-hours enforcement (e.g., 21:00–07:00)
    3. Daily frequency cap
    """
    student = db.query(User).filter(User.usn == student_usn, User.role == "student").first()
    if not student:
        raise ValueError(f"Student USN '{student_usn}' not found.")

    pref = db.query(ParentPreference).filter(ParentPreference.student_usn == student_usn).first()
    if not pref:
        raise ValueError(f"No registered parent preference found for '{student_usn}'.")

    lang = pref.preferred_language if pref.preferred_language in TEMPLATES else "en"

    # Compute live facts from SQL
    att_rows = db.query(AttendanceRecord).filter(AttendanceRecord.student_usn == student_usn).all()
    tot_a = sum(r.classes_attended for r in att_rows)
    tot_c = sum(r.classes_total for r in att_rows)
    att_pct = round((tot_a / max(tot_c, 1)) * 100, 1)

    marks_rows = db.query(InternalMark).filter(InternalMark.student_usn == student_usn).all()
    avg_cie = round(sum(m.total_cie for m in marks_rows) / max(len(marks_rows), 1), 1)

    fee_rows = db.query(FeeRecord).filter(FeeRecord.student_usn == student_usn, FeeRecord.status != "paid").all()
    fee_due = sum(max(0.0, f.amount - f.paid_amount) for f in fee_rows)
    due_date = fee_rows[0].due_date if fee_rows else "No pending dues"

    next_exam = db.query(ExamSchedule).order_by(ExamSchedule.exam_date).first()
    exam_line = (
        f"{next_exam.exam_type} {next_exam.subject_code} on {next_exam.exam_date} ({next_exam.start_time})"
        if next_exam
        else "No exams scheduled"
    )

    msg = TEMPLATES[lang][alert_type].format(
        name=student.full_name,
        usn=student.usn,
        att_pct=att_pct,
        avg_cie=avg_cie,
        subj_count=len(marks_rows),
        fee_due=fee_due,
        due_date=due_date,
        exam_line=exam_line,
        remark=custom_remark or "Consistent progress observed in AIML coursework.",
    )

    now_utc = datetime.now(timezone.utc)
    check_hour = simulate_hour if simulate_hour is not None else now_utc.hour

    # Check today's sent count
    today_prefix = now_utc.date().isoformat()
    sent_today = [
        a
        for a in db.query(ParentAlert)
        .filter(ParentAlert.parent_user_id == pref.parent_user_id, ParentAlert.status == "sent")
        .all()
        if a.created_at.date().isoformat() == today_prefix
    ]

    status = "sent"
    reason = f"Delivered via WhatsApp Gateway ({lang.upper()}) to {pref.phone}"

    if not pref.opt_in or not pref.phone_verified:
        status = "suppressed_opt_out"
        reason = "Suppressed: Parent has opted out or phone is unverified (consent-first policy)."
    elif _is_quiet_hour(check_hour, pref.quiet_start_hour, pref.quiet_end_hour):
        status = "suppressed_quiet_hours"
        reason = f"Suppressed: Hour {check_hour:02d}:00 falls within quiet hours ({pref.quiet_start_hour:02d}:00–{pref.quiet_end_hour:02d}:00)."
    elif len(sent_today) >= pref.daily_cap:
        status = "suppressed_cap"
        reason = f"Suppressed: Daily frequency cap ({pref.daily_cap}/day) reached."

    alert = ParentAlert(
        parent_user_id=pref.parent_user_id,
        student_usn=student_usn,
        alert_type=alert_type,
        language=lang,
        message_text=msg,
        status=status,
        reason=reason,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    log_audit_event(
        db,
        user=actor,
        action="parent_alert_dispatch",
        namespace_requested=f"parent_child:{student_usn}",
        namespaces_allowed=[f"parent_child:{student_usn}"],
        intent="parent_alerts",
        route_taken="parent_loop",
        rbac_status="allowed",
        detail=f"status={status} lang={lang} reason={reason}",
    )
    return alert
