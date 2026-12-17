"""Staff Tier Routes: attendance/marks updates, notice drafting, study materials, achievement verification."""

from datetime import datetime, timezone
import io
import json

from docx import Document as DocxDocument
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.tools import tool_staff_attendance_summary
from app.database import get_db
from app.models import (
    AttendanceRecord,
    DocumentChunk,
    InternalMark,
    KnowledgeDocument,
    Notice,
    StudyMaterial,
    Subject,
    User,
)
from app.schemas import (
    AchievementVerifyRequest,
    AttendanceUpdateRequest,
    MarksUpdateRequest,
    NoticeCreateRequest,
    NoticeDraftRequest,
    StudyMaterialUploadRequest,
)
from app.security.auth import require_roles
from app.security.rbac import log_audit_event
from app.services.achievements import verify_achievement

router = APIRouter(prefix="/api/staff", tags=["Staff Tier"])


@router.get("/overview")
def staff_overview(
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    _, att_data = tool_staff_attendance_summary(db)
    subjects = db.query(Subject).order_by(Subject.code).all()
    students = db.query(User).filter(User.role == "student").order_by(User.usn).all()
    return {
        "staff_name": current_user.full_name,
        "is_senior_professor": current_user.is_senior_professor,
        "attendance_summary": att_data["students"],
        "subjects": [
            {
                "code": s.code,
                "name": s.name,
                "lead_faculty": s.lead_faculty_name,
                "syllabus_completed": s.syllabus_hours_completed,
                "syllabus_total": s.total_syllabus_hours,
            }
            for s in subjects
        ],
        "students": [{"usn": st.usn, "name": st.full_name, "section": st.section} for st in students],
    }


@router.post("/attendance/update")
def update_attendance(
    payload: AttendanceUpdateRequest,
    current_user: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.student_usn == payload.student_usn,
            AttendanceRecord.subject_code == payload.subject_code,
        )
        .first()
    )
    if not rec:
        rec = AttendanceRecord(
            student_usn=payload.student_usn,
            subject_code=payload.subject_code,
            classes_attended=payload.classes_attended,
            classes_total=payload.classes_total,
        )
        db.add(rec)
    else:
        rec.classes_attended = payload.classes_attended
        rec.classes_total = payload.classes_total
        rec.last_updated = datetime.now(timezone.utc)
    db.commit()
    log_audit_event(
        db,
        user=current_user,
        action="staff_attendance_update",
        namespace_requested="staff_private",
        namespaces_allowed=["staff_private"],
        intent="staff_attendance_summary",
        route_taken="staff_tool",
        detail=f"Updated {payload.student_usn} {payload.subject_code}: {payload.classes_attended}/{payload.classes_total}",
    )
    return {"message": "Attendance updated.", "percentage": round((rec.classes_attended / rec.classes_total) * 100, 1)}


@router.post("/marks/update")
def update_marks(
    payload: MarksUpdateRequest,
    current_user: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
):
    total = round(payload.ia1 + payload.ia2 + payload.assignment, 1)
    rec = (
        db.query(InternalMark)
        .filter(
            InternalMark.student_usn == payload.student_usn,
            InternalMark.subject_code == payload.subject_code,
        )
        .first()
    )
    if not rec:
        rec = InternalMark(
            student_usn=payload.student_usn,
            subject_code=payload.subject_code,
            ia1=payload.ia1,
            ia2=payload.ia2,
            assignment=payload.assignment,
            total_cie=total,
        )
        db.add(rec)
    else:
        rec.ia1 = payload.ia1
        rec.ia2 = payload.ia2
        rec.assignment = payload.assignment
        rec.total_cie = total
        rec.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "CIE marks updated.", "total_cie": total}


@router.post("/notices/draft")
def draft_notice(
    payload: NoticeDraftRequest,
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    title = f"[CSE-AIML] {payload.topic.strip().title()}"
    body = (
        f"Attention {'Faculty & Staff' if payload.namespace == 'staff_private' else 'All CSE (AI & ML) Students'}: "
        f"Regarding {payload.topic.strip()}, please ensure timely compliance with department guidelines and "
        f"check the E.V.A portal for exact schedules and submission slots. — Issued by {current_user.full_name}."
    )
    published_id = None
    if payload.publish:
        n = Notice(
            title=title,
            body=body,
            category=payload.category,
            namespace=payload.namespace,
            pinned=False,
            author_name=current_user.full_name,
        )
        db.add(n)
        db.commit()
        db.refresh(n)
        published_id = n.id
    return {"title": title, "body": body, "namespace": payload.namespace, "published_id": published_id}


@router.post("/notices")
def publish_notice(
    payload: NoticeCreateRequest,
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    n = Notice(
        title=payload.title,
        body=payload.body,
        category=payload.category,
        namespace=payload.namespace,
        pinned=payload.pinned,
        author_name=current_user.full_name,
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return {"id": n.id, "title": n.title, "namespace": n.namespace}


@router.post("/materials")
def upload_study_material(
    payload: StudyMaterialUploadRequest,
    current_user: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
):
    subj = db.query(Subject).filter(Subject.code == payload.subject_code).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Subject code not found.")
    mat = StudyMaterial(
        subject_code=payload.subject_code,
        section=payload.section.upper(),
        title=payload.title,
        material_type=payload.material_type,
        uploaded_by_name=current_user.full_name,
        topics_json=json.dumps(payload.topics),
        content=payload.content,
    )
    db.add(mat)
    db.commit()
    db.refresh(mat)
    return {"id": mat.id, "subject_code": mat.subject_code, "section": mat.section, "title": mat.title}


def _split_into_chunks(text: str, max_chars: int = 550) -> list[str]:
    paras = [p.strip() for p in text.splitlines() if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paras:
        if len(buf) + len(p) + 1 <= max_chars:
            buf = f"{buf}\n{p}".strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    return chunks or [text.strip()[:max_chars]]


@router.post("/documents/upload")
async def upload_knowledge_document(
    title: str = Form(...),
    doc_type: str = Form("policy"),
    namespace: str = Form("public"),
    source_ref: str = Form("VVCE-UPLOAD"),
    content_text: str = Form(""),
    file: UploadFile | None = File(None),
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    """Upload a real .txt/.md/.docx document (or text) and index chunks into RBAC-filtered Hybrid RAG."""
    allowed_ns = {"public", "student_shared", "staff_private"}
    if current_user.role == "management":
        allowed_ns.add("management_analytics")
    if namespace not in allowed_ns:
        raise HTTPException(status_code=403, detail=f"Role '{current_user.role}' cannot publish to namespace '{namespace}'.")

    extracted = content_text.strip()
    if file and file.filename:
        raw = await file.read()
        fname = file.filename.lower()
        if fname.endswith(".docx"):
            doc_obj = DocxDocument(io.BytesIO(raw))
            extracted = "\n".join(p.text for p in doc_obj.paragraphs if p.text.strip())
        elif fname.endswith((".txt", ".md", ".csv")):
            extracted = raw.decode("utf-8", errors="ignore").strip()
        else:
            raise HTTPException(status_code=400, detail="Supported file types: .txt, .md, .csv, .docx")

    if len(extracted) < 20:
        raise HTTPException(status_code=400, detail="Document content is too short (minimum 20 characters).")

    doc = KnowledgeDocument(
        title=title.strip(),
        doc_type=doc_type,
        namespace=namespace,
        source_ref=source_ref.strip() or "VVCE-DOC",
        content=extracted,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    parts = _split_into_chunks(extracted)
    chunk_rows = [
        DocumentChunk(
            document_id=doc.id,
            namespace=namespace,
            title=doc.title,
            section_ref=f"{doc.source_ref} — Part {idx + 1}",
            chunk_index=idx,
            content=part,
        )
        for idx, part in enumerate(parts)
    ]
    db.add_all(chunk_rows)
    db.commit()

    log_audit_event(
        db,
        user=current_user,
        action="knowledge_doc_upload",
        namespace_requested=namespace,
        namespaces_allowed=list(allowed_ns),
        intent="handbook_rag",
        route_taken="rag_indexer",
        detail=f"Indexed doc id={doc.id} '{doc.title}' ({len(chunk_rows)} chunks) into '{namespace}'",
    )
    return {
        "document_id": doc.id,
        "title": doc.title,
        "namespace": namespace,
        "chunks_indexed": len(chunk_rows),
    }


@router.post("/achievements/{achievement_id}/verify")
def staff_verify_achievement(
    achievement_id: int,
    payload: AchievementVerifyRequest,
    current_user: User = Depends(require_roles("staff", "management")),
    db: Session = Depends(get_db),
):
    try:
        item = verify_achievement(db, current_user, achievement_id, payload.decision)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": item.id, "status": item.status, "points": item.points, "verified_by": item.verified_by_name}
