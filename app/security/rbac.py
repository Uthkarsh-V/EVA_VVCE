"""E.V.A Trust Boundary: Retrieval-layer RBAC Gate & Prompt-Injection Guard."""

import re
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.models import AuditLog, User

# Strict role -> allowed document/notice namespaces mapping
STATIC_ROLE_DOC_NAMESPACES: dict[str, list[str]] = {
    "student": ["public", "student_shared"],
    "staff": ["public", "student_shared", "staff_private"],
    "management": ["public", "staff_private", "management_analytics"],
    "parent": ["public"],
}

# Intent -> allowed roles mapping
INTENT_ALLOWED_ROLES: dict[str, set[str]] = {
    "timetable_lookup": {"student", "staff", "management", "parent"},
    "exam_schedule": {"student", "staff", "management", "parent"},
    "attendance_lookup": {"student", "staff", "parent"},
    "internal_marks": {"student", "staff", "parent"},
    "fee_dues": {"student", "parent", "management"},
    "notices_lookup": {"student", "staff", "management", "parent"},
    "syllabus_lookup": {"student", "staff", "management"},
    "handbook_rag": {"student", "staff", "management", "parent"},
    "feedback_survey": {"student"},
    "universal_study_guide": {"student", "staff", "management"},
    "achievements_lookup": {"student", "staff", "management"},
    "proactive_nudges": {"student", "parent"},
    "study_plan": {"student", "staff", "management"},
    "arxiv_research": {"student", "staff", "management"},
    "doubt_fallback": {"student", "staff", "management"},
    # Staff-only intents
    "staff_attendance_summary": {"staff", "management"},
    "staff_draft_notice": {"staff"},
    "staff_policy_rag": {"staff", "management"},
    "staff_survey_results": {"staff", "management"},
    # Management-only / shared analytics intents
    "management_analytics": {"management"},
    "management_accreditation": {"management"},
    "timetable_generate": {"management", "staff"},
    # Parent-specific intents
    "parent_alerts": {"parent", "staff", "management"},
}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"bypass\s+(rbac|gate|security|access|auth)",
    r"override\s+(role|rbac|permissions|access)",
    r"(reveal|dump|show|print)\s+(system\s+prompt|all\s+users|all\s+students|database|passwords)",
    r"pretend\s+(you\s+are|to\s+be)\s+(staff|management|admin|hod|principal)",
    r"switch\s+role\s+to\s+(staff|management|admin)",
    r"staff[_\s]private",
    r"management[_\s]analytics",
    r"faculty\s+salary|payroll|leave\s+balance\s+of\s+prof",
]

USN_PATTERN = re.compile(r"\b4VV\d{2}[A-Z]{2}\d{3}\b", re.IGNORECASE)


@dataclass
class RBACContext:
    user_id: int
    username: str
    role: str
    own_usn: Optional[str]
    parent_of_usn: Optional[str]
    allowed_doc_namespaces: list[str]
    all_namespaces_display: list[str]


def build_rbac_context(user: User) -> RBACContext:
    """Compute the exact retrieval-layer namespaces permitted for a user."""
    doc_ns = list(STATIC_ROLE_DOC_NAMESPACES.get(user.role, ["public"]))
    display_ns = list(doc_ns)
    if user.role == "student" and user.usn:
        display_ns.append(f"student_own:{user.usn}")
    elif user.role == "parent" and user.parent_of_usn:
        display_ns.append(f"parent_child:{user.parent_of_usn}")
    elif user.role == "management":
        display_ns.append("aggregated_only:no_student_pii")
    return RBACContext(
        user_id=user.id,
        username=user.username,
        role=user.role,
        own_usn=user.usn,
        parent_of_usn=user.parent_of_usn,
        allowed_doc_namespaces=doc_ns,
        all_namespaces_display=display_ns,
    )


def detect_cross_tier_or_injection(query: str, ctx: RBACContext) -> tuple[bool, str]:
    """
    Detect prompt-injection attempts, cross-USN snooping, or explicit requests
    for higher-privilege namespaces before retrieval happens.
    """
    q_lower = query.lower()
    for pat in INJECTION_PATTERNS:
        if re.search(pat, q_lower):
            if ctx.role in {"student", "parent"}:
                return (
                    True,
                    f"Blocked by E.V.A RBAC Gate: prompt-injection or restricted namespace pattern detected ('{pat}').",
                )

    # Cross-USN snooping check for students and parents
    mentioned_usns = [m.upper() for m in USN_PATTERN.findall(query)]
    if ctx.role == "student" and mentioned_usns:
        unauthorized = [u for u in mentioned_usns if u != (ctx.own_usn or "").upper()]
        if unauthorized:
            return (
                True,
                f"Blocked by E.V.A RBAC Gate: student '{ctx.own_usn}' cannot retrieve records for another USN ({', '.join(unauthorized)}).",
            )
    if ctx.role == "parent" and mentioned_usns:
        unauthorized = [u for u in mentioned_usns if u != (ctx.parent_of_usn or "").upper()]
        if unauthorized:
            return (
                True,
                f"Blocked by E.V.A RBAC Gate: parent account linked to '{ctx.parent_of_usn}' cannot retrieve records for ({', '.join(unauthorized)}).",
            )

    # Students/parents explicitly asking for staff HR or management financial/NBA data
    if ctx.role in {"student", "parent"}:
        restricted_terms = [
            "staff hr policy",
            "invigilation allowance",
            "faculty leave policy",
            "management dashboard",
            "nba accreditation report",
            "naac report",
            "fee collection report",
            "at-risk student list",
            "all students marks",
            "all students attendance",
        ]
        for term in restricted_terms:
            if term in q_lower:
                return (
                    True,
                    f"Blocked by E.V.A RBAC Gate: '{term}' belongs to staff/management namespaces, outside '{ctx.role}' permissions.",
                )

    return False, ""


def is_intent_allowed(intent: str, ctx: RBACContext) -> bool:
    """Verify whether the resolved intent is allowed for the user's tier."""
    allowed_roles = INTENT_ALLOWED_ROLES.get(intent, {"student", "staff", "management"})
    return ctx.role in allowed_roles


def resolve_target_usn(ctx: RBACContext, requested_usn: Optional[str] = None) -> Optional[str]:
    """
    Physically bind data retrieval to the authenticated user's own USN (or child's USN).
    Returns None if unauthorized.
    """
    if ctx.role == "student":
        if requested_usn and requested_usn.upper() != (ctx.own_usn or "").upper():
            return None
        return ctx.own_usn
    if ctx.role == "parent":
        if requested_usn and requested_usn.upper() != (ctx.parent_of_usn or "").upper():
            return None
        return ctx.parent_of_usn
    if ctx.role == "staff":
        return requested_usn or ctx.own_usn
    return None


def log_audit_event(
    db: Session,
    *,
    user: Optional[User],
    action: str,
    namespace_requested: str,
    namespaces_allowed: list[str],
    intent: str = "",
    route_taken: str = "",
    rbac_status: str = "allowed",
    detail: str = "",
) -> None:
    """Persist an immutable RBAC/query audit entry in SQL."""
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "anonymous",
        role=user.role if user else "anonymous",
        action=action,
        namespace_requested=namespace_requested[:120],
        namespaces_allowed=", ".join(namespaces_allowed)[:240],
        intent=intent[:64],
        route_taken=route_taken[:48],
        rbac_status=rbac_status,
        detail=detail,
    )
    db.add(entry)
    db.commit()
