"""Management Read-Only Aggregated Analytics & NBA/NAAC OBE Accreditation Report."""

from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    AuditLog,
    FeeRecord,
    InternalMark,
    StudentAchievement,
    Subject,
    User,
)
from app.services.survey_engine import get_obe_survey_summary


def get_management_analytics(db: Session) -> dict:
    """
    Compute strictly aggregated campus metrics — NO individual student records or PII surfaced.
    """
    students = db.query(User).filter(User.role == "student").all()
    att_rows = db.query(AttendanceRecord).all()
    marks_rows = db.query(InternalMark).all()
    fee_rows = db.query(FeeRecord).all()
    subjects = {s.code: s for s in db.query(Subject).all()}

    # Per-student aggregation ONLY in memory to compute cohort counts (never returned per-student)
    stu_att: dict[str, list[float]] = {}
    for r in att_rows:
        pct = (r.classes_attended / max(r.classes_total, 1)) * 100
        stu_att.setdefault(r.student_usn, []).append(pct)

    at_risk_count = 0
    for usn, pcts in stu_att.items():
        if pcts and (sum(pcts) / len(pcts)) < 75.0:
            at_risk_count += 1

    total_att = sum(r.classes_attended for r in att_rows)
    total_cls = sum(r.classes_total for r in att_rows)
    overall_att_pct = round((total_att / max(total_cls, 1)) * 100, 1)

    avg_cie = round(sum(m.total_cie for m in marks_rows) / max(len(marks_rows), 1), 1)

    # Subject-wise aggregated trends
    subj_trends = []
    for code, subj in subjects.items():
        s_att = [r for r in att_rows if r.subject_code == code]
        s_mrk = [m for m in marks_rows if m.subject_code == code]
        att_p = round(
            (sum(x.classes_attended for x in s_att) / max(sum(x.classes_total for x in s_att), 1)) * 100,
            1,
        )
        cie_avg = round(sum(x.total_cie for x in s_mrk) / max(len(s_mrk), 1), 1)
        syl_pct = round((subj.syllabus_hours_completed / max(subj.total_syllabus_hours, 1)) * 100, 1)
        subj_trends.append({
            "subject_code": code,
            "subject_name": subj.name,
            "avg_attendance_pct": att_p,
            "avg_cie_50": cie_avg,
            "syllabus_progress_pct": syl_pct,
        })

    # Fee aggregation
    total_billed = sum(f.amount for f in fee_rows)
    total_collected = sum(f.paid_amount for f in fee_rows)
    total_pending = max(0.0, total_billed - total_collected)
    collection_rate = round((total_collected / max(total_billed, 1)) * 100, 1)

    # RBAC security stats
    total_queries = db.query(AuditLog).count()
    blocked_attempts = (
        db.query(AuditLog).filter(AuditLog.rbac_status.in_(["blocked", "injection_detected"])).count()
    )
    verified_achievements = db.query(StudentAchievement).filter(StudentAchievement.status == "verified").count()

    return {
        "privacy_guarantee": "Aggregated cohort metrics only — zero individual student PII surfaced.",
        "total_students": len(students),
        "overall_attendance_pct": overall_att_pct,
        "average_cie_out_of_50": avg_cie,
        "at_risk_count": at_risk_count,
        "fees": {
            "total_billed": total_billed,
            "total_collected": total_collected,
            "total_pending": total_pending,
            "collection_rate_pct": collection_rate,
        },
        "subject_trends": subj_trends,
        "security_summary": {
            "total_audit_events": total_queries,
            "blocked_rbac_or_injections": blocked_attempts,
        },
        "verified_achievements_count": verified_achievements,
    }


def generate_nba_naac_report(db: Session) -> dict:
    """Combine CIE direct attainment + Conversational Survey indirect attainment for NBA/NAAC Criterion 3."""
    analytics = get_management_analytics(db)
    survey_obe = get_obe_survey_summary(db)
    survey_by_code = {s["subject_code"]: s for s in survey_obe}

    obe_matrix = []
    for st in analytics["subject_trends"]:
        code = st["subject_code"]
        direct_level = round((st["avg_cie_50"] / 50.0) * 3.0, 2)
        indirect_level = survey_by_code.get(code, {}).get("indirect_obe_level_3pt", 0.0)
        # Standard NBA 80% Direct + 20% Indirect weighting
        final_attainment = round(0.8 * direct_level + 0.2 * (indirect_level or direct_level), 2)
        obe_matrix.append({
            "subject_code": code,
            "subject_name": st["subject_name"],
            "direct_cie_attainment_3pt": direct_level,
            "indirect_survey_attainment_3pt": indirect_level,
            "final_co_attainment_3pt": final_attainment,
            "target_met": final_attainment >= 2.1,
            "syllabus_progress_pct": st["syllabus_progress_pct"],
        })

    lines = [
        "# VVCE Dept. of CSE (AI & ML) — NBA / NAAC Criterion 3 Attainment Report",
        f"- **Cohort Size:** {analytics['total_students']} | **Avg Attendance:** {analytics['overall_attendance_pct']}% | **At-Risk Count:** {analytics['at_risk_count']}",
        f"- **Fee Collection Rate:** {analytics['fees']['collection_rate_pct']}% | **Verified Student Achievements:** {analytics['verified_achievements_count']}",
        "\n## Course Outcome (CO) Attainment Matrix (80% Direct CIE + 20% Conversational Feedback)",
        "| Subject | Direct (/3) | Indirect Survey (/3) | Final CO Attainment (/3) | Syllabus % | Status |",
        "|---|---|---|---|---|---|",
    ]
    for row in obe_matrix:
        status = "TARGET MET" if row["target_met"] else "NEEDS ACTION"
        lines.append(
            f"| `{row['subject_code']}` {row['subject_name']} | {row['direct_cie_attainment_3pt']} | "
            f"{row['indirect_survey_attainment_3pt']} | **{row['final_co_attainment_3pt']}** | {row['syllabus_progress_pct']}% | {status} |"
        )

    return {
        "institution": "Vidyavardhaka College of Engineering (VVCE), Mysuru",
        "department": "CSE (Artificial Intelligence & Machine Learning)",
        "obe_matrix": obe_matrix,
        "analytics_snapshot": analytics,
        "markdown_summary": "\n".join(lines),
    }
