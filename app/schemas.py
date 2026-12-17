"""Pydantic schemas for request validation and typed API responses."""

from typing import Any, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=3, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    account_type: str = Field(..., pattern="^(student|faculty)$")
    usn: Optional[str] = Field(None, max_length=32)
    section: Optional[str] = Field("A", pattern="^[ABC]$")
    semester: int = Field(5, ge=1, le=8)


class UserProfile(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    usn: Optional[str] = None
    department: str
    section: Optional[str] = None
    semester: Optional[int] = None
    is_senior_professor: bool = False
    parent_of_usn: Optional[str] = None
    preferred_language: str = "en"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile
    allowed_namespaces: list[str]


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    persona: str = Field("auto", pattern="^(auto|teacher|friend|resource)$")


class Citation(BaseModel):
    source: str
    section: str
    namespace: str
    score: float
    excerpt: str


class ChatResponse(BaseModel):
    answer: str
    intent: str
    confidence: float
    route_taken: str  # scripted_tool | rag | llm_fallback | blocked_rbac
    allowed_namespaces: list[str]
    citations: list[Citation] = []
    is_llm_fallback: bool = False
    rbac_blocked: bool = False
    persona_used: str = "auto"
    follow_ups: list[str] = []
    thinking: str = ""
    structured_data: Optional[dict[str, Any]] = None


class FeePaymentRequest(BaseModel):
    fee_id: int


class SurveyStartRequest(BaseModel):
    subject_code: str


class SurveyReplyRequest(BaseModel):
    session_id: int
    message: str = Field(..., min_length=1, max_length=1000)


class AttendanceUpdateRequest(BaseModel):
    student_usn: str
    subject_code: str
    classes_attended: int = Field(..., ge=0)
    classes_total: int = Field(..., ge=1)


class MarksUpdateRequest(BaseModel):
    student_usn: str
    subject_code: str
    ia1: float = Field(..., ge=0, le=20)
    ia2: float = Field(..., ge=0, le=20)
    assignment: float = Field(..., ge=0, le=10)


class NoticeDraftRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=300)
    category: str = "Academic"
    namespace: str = "public"
    publish: bool = False


class NoticeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    body: str = Field(..., min_length=5, max_length=4000)
    category: str = "Academic"
    namespace: str = "public"
    pinned: bool = False


class StudyMaterialUploadRequest(BaseModel):
    subject_code: str
    section: str = Field(..., pattern="^[ABC]$")
    title: str = Field(..., min_length=3, max_length=200)
    material_type: str = "notes"
    topics: list[str] = []
    content: str = Field(..., min_length=20)


class AchievementCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., pattern="^(academic|hackathon|research|sports|volunteer|cultural)$")
    level: str = Field("college", pattern="^(college|state|national|international)$")
    description: str = Field(..., min_length=10, max_length=1500)
    evidence_url: str = Field(..., min_length=5, max_length=300)


class AchievementVerifyRequest(BaseModel):
    decision: str = Field(..., pattern="^(verified|rejected)$")


class TimetableGenerateRequest(BaseModel):
    sections: list[str] = ["A", "B", "C"]
    leave_faculty: list[str] = []
    prioritize_lagging: bool = True


class ParentPreferenceUpdate(BaseModel):
    opt_in: bool
    preferred_language: str = Field(..., pattern="^(en|kn|hi)$")
    quiet_start_hour: int = Field(..., ge=0, le=23)
    quiet_end_hour: int = Field(..., ge=0, le=23)
    daily_cap: int = Field(..., ge=1, le=10)


class ParentAlertTriggerRequest(BaseModel):
    student_usn: str
    alert_type: str = Field(..., pattern="^(attendance|marks|fee|exam|remark)$")
    custom_remark: Optional[str] = None
    simulate_hour: Optional[int] = Field(None, ge=0, le=23)


class ArxivSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=200)
    max_results: int = Field(5, ge=1, le=10)
