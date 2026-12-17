"""AI-Guided Conversational Faculty Feedback Survey Engine (IonCUDOS Replacement)."""

import json
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import FeedbackSurveySession, Subject, User


SURVEY_PROMPTS = {
    1: (
        "Step 1/5 — **Teaching Clarity & Concept Delivery**: On a scale of **1 to 5** "
        "(or describe in words like 'excellent', 'good', 'average'), how clearly did {faculty} explain concepts in `{code}` ({name})?"
    ),
    2: (
        "Step 2/5 — **Punctuality & Class Engagement**: From **1 to 5**, how would you rate class regularity, "
        "time management, and interactive engagement?"
    ),
    3: (
        "Step 3/5 — **Lab, Assignments & Practical Support**: From **1 to 5**, how helpful were the tutorials, "
        "assignments, and practical demonstrations?"
    ),
    4: (
        "Step 4/5 — **Course Outcomes (CO) & Syllabus Coverage**: From **1 to 5**, how effectively were the "
        "Course Outcomes and syllabus modules covered before exams?"
    ),
    5: (
        "Step 5/5 — **Qualitative Feedback**: Share any specific appreciation or constructive suggestion "
        "for `{code}` ({name}) in your own words."
    ),
}

WORD_TO_SCORE = {
    "excellent": 5.0,
    "outstanding": 5.0,
    "amazing": 5.0,
    "great": 4.5,
    "very good": 4.5,
    "good": 4.0,
    "nice": 4.0,
    "decent": 3.5,
    "average": 3.0,
    "okay": 3.0,
    "ok": 3.0,
    "below average": 2.0,
    "poor": 2.0,
    "bad": 1.5,
    "terrible": 1.0,
}


def parse_rating(text: str) -> float:
    """Extract a 1.0–5.0 score from numeric input or natural-language sentiment."""
    m = re.search(r"\b([1-5](?:\.\d+)?)\b", text)
    if m:
        val = float(m.group(1))
        return max(1.0, min(5.0, val))
    low = text.lower()
    for phrase, score in WORD_TO_SCORE.items():
        if phrase in low:
            return score
    return 4.0


def classify_sentiment(comment: str, avg_score: float) -> str:
    low = comment.lower()
    neg_words = ["rush", "fast", "unclear", "late", "boring", "hard", "difficult", "bad", "poor", "improve"]
    pos_words = ["clear", "helpful", "great", "good", "excellent", "engaging", "best", "love", "patient"]
    pos_hits = sum(1 for w in pos_words if w in low)
    neg_hits = sum(1 for w in neg_words if w in low)
    if avg_score >= 4.0 and neg_hits == 0:
        return "positive"
    if neg_hits > pos_hits or avg_score < 3.0:
        return "critical"
    return "constructive"


def start_survey(db: Session, student: User, subject_code: str) -> dict:
    subject = db.query(Subject).filter(Subject.code == subject_code).first()
    if not subject:
        raise ValueError(f"Subject '{subject_code}' not found.")

    existing = (
        db.query(FeedbackSurveySession)
        .filter(
            FeedbackSurveySession.student_usn == student.usn,
            FeedbackSurveySession.subject_code == subject.code,
            FeedbackSurveySession.status == "in_progress",
        )
        .first()
    )
    if existing:
        step = existing.current_step
        prompt = SURVEY_PROMPTS[step].format(
            faculty=existing.faculty_name, code=subject.code, name=subject.name
        )
        return {
            "session_id": existing.id,
            "subject_code": subject.code,
            "subject_name": subject.name,
            "faculty_name": existing.faculty_name,
            "status": existing.status,
            "current_step": step,
            "eva_prompt": prompt,
        }

    session = FeedbackSurveySession(
        student_usn=student.usn or student.username,
        subject_code=subject.code,
        faculty_name=subject.lead_faculty_name,
        status="in_progress",
        current_step=1,
        answers_json="{}",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    prompt = SURVEY_PROMPTS[1].format(
        faculty=session.faculty_name, code=subject.code, name=subject.name
    )
    return {
        "session_id": session.id,
        "subject_code": subject.code,
        "subject_name": subject.name,
        "faculty_name": session.faculty_name,
        "status": session.status,
        "current_step": 1,
        "eva_prompt": prompt,
    }


def process_survey_reply(db: Session, student: User, session_id: int, message: str) -> dict:
    session = (
        db.query(FeedbackSurveySession)
        .filter(
            FeedbackSurveySession.id == session_id,
            FeedbackSurveySession.student_usn == (student.usn or student.username),
        )
        .first()
    )
    if not session:
        raise ValueError("Survey session not found for your account.")
    if session.status == "completed":
        return {
            "session_id": session.id,
            "status": "completed",
            "current_step": 5,
            "eva_prompt": "This feedback survey is already completed. Thank you!",
            "overall_rating": session.overall_rating,
        }

    subject = db.query(Subject).filter(Subject.code == session.subject_code).first()
    subj_name = subject.name if subject else session.subject_code
    answers = json.loads(session.answers_json or "{}")
    step = session.current_step

    if step == 1:
        score = parse_rating(message)
        session.teaching_clarity = score
        answers["step_1_clarity"] = {"raw": message, "score": score}
    elif step == 2:
        score = parse_rating(message)
        session.punctuality = score
        answers["step_2_punctuality"] = {"raw": message, "score": score}
    elif step == 3:
        score = parse_rating(message)
        session.lab_support = score
        answers["step_3_lab_support"] = {"raw": message, "score": score}
    elif step == 4:
        score = parse_rating(message)
        session.co_coverage = score
        answers["step_4_co_coverage"] = {"raw": message, "score": score}
    elif step == 5:
        session.qualitative_comment = message.strip()
        scores = [
            session.teaching_clarity or 4.0,
            session.punctuality or 4.0,
            session.lab_support or 4.0,
            session.co_coverage or 4.0,
        ]
        overall = round(sum(scores) / len(scores), 2)
        session.overall_rating = overall
        session.sentiment = classify_sentiment(message, overall)
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        answers["step_5_comment"] = {"raw": message, "sentiment": session.sentiment}
        session.answers_json = json.dumps(answers)
        db.commit()
        return {
            "session_id": session.id,
            "status": "completed",
            "current_step": 5,
            "overall_rating": overall,
            "sentiment": session.sentiment,
            "eva_prompt": (
                f"Thank you! Your conversational feedback for `{session.subject_code}` ({subj_name}) "
                f"with **{session.faculty_name}** is recorded.\n"
                f"- **Computed Overall Score:** `{overall}/5.0` | **Sentiment:** `{session.sentiment}`\n"
                f"- Your input directly updates VVCE's OBE Course Outcome attainment metrics."
            ),
        }

    next_step = step + 1
    session.current_step = next_step
    session.answers_json = json.dumps(answers)
    db.commit()

    next_prompt = SURVEY_PROMPTS[next_step].format(
        faculty=session.faculty_name, code=session.subject_code, name=subj_name
    )
    return {
        "session_id": session.id,
        "status": "in_progress",
        "current_step": next_step,
        "eva_prompt": f"Got it (recorded `{answers[list(answers.keys())[-1]]['score']}/5`).\n\n{next_prompt}",
    }


def get_obe_survey_summary(db: Session) -> list[dict]:
    """Aggregate completed conversational surveys into OBE CO attainment indicators."""
    completed = db.query(FeedbackSurveySession).filter(FeedbackSurveySession.status == "completed").all()
    subjects = {s.code: s for s in db.query(Subject).all()}
    grouped: dict[str, list[FeedbackSurveySession]] = {}
    for item in completed:
        grouped.setdefault(item.subject_code, []).append(item)

    results = []
    for code, subj in subjects.items():
        items = grouped.get(code, [])
        if items:
            avg_clarity = round(sum(x.teaching_clarity or 0 for x in items) / len(items), 2)
            avg_punct = round(sum(x.punctuality or 0 for x in items) / len(items), 2)
            avg_lab = round(sum(x.lab_support or 0 for x in items) / len(items), 2)
            avg_co = round(sum(x.co_coverage or 0 for x in items) / len(items), 2)
            avg_overall = round(sum(x.overall_rating or 0 for x in items) / len(items), 2)
            indirect_obe_level = round((avg_overall / 5.0) * 3.0, 2)  # NBA 3-point scale
            comments = [x.qualitative_comment for x in items if x.qualitative_comment]
        else:
            avg_clarity = avg_punct = avg_lab = avg_co = avg_overall = 0.0
            indirect_obe_level = 0.0
            comments = []
        results.append({
            "subject_code": code,
            "subject_name": subj.name,
            "faculty_name": subj.lead_faculty_name,
            "responses_count": len(items),
            "avg_clarity": avg_clarity,
            "avg_punctuality": avg_punct,
            "avg_lab_support": avg_lab,
            "avg_co_coverage": avg_co,
            "avg_overall": avg_overall,
            "indirect_obe_level_3pt": indirect_obe_level,
            "recent_comments": comments[-3:],
        })
    return results
