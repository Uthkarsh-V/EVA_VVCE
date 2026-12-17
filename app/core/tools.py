"""Scripted deterministic SQL tools — facts never hallucinated by an LLM."""

import json
import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    ExamSchedule,
    FeeRecord,
    InternalMark,
    Notice,
    StudentAchievement,
    Subject,
    TimetableSlot,
    UniversalStudyGuide,
    User,
)
from app.security.rbac import RBACContext, resolve_target_usn


DAY_MAP = {
    "monday": "Mon",
    "mon": "Mon",
    "tuesday": "Tue",
    "tue": "Tue",
    "wednesday": "Wed",
    "wed": "Wed",
    "thursday": "Thu",
    "thu": "Thu",
    "friday": "Fri",
    "fri": "Fri",
    "saturday": "Sat",
    "sat": "Sat",
}


def _extract_section(query: str, default_section: str = "A") -> str:
    m = re.search(r"\bsec(?:tion)?\s*([abc])\b", query, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    return default_section or "A"


def _extract_day(query: str) -> Optional[str]:
    q_low = query.lower()
    for word, code in DAY_MAP.items():
        if re.search(rf"\b{word}\b", q_low):
            return code
    return None


def tool_timetable_lookup(db: Session, user: User, query: str) -> tuple[str, dict[str, Any]]:
    section = _extract_section(query, user.section or "A")
    day = _extract_day(query)
    q = db.query(TimetableSlot).filter(
        TimetableSlot.is_active.is_(True),
        TimetableSlot.section == section,
    )
    if day:
        q = q.filter(TimetableSlot.day_of_week == day)
    slots = q.order_by(TimetableSlot.day_of_week, TimetableSlot.slot_order).all()
    if not slots:
        return f"No active timetable slots found for Section {section}.", {"section": section, "slots": []}

    day_order = {"Mon": 1, "Tue": 2, "Wed": 3, "Thu": 4, "Fri": 5, "Sat": 6}
    slots.sort(key=lambda s: (day_order.get(s.day_of_week, 9), s.slot_order))

    lines = [f"**VVCE CSE (AI & ML) — Active Timetable (Section {section}" + (f", {day}" if day else "") + ")**\n"]
    lines.append("| Day | Time | Subject | Faculty | Room |")
    lines.append("|---|---|---|---|---|")
    payload = []
    for s in slots:
        lab_tag = " (Lab)" if s.is_lab else ""
        lines.append(f"| {s.day_of_week} | {s.start_time}–{s.end_time} | `{s.subject_code}` {s.subject_name}{lab_tag} | {s.faculty_name} | {s.room} |")
        payload.append({
            "day": s.day_of_week,
            "slot_order": s.slot_order,
            "time": f"{s.start_time}-{s.end_time}",
            "subject_code": s.subject_code,
            "subject_name": s.subject_name,
            "faculty": s.faculty_name,
            "room": s.room,
            "is_lab": s.is_lab,
        })
    lines.append("\n*Source: SQL `timetable_slots` (scripted lookup)*")
    return "\n".join(lines), {"section": section, "slots": payload}


def tool_exam_schedule(db: Session, _user: User, _query: str) -> tuple[str, dict[str, Any]]:
    exams = db.query(ExamSchedule).order_by(ExamSchedule.exam_date, ExamSchedule.start_time).all()
    if not exams:
        return "No upcoming exam schedules are currently published.", {"exams": []}
    lines = ["**Upcoming Exam Schedule — Dept. of CSE (AI & ML)**\n"]
    lines.append("| Type | Date | Time | Subject | Room |")
    lines.append("|---|---|---|---|---|")
    payload = []
    for e in exams:
        lines.append(f"| {e.exam_type} | {e.exam_date} | {e.start_time}–{e.end_time} | `{e.subject_code}` {e.subject_name} | {e.room} |")
        payload.append({
            "exam_type": e.exam_type,
            "subject_code": e.subject_code,
            "subject_name": e.subject_name,
            "exam_date": e.exam_date,
            "time": f"{e.start_time}-{e.end_time}",
            "room": e.room,
        })
    lines.append("\n*Source: SQL `exam_schedules` (scripted lookup)*")
    return "\n".join(lines), {"exams": payload}


def tool_attendance_lookup(db: Session, ctx: RBACContext, _query: str) -> tuple[str, dict[str, Any]]:
    target_usn = resolve_target_usn(ctx)
    if not target_usn:
        return "Attendance lookup requires a student USN or staff section summary query.", {"records": []}
    rows = db.query(AttendanceRecord).filter(AttendanceRecord.student_usn == target_usn).all()
    subjects = {s.code: s.name for s in db.query(Subject).all()}
    if not rows:
        return f"No attendance records found for USN `{target_usn}`.", {"usn": target_usn, "records": []}

    lines = [f"**Attendance Report for USN `{target_usn}`**\n"]
    lines.append("| Subject | Attended | Total | Percentage | Status |")
    lines.append("|---|---|---|---|---|")
    payload = []
    total_att, total_cls = 0, 0
    for r in rows:
        pct = round((r.classes_attended / max(r.classes_total, 1)) * 100, 1)
        total_att += r.classes_attended
        total_cls += r.classes_total
        status = "Safe (>=85%)" if pct >= 85 else ("Warning (75-84%)" if pct >= 75 else "SHORTAGE (<75%)")
        name = subjects.get(r.subject_code, r.subject_code)
        lines.append(f"| `{r.subject_code}` {name} | {r.classes_attended} | {r.classes_total} | **{pct}%** | {status} |")
        payload.append({
            "subject_code": r.subject_code,
            "subject_name": name,
            "classes_attended": r.classes_attended,
            "classes_total": r.classes_total,
            "percentage": pct,
            "status": status,
        })
    overall = round((total_att / max(total_cls, 1)) * 100, 1)
    lines.append(f"\n**Overall Attendance:** `{overall}%` ({total_att}/{total_cls} classes). *Minimum VTU requirement: 85% (75% with medical condonation).*")
    return "\n".join(lines), {"usn": target_usn, "overall_pct": overall, "records": payload}


def tool_internal_marks(db: Session, ctx: RBACContext, _query: str) -> tuple[str, dict[str, Any]]:
    target_usn = resolve_target_usn(ctx)
    if not target_usn:
        return "Internal marks lookup requires a student or parent account.", {"records": []}
    rows = db.query(InternalMark).filter(InternalMark.student_usn == target_usn).all()
    subjects = {s.code: s.name for s in db.query(Subject).all()}
    if not rows:
        return f"No CIE marks recorded yet for USN `{target_usn}`.", {"usn": target_usn, "records": []}

    lines = [f"**Continuous Internal Evaluation (CIE) Marks for `{target_usn}`**\n"]
    lines.append("| Subject | IA-1 (/20) | IA-2 (/20) | Assignment (/10) | Total CIE (/50) |")
    lines.append("|---|---|---|---|---|")
    payload = []
    for r in rows:
        name = subjects.get(r.subject_code, r.subject_code)
        lines.append(f"| `{r.subject_code}` {name} | {r.ia1} | {r.ia2} | {r.assignment} | **{r.total_cie}** / {r.max_cie} |")
        payload.append({
            "subject_code": r.subject_code,
            "subject_name": name,
            "ia1": r.ia1,
            "ia2": r.ia2,
            "assignment": r.assignment,
            "total_cie": r.total_cie,
            "max_cie": r.max_cie,
        })
    lines.append("\n*Source: SQL `internal_marks` (scripted lookup)*")
    return "\n".join(lines), {"usn": target_usn, "records": payload}


def tool_fee_dues(db: Session, ctx: RBACContext, _query: str) -> tuple[str, dict[str, Any]]:
    target_usn = resolve_target_usn(ctx)
    if not target_usn:
        return "Fee lookup is scoped to student/parent accounts. Management can view aggregated fee reports.", {"fees": []}
    rows = db.query(FeeRecord).filter(FeeRecord.student_usn == target_usn).order_by(FeeRecord.due_date).all()
    if not rows:
        return f"No fee records found for `{target_usn}`.", {"usn": target_usn, "fees": []}

    lines = [f"**Fee Ledger & Deadlines for `{target_usn}`**\n"]
    lines.append("| Fee Type | Amount (INR) | Paid (INR) | Balance | Due Date | Status |")
    lines.append("|---|---|---|---|---|---|")
    payload = []
    total_due = 0.0
    for r in rows:
        bal = max(0.0, r.amount - r.paid_amount)
        if r.status != "paid":
            total_due += bal
        lines.append(f"| {r.fee_type} | ₹{r.amount:,.0f} | ₹{r.paid_amount:,.0f} | ₹{bal:,.0f} | {r.due_date} | **{r.status.upper()}** |")
        payload.append({
            "id": r.id,
            "fee_type": r.fee_type,
            "amount": r.amount,
            "paid_amount": r.paid_amount,
            "balance": bal,
            "due_date": r.due_date,
            "status": r.status,
            "receipt_no": r.receipt_no,
        })
    lines.append(f"\n**Total Outstanding Balance:** `₹{total_due:,.0f}`")
    return "\n".join(lines), {"usn": target_usn, "total_due": total_due, "fees": payload}


def tool_notices_lookup(db: Session, ctx: RBACContext, _query: str) -> tuple[str, dict[str, Any]]:
    rows = (
        db.query(Notice)
        .filter(Notice.namespace.in_(ctx.allowed_doc_namespaces))
        .order_by(Notice.pinned.desc(), Notice.created_at.desc())
        .limit(8)
        .all()
    )
    if not rows:
        return "No notices available in your authorized namespaces.", {"notices": []}
    lines = ["**Authorized Campus Notices & Circulars**\n"]
    payload = []
    for n in rows:
        pin = "[PINNED] " if n.pinned else ""
        lines.append(f"- **{pin}{n.title}** (`{n.category}` | `{n.namespace}` | by {n.author_name})\n  {n.body}")
        payload.append({
            "id": n.id,
            "title": n.title,
            "body": n.body,
            "category": n.category,
            "namespace": n.namespace,
            "pinned": n.pinned,
            "author": n.author_name,
        })
    return "\n".join(lines), {"notices": payload}


SUBJECT_SHORTHANDS = {
    "sepm": "BAI501",
    "cn": "BAI502",
    "toc": "BAI503",
    "ml": "BAI515A",
    "dl": "BAI515B",
    "nlp": "BAI515B",
    "lab": "BAIL504",
}


def tool_syllabus_lookup(db: Session, _user: User, query: str) -> tuple[str, dict[str, Any]]:
    subjects = db.query(Subject).order_by(Subject.code).all()
    q_low = query.lower()
    alias_codes = {code for alias, code in SUBJECT_SHORTHANDS.items() if re.search(rf"\b{alias}\b", q_low)}
    matched = [
        s
        for s in subjects
        if s.code in alias_codes
        or s.code.lower() in q_low
        or any(w in s.name.lower() for w in q_low.split() if len(w) > 3)
    ]
    target = matched or subjects
    lines = ["**VVCE CSE (AI & ML) — Semester 5 Syllabus & Progress**\n"]
    payload = []
    for s in target:
        modules = json.loads(s.syllabus_json or "[]")
        pct = round((s.syllabus_hours_completed / max(s.total_syllabus_hours, 1)) * 100, 1)
        lines.append(f"### `{s.code}` — {s.name} ({s.credits} Credits | Lead: {s.lead_faculty_name} | {pct}% completed)")
        for mod in modules:
            lines.append(f"  - {mod}")
        payload.append({
            "code": s.code,
            "name": s.name,
            "credits": s.credits,
            "lead_faculty": s.lead_faculty_name,
            "progress_pct": pct,
            "modules": modules,
        })
    return "\n".join(lines), {"subjects": payload}


def tool_proactive_nudges(db: Session, ctx: RBACContext) -> tuple[str, dict[str, Any]]:
    target_usn = resolve_target_usn(ctx)
    nudges: list[dict[str, str]] = []
    if target_usn:
        att_rows = db.query(AttendanceRecord).filter(AttendanceRecord.student_usn == target_usn).all()
        for r in att_rows:
            pct = (r.classes_attended / max(r.classes_total, 1)) * 100
            if pct < 80:
                nudges.append({
                    "severity": "high" if pct < 75 else "medium",
                    "type": "attendance",
                    "message": f"Attendance in {r.subject_code} is {pct:.1f}% ({r.classes_attended}/{r.classes_total}). Attend upcoming classes to stay >=85%.",
                })
        fee_rows = db.query(FeeRecord).filter(FeeRecord.student_usn == target_usn, FeeRecord.status != "paid").all()
        for f in fee_rows:
            bal = f.amount - f.paid_amount
            nudges.append({
                "severity": "high" if f.status == "overdue" else "medium",
                "type": "fee",
                "message": f"{f.fee_type}: ₹{bal:,.0f} due by {f.due_date} (Status: {f.status.upper()}).",
            })
    exams = db.query(ExamSchedule).order_by(ExamSchedule.exam_date).limit(3).all()
    for e in exams:
        nudges.append({
            "severity": "info",
            "type": "exam",
            "message": f"Upcoming {e.exam_type}: {e.subject_code} ({e.subject_name}) on {e.exam_date} at {e.start_time} in {e.room}.",
        })
    if not nudges:
        return "You are all caught up! No urgent attendance, fee, or exam nudges right now.", {"nudges": []}
    lines = ["**E.V.A Proactive Nudges & Reminders**\n"]
    for n in nudges:
        lines.append(f"- **[{n['type'].upper()} | {n['severity'].upper()}]** {n['message']}")
    return "\n".join(lines), {"nudges": nudges}


def tool_achievements_lookup(db: Session, ctx: RBACContext) -> tuple[str, dict[str, Any]]:
    if ctx.role == "student" and ctx.own_usn:
        rows = db.query(StudentAchievement).filter(StudentAchievement.student_usn == ctx.own_usn).all()
        total_pts = sum(r.points for r in rows if r.status == "verified")
        lines = [f"**Your Achievement Portfolio (`{ctx.own_usn}`) — Verified Points: `{total_pts}`**\n"]
        for r in rows:
            lines.append(f"- **{r.title}** (`{r.category}` / `{r.level}`) — Status: **{r.status.upper()}** | Points: `{r.points}`")
        return "\n".join(lines), {"total_points": total_pts, "count": len(rows)}
    rows = db.query(StudentAchievement).order_by(StudentAchievement.points.desc()).limit(10).all()
    lines = ["**Campus Student Achievements Summary**\n"]
    for r in rows:
        lines.append(f"- `{r.student_usn}` {r.student_name}: **{r.title}** ({r.category}, {r.status}, `{r.points}` pts)")
    return "\n".join(lines), {"count": len(rows)}


def tool_universal_study_guide(db: Session, ctx: RBACContext, query: str) -> tuple[str, dict[str, Any]]:
    q = db.query(UniversalStudyGuide)
    if ctx.role == "student":
        q = q.filter(UniversalStudyGuide.status == "approved")
    guides = q.all()
    if not guides:
        return "No approved Universal Study Guides are published yet. Ask a senior professor to approve one in the Study Guide Studio.", {"guides": []}
    q_low = query.lower()
    matched = [g for g in guides if g.subject_code.lower() in q_low or any(w in g.subject_name.lower() for w in q_low.split() if len(w) > 3)]
    target = matched or guides
    lines = ["**Universal Study Guides (Merged across Sections A, B & C)**\n"]
    for g in target:
        lines.append(f"- `{g.subject_code}` **{g.subject_name}** — Status: `{g.status.upper()}` (Approved by: {g.approved_by_name or 'Pending'})")
        lines.append(f"  Merged from sections: {g.merged_from_sections}. Open the **Study Guides** tab to view the full guide, slide deck, and question bank.")
    return "\n".join(lines), {"guides": [{"subject_code": g.subject_code, "status": g.status} for g in target]}


def tool_study_plan(db: Session, ctx: RBACContext, _query: str) -> tuple[str, dict[str, Any]]:
    """Build a personalized IA/Exam study plan from real SQL exams, CIE marks, attendance, and syllabus."""
    exams = db.query(ExamSchedule).order_by(ExamSchedule.exam_date).all()
    subjects = {s.code: s for s in db.query(Subject).all()}
    target_usn = resolve_target_usn(ctx)

    marks_map: dict[str, InternalMark] = {}
    att_map: dict[str, AttendanceRecord] = {}
    if target_usn:
        for m in db.query(InternalMark).filter(InternalMark.student_usn == target_usn).all():
            marks_map[m.subject_code] = m
        for a in db.query(AttendanceRecord).filter(AttendanceRecord.student_usn == target_usn).all():
            att_map[a.subject_code] = a

    plan_rows = []
    for ex in exams:
        subj = subjects.get(ex.subject_code)
        modules = json.loads(subj.syllabus_json or "[]") if subj else []
        m = marks_map.get(ex.subject_code)
        a = att_map.get(ex.subject_code)
        cie = m.total_cie if m else None
        att_pct = round((a.classes_attended / max(a.classes_total, 1)) * 100, 1) if a else None
        syl_pct = round((subj.syllabus_hours_completed / max(subj.total_syllabus_hours, 1)) * 100, 1) if subj else 60.0

        # Prioritize subjects with earlier exam, lower CIE, or lagging syllabus
        urgency = 0
        if cie is not None and cie < 40:
            urgency += 2
        if att_pct is not None and att_pct < 75:
            urgency += 2
        if syl_pct < 60:
            urgency += 1
        priority = "HIGH" if urgency >= 2 else ("MEDIUM" if urgency == 1 else "NORMAL")
        hrs = "2.5 hrs/day" if priority == "HIGH" else ("1.5 hrs/day" if priority == "MEDIUM" else "1 hr/day")
        focus_mods = ", ".join(modules[:3]) if modules else "Core Modules 1–3"
        plan_rows.append({
            "priority": priority,
            "exam_type": ex.exam_type,
            "exam_date": ex.exam_date,
            "subject_code": ex.subject_code,
            "subject_name": ex.subject_name,
            "cie": cie,
            "att_pct": att_pct,
            "hours": hrs,
            "focus": focus_mods,
        })

    header = f"**Personalized Internals (IA & SEE) Study Plan" + (f" for `{target_usn}`" if target_usn else "") + "**\n"
    lines = [
        header,
        "Built live from your SQL exam schedule, CIE marks, attendance %, and syllabus progress:\n",
        "| Priority | Exam Date | Subject | CIE (/50) | Att % | Daily Allocation | Focus Topics |",
        "|---|---|---|---|---|---|---|",
    ]
    for p in plan_rows:
        cie_str = f"{p['cie']}" if p["cie"] is not None else "—"
        att_str = f"{p['att_pct']}%" if p["att_pct"] is not None else "—"
        lines.append(
            f"| **{p['priority']}** | {p['exam_date']} ({p['exam_type']}) | `{p['subject_code']}` {p['subject_name']} | "
            f"{cie_str} | {att_str} | {p['hours']} | {p['focus']} |"
        )
    lines.append(
        "\n### Daily Execution Formula (50-10 Pomodoro)\n"
        "1. **Morning Block (High Priority First):** Spend 2×50-min deep blocks on `HIGH` priority subjects (derivations + past 10-mark questions).\n"
        "2. **Afternoon Block:** Review **Universal Study Guides** (`BAI515A`, `BAI515B`) and practice Question Bank problems.\n"
        "3. **Night Recap:** 20-minute active recall without notes + protect 7 hrs sleep before exam mornings."
    )
    return "\n".join(lines), {"usn": target_usn, "plan": plan_rows}


def tool_staff_attendance_summary(db: Session) -> tuple[str, dict[str, Any]]:
    students = db.query(User).filter(User.role == "student").all()
    records = db.query(AttendanceRecord).all()
    by_usn: dict[str, list[AttendanceRecord]] = {}
    for r in records:
        by_usn.setdefault(r.student_usn, []).append(r)

    lines = ["**Staff Class Attendance Summary — Dept. of CSE (AI & ML)**\n"]
    lines.append("| USN | Name | Section | Overall % | Shortage Subjects |")
    lines.append("|---|---|---|---|---|")
    summary = []
    for st in students:
        recs = by_usn.get(st.usn or "", [])
        att = sum(x.classes_attended for x in recs)
        tot = sum(x.classes_total for x in recs)
        pct = round((att / max(tot, 1)) * 100, 1) if tot else 0.0
        low = [x.subject_code for x in recs if (x.classes_attended / max(x.classes_total, 1)) * 100 < 75]
        lines.append(f"| `{st.usn}` | {st.full_name} | {st.section} | **{pct}%** | {', '.join(low) if low else 'None'} |")
        summary.append({"usn": st.usn, "name": st.full_name, "section": st.section, "overall_pct": pct, "low_subjects": low})
    return "\n".join(lines), {"students": summary}
