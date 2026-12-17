"""Authentication routes: login, Student/Faculty registration, profile, and demo account directory."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserProfile
from app.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.security.rbac import build_rbac_context, log_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        usn=user.usn,
        department=user.department,
        section=user.section,
        semester=user.semester,
        is_senior_professor=user.is_senior_professor,
        parent_of_usn=user.parent_of_usn,
        preferred_language=user.preferred_language,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new Student or Faculty account in SQL."""
    username = payload.username.strip().lower()
    email = payload.email.strip().lower()
    if db.query(User).filter((User.username == username) | (User.email == email)).first():
        raise HTTPException(status_code=409, detail="Username or email already exists.")

    is_student = payload.account_type == "student"
    usn_val = payload.usn.strip().upper() if (is_student and payload.usn) else None
    if is_student:
        if not usn_val:
            raise HTTPException(status_code=422, detail="USN is required for Student accounts.")
        if db.query(User).filter(User.usn == usn_val).first():
            raise HTTPException(status_code=409, detail=f"Student USN '{usn_val}' is already registered.")

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="student" if is_student else "staff",
        usn=usn_val,
        department="CSE (AI & ML)",
        section=payload.section if is_student else None,
        semester=payload.semester if is_student else None,
        is_senior_professor=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    ctx = build_rbac_context(user)
    log_audit_event(
        db,
        user=user,
        action="register_success",
        namespace_requested="auth",
        namespaces_allowed=ctx.all_namespaces_display,
        rbac_status="allowed",
        detail=f"Registered {payload.account_type} account '{user.username}'",
    )
    return TokenResponse(
        access_token=token,
        user=_to_profile(user),
        allowed_namespaces=ctx.all_namespaces_display,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit_event(
            db,
            user=None,
            action="login_failed",
            namespace_requested="auth",
            namespaces_allowed=[],
            rbac_status="blocked",
            detail=f"Failed login attempt for username='{payload.username}'",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    token = create_access_token(user)
    ctx = build_rbac_context(user)
    log_audit_event(
        db,
        user=user,
        action="login_success",
        namespace_requested="auth",
        namespaces_allowed=ctx.all_namespaces_display,
        rbac_status="allowed",
        detail=f"Issued JWT for role='{user.role}'",
    )
    return TokenResponse(
        access_token=token,
        user=_to_profile(user),
        allowed_namespaces=ctx.all_namespaces_display,
    )


@router.get("/me", response_model=TokenResponse)
def me(current_user: User = Depends(get_current_user)):
    ctx = build_rbac_context(current_user)
    return TokenResponse(
        access_token="",
        user=_to_profile(current_user),
        allowed_namespaces=ctx.all_namespaces_display,
    )


@router.get("/demo-accounts")
def demo_accounts():
    """Return the two primary Student & Faculty quick-login accounts plus secondary tier accounts."""
    return {
        "accounts": [
            {
                "username": "uthkarsh",
                "password": "student123",
                "role": "student",
                "display_role": "Student",
                "icon": "🎓",
                "label": "Uthkarsh Gowda V (4VV24CI172, Sec A)",
            },
            {
                "username": "prof_seema",
                "password": "staff123",
                "role": "staff",
                "display_role": "Faculty",
                "icon": "👩‍🏫",
                "label": "Prof. Seema H R (Faculty • CSE AIML)",
            },
        ],
        "other_accounts": [
            {"username": "chandan", "password": "student123", "role": "student", "display_role": "Student", "label": "Chandan Gowda H N (4VV24CI028, Sec C)"},
            {"username": "hod_aiml", "password": "mgmt123", "role": "management", "display_role": "Management", "label": "Dr. HOD AIML (Management)"},
            {"username": "parent_uthkarsh", "password": "parent123", "role": "parent", "display_role": "Parent", "label": "Parent of Uthkarsh (WhatsApp Loop)"},
        ],
    }
