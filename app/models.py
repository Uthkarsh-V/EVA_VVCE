"""SQLAlchemy ORM models for E.V.A (Educational Virtual Assistant)."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(32), index=True)  # student | staff | management | parent
    usn: Mapped[Optional[str]] = mapped_column(String(32), unique=True, nullable=True, index=True)
    department: Mapped[str] = mapped_column(String(64), default="CSE (AI & ML)")
    section: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)  # A, B, C
    semester: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_senior_professor: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_of_usn: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")  # en | kn | hi
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    department: Mapped[str] = mapped_column(String(64), default="CSE (AI & ML)")
    semester: Mapped[int] = mapped_column(Integer, default=5)
    credits: Mapped[int] = mapped_column(Integer, default=4)
    weekly_hours_required: Mapped[int] = mapped_column(Integer, default=4)
    syllabus_hours_completed: Mapped[int] = mapped_column(Integer, default=20)
    total_syllabus_hours: Mapped[int] = mapped_column(Integer, default=40)
    co_count: Mapped[int] = mapped_column(Integer, default=5)
    syllabus_json: Mapped[str] = mapped_column(Text, default="[]")
    lead_faculty_name: Mapped[str] = mapped_column(String(120), default="Prof. Seema H R")


class TimetableSlot(Base):
    __tablename__ = "timetable_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section: Mapped[str] = mapped_column(String(8), index=True)
    semester: Mapped[int] = mapped_column(Integer, default=5)
    day_of_week: Mapped[str] = mapped_column(String(16), index=True)  # Mon..Sat
    slot_order: Mapped[int] = mapped_column(Integer)  # 1..6
    start_time: Mapped[str] = mapped_column(String(16))
    end_time: Mapped[str] = mapped_column(String(16))
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    subject_name: Mapped[str] = mapped_column(String(160))
    faculty_name: Mapped[str] = mapped_column(String(120))
    room: Mapped[str] = mapped_column(String(32))
    is_lab: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    generated_batch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class FacultyAvailability(Base):
    __tablename__ = "faculty_availability"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    faculty_name: Mapped[str] = mapped_column(String(120), index=True)
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    section: Mapped[str] = mapped_column(String(8))
    on_leave: Mapped[bool] = mapped_column(Boolean, default=False)
    unavailable_days_json: Mapped[str] = mapped_column(Text, default="[]")
    preferred_slots_json: Mapped[str] = mapped_column(Text, default="[1,2,3,4,5,6]")


class ExamSchedule(Base):
    __tablename__ = "exam_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_type: Mapped[str] = mapped_column(String(32), index=True)  # IA-1, IA-2, SEE
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    subject_name: Mapped[str] = mapped_column(String(160))
    semester: Mapped[int] = mapped_column(Integer, default=5)
    exam_date: Mapped[str] = mapped_column(String(32))
    start_time: Mapped[str] = mapped_column(String(16))
    end_time: Mapped[str] = mapped_column(String(16))
    room: Mapped[str] = mapped_column(String(48))


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("student_usn", "subject_code", name="uq_att_usn_subj"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    classes_attended: Mapped[int] = mapped_column(Integer, default=0)
    classes_total: Mapped[int] = mapped_column(Integer, default=0)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InternalMark(Base):
    __tablename__ = "internal_marks"
    __table_args__ = (UniqueConstraint("student_usn", "subject_code", name="uq_marks_usn_subj"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    ia1: Mapped[float] = mapped_column(Float, default=0.0)  # out of 20
    ia2: Mapped[float] = mapped_column(Float, default=0.0)  # out of 20
    assignment: Mapped[float] = mapped_column(Float, default=0.0)  # out of 10
    total_cie: Mapped[float] = mapped_column(Float, default=0.0)  # out of 50
    max_cie: Mapped[float] = mapped_column(Float, default=50.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FeeRecord(Base):
    __tablename__ = "fee_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    fee_type: Mapped[str] = mapped_column(String(80))
    academic_year: Mapped[str] = mapped_column(String(24), default="2026-27")
    amount: Mapped[float] = mapped_column(Float)
    paid_amount: Mapped[float] = mapped_column(Float, default=0.0)
    due_date: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)  # pending | paid | overdue
    receipt_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Notice(Base):
    __tablename__ = "notices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(48), default="General")
    department: Mapped[str] = mapped_column(String(64), default="CSE (AI & ML)")
    namespace: Mapped[str] = mapped_column(String(48), default="public", index=True)  # public | staff_private | management_analytics
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    author_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    doc_type: Mapped[str] = mapped_column(String(48))  # handbook | policy | syllabus | staff_sop | accreditation
    namespace: Mapped[str] = mapped_column(String(48), index=True)  # public | student_shared | staff_private | management_analytics
    source_ref: Mapped[str] = mapped_column(String(160))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    namespace: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(200))
    section_ref: Mapped[str] = mapped_column(String(160))
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")


class FeedbackSurveySession(Base):
    __tablename__ = "feedback_survey_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    faculty_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), default="in_progress", index=True)  # in_progress | completed
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    answers_json: Mapped[str] = mapped_column(Text, default="{}")
    teaching_clarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punctuality: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lab_support: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    co_coverage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overall_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    qualitative_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sentiment: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_code: Mapped[str] = mapped_column(String(24), index=True)
    section: Mapped[str] = mapped_column(String(8), index=True)  # A | B | C
    title: Mapped[str] = mapped_column(String(200))
    material_type: Mapped[str] = mapped_column(String(32), default="notes")  # notes | ppt | question_bank
    uploaded_by_name: Mapped[str] = mapped_column(String(120))
    topics_json: Mapped[str] = mapped_column(Text, default="[]")
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UniversalStudyGuide(Base):
    __tablename__ = "universal_study_guides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_code: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    subject_name: Mapped[str] = mapped_column(String(160))
    merged_from_sections: Mapped[str] = mapped_column(String(64), default="A, B, C")
    study_guide_md: Mapped[str] = mapped_column(Text)
    ppt_outline_json: Mapped[str] = mapped_column(Text, default="[]")
    question_bank_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)  # pending_review | approved | rejected
    approved_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StudentAchievement(Base):
    __tablename__ = "student_achievements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    student_name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32), index=True)  # academic | hackathon | research | sports | volunteer | cultural
    level: Mapped[str] = mapped_column(String(32), default="college")  # college | state | national | international
    description: Mapped[str] = mapped_column(Text)
    evidence_url: Mapped[str] = mapped_column(String(300))
    points: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)  # pending | verified | rejected
    verified_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ParentPreference(Base):
    __tablename__ = "parent_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    phone: Mapped[str] = mapped_column(String(24))
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    opt_in: Mapped[bool] = mapped_column(Boolean, default=True)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")  # en | kn | hi
    quiet_start_hour: Mapped[int] = mapped_column(Integer, default=21)
    quiet_end_hour: Mapped[int] = mapped_column(Integer, default=7)
    daily_cap: Mapped[int] = mapped_column(Integer, default=3)


class ParentAlert(Base):
    __tablename__ = "parent_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_usn: Mapped[str] = mapped_column(String(32), index=True)
    alert_type: Mapped[str] = mapped_column(String(48))  # attendance | marks | fee | exam | remark
    language: Mapped[str] = mapped_column(String(8), default="en")
    message_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(48), default="sent")
    reason: Mapped[str] = mapped_column(String(200), default="Delivered via WhatsApp Gateway")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(32))
    user_query: Mapped[str] = mapped_column(Text)
    eva_response: Mapped[str] = mapped_column(Text)
    intent: Mapped[str] = mapped_column(String(64))
    route_taken: Mapped[str] = mapped_column(String(48))
    citations_json: Mapped[str] = mapped_column(Text, default="[]")
    is_llm_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    rbac_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(80), default="anonymous")
    role: Mapped[str] = mapped_column(String(32), default="anonymous", index=True)
    action: Mapped[str] = mapped_column(String(80))
    namespace_requested: Mapped[str] = mapped_column(String(120), default="")
    namespaces_allowed: Mapped[str] = mapped_column(String(240), default="")
    intent: Mapped[str] = mapped_column(String(64), default="")
    route_taken: Mapped[str] = mapped_column(String(48), default="")
    rbac_status: Mapped[str] = mapped_column(String(32), default="allowed", index=True)  # allowed | blocked | injection_detected
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
