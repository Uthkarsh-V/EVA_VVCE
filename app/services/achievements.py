"""Student Achievements & Semester Awards Engine with Staff Verification & Audit Trail."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import StudentAchievement, User
from app.security.rbac import log_audit_event

CATEGORY_BASE_POINTS = {
    "research": 50,
    "hackathon": 45,
    "academic": 40,
    "volunteer": 35,
    "sports": 30,
    "cultural": 25,
}

LEVEL_MULTIPLIER = {
    "college": 1.0,
    "state": 1.5,
    "national": 2.0,
    "international": 2.5,
}


def compute_points(category: str, level: str) -> int:
    base = CATEGORY_BASE_POINTS.get(category, 25)
    mult = LEVEL_MULTIPLIER.get(level, 1.0)
    return int(round(base * mult))


def submit_achievement(
    db: Session,
    student: User,
    *,
    title: str,
    category: str,
    level: str,
    description: str,
    evidence_url: str,
) -> StudentAchievement:
    item = StudentAchievement(
        student_usn=student.usn or student.username,
        student_name=student.full_name,
        title=title,
        category=category,
        level=level,
        description=description,
        evidence_url=evidence_url,
        points=0,  # Awarded only upon staff verification
        status="pending",
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    log_audit_event(
        db,
        user=student,
        action="achievement_submit",
        namespace_requested=f"student_own:{student.usn}",
        namespaces_allowed=[f"student_own:{student.usn}"],
        intent="achievements_lookup",
        route_taken="achievements_service",
        rbac_status="allowed",
        detail=f"Submitted achievement id={item.id} '{title}' ({category}/{level})",
    )
    return item


def verify_achievement(
    db: Session,
    staff_user: User,
    achievement_id: int,
    decision: str,
) -> StudentAchievement:
    item = db.query(StudentAchievement).filter(StudentAchievement.id == achievement_id).first()
    if not item:
        raise ValueError("Achievement not found.")

    item.status = decision
    item.verified_by_name = staff_user.full_name
    item.verified_at = datetime.now(timezone.utc)
    item.points = compute_points(item.category, item.level) if decision == "verified" else 0
    db.commit()
    db.refresh(item)

    log_audit_event(
        db,
        user=staff_user,
        action="achievement_verify",
        namespace_requested="staff_private",
        namespaces_allowed=["staff_private"],
        intent="achievements_lookup",
        route_taken="achievements_service",
        rbac_status="allowed",
        detail=f"Achievement id={item.id} for {item.student_usn} -> {decision} ({item.points} pts)",
    )
    return item


def get_awards_leaderboard(db: Session) -> dict:
    verified = db.query(StudentAchievement).filter(StudentAchievement.status == "verified").all()
    totals: dict[str, dict] = {}
    by_category: dict[str, list[dict]] = {}

    for item in verified:
        entry = totals.setdefault(
            item.student_usn,
            {
                "usn": item.student_usn,
                "name": item.student_name,
                "total_points": 0,
                "verified_count": 0,
                "categories": [],
            },
        )
        entry["total_points"] += item.points
        entry["verified_count"] += 1
        if item.category not in entry["categories"]:
            entry["categories"].append(item.category)

        by_category.setdefault(item.category, []).append({
            "usn": item.student_usn,
            "name": item.student_name,
            "title": item.title,
            "level": item.level,
            "points": item.points,
        })

    overall_board = sorted(totals.values(), key=lambda x: x["total_points"], reverse=True)
    for cat in by_category:
        by_category[cat].sort(key=lambda x: x["points"], reverse=True)

    return {"overall_leaderboard": overall_board, "category_awards": by_category}
