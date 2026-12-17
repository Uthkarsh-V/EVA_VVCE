"""Universal Study Guide Merger across AIML Sections A, B, C + Senior Professor Approval."""

import json
from datetime import datetime, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.models import StudyMaterial, Subject, UniversalStudyGuide, User


def _deduplicate_sentences(chunks: list[str], threshold: float = 0.72) -> list[str]:
    """Merge overlapping explanations across Section A, B, and C materials using TF-IDF similarity."""
    cleaned = [c.strip() for c in chunks if len(c.strip()) > 20]
    if not cleaned:
        return []
    kept: list[str] = []
    for candidate in cleaned:
        if not kept:
            kept.append(candidate)
            continue
        vec = TfidfVectorizer(stop_words="english").fit_transform(kept + [candidate])
        sims = cosine_similarity(vec[-1], vec[:-1])[0]
        if float(sims.max()) < threshold:
            kept.append(candidate)
    return kept


def generate_universal_guide_for_subject(db: Session, subject_code: str) -> UniversalStudyGuide:
    """
    Ingest materials from Sections A, B, C for `subject_code`, merge by topic,
    and produce 1 Universal Study Guide, 1 PPT Slide Outline, and 1 Question Bank
    in `pending_review` state awaiting the Senior-Most Professor's approval.
    """
    subject = db.query(Subject).filter(Subject.code == subject_code).first()
    if not subject:
        raise ValueError(f"Subject '{subject_code}' not found.")

    materials = (
        db.query(StudyMaterial)
        .filter(StudyMaterial.subject_code == subject_code)
        .order_by(StudyMaterial.section, StudyMaterial.created_at)
        .all()
    )
    if not materials:
        raise ValueError(f"No section study materials found for '{subject_code}'.")

    sections_present = sorted({m.section for m in materials})
    all_topics: list[str] = []
    raw_paragraphs: list[str] = []
    source_credits: list[str] = []

    for m in materials:
        topics = json.loads(m.topics_json or "[]")
        for t in topics:
            if t not in all_topics:
                all_topics.append(t)
        source_credits.append(f"Section {m.section}: *{m.title}* ({m.uploaded_by_name})")
        for para in m.content.split("\n"):
            if para.strip():
                raw_paragraphs.append(para.strip())

    merged_points = _deduplicate_sentences(raw_paragraphs)

    md_lines = [
        f"# Universal Study Guide — `{subject.code}` {subject.name}",
        f"**Department:** {subject.department} | **Merged Sections:** {', '.join(sections_present)}",
        "\n## Contributing Section Materials",
    ]
    for sc in source_credits:
        md_lines.append(f"- {sc}")

    md_lines.append("\n## Unified Topic Map")
    for idx, topic in enumerate(all_topics or json.loads(subject.syllabus_json or "[]"), 1):
        md_lines.append(f"{idx}. **{topic}**")

    md_lines.append("\n## Consolidated Concept Synthesis (Deduplicated Across Sections)")
    for pt in merged_points:
        md_lines.append(f"- {pt}")

    study_guide_md = "\n".join(md_lines)

    # Build 6-8 slide Universal PPT outline
    topics_for_slides = all_topics or [f"Module {i}" for i in range(1, 6)]
    ppt_outline = [
        {
            "slide_no": 1,
            "title": f"{subject.code}: {subject.name} — Universal Deck",
            "bullets": [f"Merged across AIML Sections {', '.join(sections_present)}", f"Lead Coordinator: {subject.lead_faculty_name}"],
        }
    ]
    for i, topic in enumerate(topics_for_slides[:6], 2):
        matching_pts = [p for p in merged_points if any(w.lower() in p.lower() for w in topic.split() if len(w) > 3)]
        ppt_outline.append({
            "slide_no": i,
            "title": topic,
            "bullets": (matching_pts[:3] or merged_points[:2]),
        })

    # Build Universal Question Bank
    question_bank = []
    for i, topic in enumerate(topics_for_slides[:5], 1):
        question_bank.append({
            "q_no": i,
            "marks": 10 if i % 2 == 0 else 8,
            "co": f"CO{min(i, subject.co_count)}",
            "question": f"Explain {topic} in detail with architecture/mathematical formulation and an AIML use case.",
        })

    existing = db.query(UniversalStudyGuide).filter(UniversalStudyGuide.subject_code == subject.code).first()
    if existing:
        existing.merged_from_sections = ", ".join(sections_present)
        existing.study_guide_md = study_guide_md
        existing.ppt_outline_json = json.dumps(ppt_outline)
        existing.question_bank_json = json.dumps(question_bank)
        existing.status = "pending_review"
        existing.approved_by_name = None
        existing.approved_at = None
        db.commit()
        db.refresh(existing)
        return existing

    guide = UniversalStudyGuide(
        subject_code=subject.code,
        subject_name=subject.name,
        merged_from_sections=", ".join(sections_present),
        study_guide_md=study_guide_md,
        ppt_outline_json=json.dumps(ppt_outline),
        question_bank_json=json.dumps(question_bank),
        status="pending_review",
    )
    db.add(guide)
    db.commit()
    db.refresh(guide)
    return guide


def approve_universal_guide(db: Session, guide_id: int, professor: User, approve: bool = True) -> UniversalStudyGuide:
    if not professor.is_senior_professor and professor.role != "management":
        raise PermissionError("Only the Senior-Most Professor (or Management) can approve Universal Study Guides.")
    guide = db.query(UniversalStudyGuide).filter(UniversalStudyGuide.id == guide_id).first()
    if not guide:
        raise ValueError("Universal study guide not found.")
    guide.status = "approved" if approve else "rejected"
    guide.approved_by_name = professor.full_name
    guide.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(guide)
    return guide
