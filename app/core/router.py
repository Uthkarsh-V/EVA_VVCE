"""E.V.A Core Trust Boundary Router: RBAC Gate -> Classifier -> Tool / RAG / Labelled Fallback -> Audit."""

import json
from sqlalchemy.orm import Session

from app.core.classifier import get_classifier
from app.core.llm import generate_labelled_fallback, generate_mentor_with_thinking
from app.core.rag import format_cited_rag_answer, retrieve_with_rbac
from app.core.tools import (
    tool_achievements_lookup,
    tool_attendance_lookup,
    tool_exam_schedule,
    tool_fee_dues,
    tool_internal_marks,
    tool_notices_lookup,
    tool_proactive_nudges,
    tool_staff_attendance_summary,
    tool_study_plan,
    tool_syllabus_lookup,
    tool_timetable_lookup,
    tool_universal_study_guide,
)
from app.models import ChatMessage, User
from app.schemas import ChatResponse, Citation
from app.security.rbac import (
    build_rbac_context,
    detect_cross_tier_or_injection,
    is_intent_allowed,
    log_audit_event,
)
from app.services.analytics import get_management_analytics, generate_nba_naac_report


def process_eva_query(
    db: Session,
    user: User,
    query: str,
    persona: str = "auto",
    attachment: dict | None = None,
) -> ChatResponse:
    """
    Execute the complete E.V.A pipeline inside the Trust Boundary:
    1. Build RBAC context (resolve permitted retrieval namespaces).
    2. Check for prompt-injection / cross-USN snooping BEFORE classification/retrieval.
    3. Classify intent deterministically + via TF-IDF cosine (or handle attached file).
    4. Verify role authorization for the classified intent.
    5. Route to Scripted SQL Tool, RBAC-filtered Hybrid RAG, or Labelled Gemini/Mentor.
    6. Persist audit log and chat history.
    """
    # Normalize WhatsApp-style "@eva ..." or slash-command prefixes
    normalized_query = query.strip()
    if normalized_query.lower().startswith("@eva"):
        normalized_query = normalized_query[4:].lstrip(" :,-")
    elif normalized_query.startswith("/"):
        normalized_query = normalized_query[1:].strip()

    ctx = build_rbac_context(user)
    display_query = f"[📎 {attachment['filename']}] {query}" if attachment else query

    # Step 1 & 2: Pre-retrieval RBAC & prompt-injection guard (scans query + uploaded file text)
    guard_text = normalized_query
    if attachment and attachment.get("extracted_text"):
        guard_text = f"{normalized_query}\n{attachment['extracted_text'][:2500]}"
    blocked, block_reason = detect_cross_tier_or_injection(guard_text, ctx)
    if blocked:
        log_audit_event(
            db,
            user=user,
            action="chat_file_query" if attachment else "chat_query",
            namespace_requested="cross_tier_or_injection",
            namespaces_allowed=ctx.all_namespaces_display,
            intent="blocked_pre_retrieval",
            route_taken="blocked_rbac",
            rbac_status="injection_detected",
            detail=f"Query='{display_query[:180]}' | Reason={block_reason}",
        )
        _save_chat(db, user, display_query, block_reason, "blocked_pre_retrieval", "blocked_rbac", [], False, True)
        return ChatResponse(
            answer=block_reason,
            intent="blocked_pre_retrieval",
            confidence=1.0,
            route_taken="blocked_rbac",
            allowed_namespaces=ctx.all_namespaces_display,
            citations=[],
            is_llm_fallback=False,
            rbac_blocked=True,
            thinking=f"1. RBAC Trust Boundary (`{user.role}`) scanned input.\n2. Detected restricted pattern or cross-USN access attempt.\n3. Halted execution before SQL/RAG/LLM.",
        )

    # Step 3: Intent classification
    pred = get_classifier().classify(normalized_query)
    if attachment:
        pred.intent = "file_analysis"
        pred.confidence = 0.98
        pred.method = "multimodal_file"

    # Step 4: Intent-level RBAC gate
    if not attachment and not is_intent_allowed(pred.intent, ctx):
        denial = (
            f"Access Denied by E.V.A RBAC Gate: your role (`{user.role}`) does not have permission "
            f"for the `{pred.intent}` namespace/tool."
        )
        log_audit_event(
            db,
            user=user,
            action="chat_query",
            namespace_requested=pred.intent,
            namespaces_allowed=ctx.all_namespaces_display,
            intent=pred.intent,
            route_taken="blocked_rbac",
            rbac_status="blocked",
            detail=f"Denied intent '{pred.intent}' for role '{user.role}'",
        )
        _save_chat(db, user, query, denial, pred.intent, "blocked_rbac", [], False, True)
        return ChatResponse(
            answer=denial,
            intent=pred.intent,
            confidence=pred.confidence,
            route_taken="blocked_rbac",
            allowed_namespaces=ctx.all_namespaces_display,
            citations=[],
            is_llm_fallback=False,
            rbac_blocked=True,
        )

    # Step 5: Route execution
    answer = ""
    route_taken = "scripted_tool"
    citations: list[Citation] = []
    structured_data = None
    is_fallback = False
    persona_used = persona
    follow_ups: list[str] = []

    thinking_trace = ""
    if attachment:
        route_taken = "llm_fallback"
        is_fallback = True
        answer, persona_used, follow_ups, thinking_trace = generate_mentor_with_thinking(
            normalized_query,
            user.role,
            persona=persona,
            db=db,
            user=user,
            attachment=attachment,
        )
    elif pred.intent == "timetable_lookup":
        answer, structured_data = tool_timetable_lookup(db, user, normalized_query)
        follow_ups = ["When is my next exam?", "What is my attendance percentage?", "Any urgent reminders?"]
    elif pred.intent == "exam_schedule":
        answer, structured_data = tool_exam_schedule(db, user, normalized_query)
        follow_ups = ["Make a study plan for my exams", "Open Universal Study Guides", "Show my internal marks"]
    elif pred.intent == "attendance_lookup":
        answer, structured_data = tool_attendance_lookup(db, ctx, normalized_query)
        follow_ups = ["What does the handbook say about condonation?", "Help me plan around my records", "Show my CIE marks"]
    elif pred.intent == "internal_marks":
        answer, structured_data = tool_internal_marks(db, ctx, normalized_query)
        follow_ups = ["How can I improve my exam prep?", "Show my attendance percentage", "When is my next exam?"]
    elif pred.intent == "fee_dues":
        if user.role == "management":
            data = get_management_analytics(db)
            answer = (
                f"**Aggregated Fee Collection Summary (Management View — No Individual PII):**\n"
                f"- Total Billed: ₹{data['fees']['total_billed']:,.0f}\n"
                f"- Total Collected: ₹{data['fees']['total_collected']:,.0f}\n"
                f"- Total Pending/Overdue: ₹{data['fees']['total_pending']:,.0f}"
            )
            structured_data = data["fees"]
            follow_ups = ["Generate NBA accreditation report", "Show management analytics"]
        else:
            answer, structured_data = tool_fee_dues(db, ctx, normalized_query)
            follow_ups = ["Any urgent deadlines for me?", "Show my timetable"]
    elif pred.intent == "notices_lookup":
        answer, structured_data = tool_notices_lookup(db, ctx, normalized_query)
        follow_ups = ["Show my exam schedule", "Check my proactive nudges"]
    elif pred.intent == "syllabus_lookup":
        answer, structured_data = tool_syllabus_lookup(db, user, normalized_query)
        follow_ups = ["Open Universal Study Guide", "Teach me Backpropagation step-by-step"]
    elif pred.intent == "proactive_nudges":
        answer, structured_data = tool_proactive_nudges(db, ctx)
        follow_ups = ["Make a study plan from my records", "Show my pending fee dues"]
    elif pred.intent == "study_plan":
        answer, structured_data = tool_study_plan(db, ctx, normalized_query)
        follow_ups = ["Open Universal Study Guides", "Check my upcoming exam schedule", "Help me focus without stress"]
    elif pred.intent == "achievements_lookup":
        answer, structured_data = tool_achievements_lookup(db, ctx)
        follow_ups = ["Give me a career & internship roadmap", "Tips for hackathon & viva pitch"]
    elif pred.intent == "universal_study_guide":
        answer, structured_data = tool_universal_study_guide(db, ctx, normalized_query)
        follow_ups = ["Explain Transformer Self-Attention", "Quiz me on Machine Learning"]
    elif pred.intent == "staff_attendance_summary":
        answer, structured_data = tool_staff_attendance_summary(db)
        follow_ups = ["What are faculty casual leave rules?", "Show latest campus notices"]
    elif pred.intent == "staff_draft_notice":
        answer = (
            "You can draft and immediately publish notices in the **Staff Studio → Notice & Lesson Plan Drafter** tab, "
            "or ask `/api/staff/notices/draft` with your topic and target namespace (`public` or `staff_private`)."
        )
        follow_ups = ["Show class attendance summary", "What are faculty casual leave rules?"]
    elif pred.intent == "staff_survey_results":
        answer = (
            "Open **Staff Studio → Feedback & OBE Attainment** to inspect live conversational survey ratings "
            "and CO attainment percentages across your courses."
        )
        follow_ups = ["Show class attendance summary"]
    elif pred.intent == "management_analytics":
        data = get_management_analytics(db)
        answer = (
            f"**Management Aggregated Analytics (Read-Only, Zero Individual PII)**\n"
            f"- Students Tracked: `{data['total_students']}` | Overall Avg Attendance: `{data['overall_attendance_pct']}%`\n"
            f"- At-Risk Cohort (<75% attendance): `{data['at_risk_count']}` students\n"
            f"- Fee Collection: `₹{data['fees']['total_collected']:,.0f}` / `₹{data['fees']['total_billed']:,.0f}`\n"
            f"- Open the **Management** tab for full charts, NBA/NAAC report export, and timetable generation."
        )
        structured_data = data
        follow_ups = ["Generate NBA accreditation report", "What is the NBA Criterion 3 threshold?"]
    elif pred.intent == "management_accreditation":
        report = generate_nba_naac_report(db)
        answer = report["markdown_summary"]
        structured_data = report
        follow_ups = ["Show management analytics"]
    elif pred.intent == "timetable_generate":
        answer = (
            "Open **Management / Staff → Timetable Generator** to run E.V.A's constraint-based clash-free scheduler "
            "(prioritizes lagging syllabus hours and regenerates around faculty leave)."
        )
    elif pred.intent == "feedback_survey":
        answer = (
            "Let's run an AI-guided faculty feedback survey! Switch to the **Feedback Surveys** tab and click "
            "**Start Conversational Survey** for any subject—no static IonCUDOS forms needed."
        )
    elif pred.intent == "arxiv_research":
        answer = (
            "Open the **Research & Templates** tab to search arXiv papers, generate structured summaries, "
            "and download IEEE, ACM, or Springer LNCS paper templates."
        )
        follow_ups = ["Explain Transformers & RAG", "Give me project viva tips"]
    elif pred.intent == "parent_alerts":
        answer = (
            "Open the **Parent WhatsApp Loop** tab to configure opt-in consent, quiet hours, daily caps, "
            "and trigger alerts in English, Kannada (ಕನ್ನಡ), or Hindi (हिन्दी)."
        )
    elif pred.intent in {"handbook_rag", "staff_policy_rag"}:
        route_taken = "rag"
        citations = retrieve_with_rbac(db, normalized_query, ctx.allowed_doc_namespaces, top_k=3)
        answer = format_cited_rag_answer(normalized_query, citations)
        follow_ups = ["What are the library borrowing rules?", "Explain CIE & SEE passing criteria"]
    else:
        # Only try handbook RAG on short non-educational queries to prevent study notes/prompts from matching library rules
        allow_rag_probe = pred.method != "mentor_rule" and len(normalized_query) <= 180
        rag_hits = retrieve_with_rbac(db, normalized_query, ctx.allowed_doc_namespaces, top_k=2) if allow_rag_probe else []
        if rag_hits and rag_hits[0].score >= 0.56:
            route_taken = "rag"
            citations = rag_hits
            answer = format_cited_rag_answer(normalized_query, citations)
            follow_ups = ["Tell me more from the handbook", "Check my attendance percentage"]
        else:
            route_taken = "llm_fallback"
            is_fallback = True
            answer, persona_used, follow_ups, thinking_trace = generate_mentor_with_thinking(
                normalized_query,
                user.role,
                persona=persona,
                db=db,
                user=user,
            )

    if not thinking_trace:
        if route_taken == "rag":
            thinking_trace = (
                f"1. RBAC Check: `{user.role}` allowed namespaces `{', '.join(ctx.allowed_doc_namespaces)}`.\n"
                f"2. Intent: `{pred.intent}` (`{pred.method}`, conf `{pred.confidence}`).\n"
                f"3. Retrieval: Ranked via 55% BM25 + 45% TF-IDF cosine; returned `{len(citations)}` cited passage(s)."
            )
        else:
            thinking_trace = (
                f"1. RBAC Check: Verified `{user.role}` isolation across `{', '.join(ctx.all_namespaces_display)}`.\n"
                f"2. Intent: `{pred.intent}` (`{pred.method}`, conf `{pred.confidence}`).\n"
                f"3. Execution: Ran deterministic SQL tool directly on PostgreSQL/SQLite (zero hallucination)."
            )
    elif route_taken == "llm_fallback":
        thinking_trace = (
            f"0. RBAC Gate Passed (`{user.role}` | `{pred.intent}` conf `{pred.confidence}`).\n"
            + thinking_trace
        )

    # Step 6: Audit log + chat persistence
    log_audit_event(
        db,
        user=user,
        action="chat_file_query" if attachment else "chat_query",
        namespace_requested=pred.intent,
        namespaces_allowed=ctx.all_namespaces_display,
        intent=pred.intent,
        route_taken=route_taken,
        rbac_status="allowed",
        detail=f"Method={pred.method} Persona={persona_used} Conf={pred.confidence} Citations={len(citations)}",
    )
    _save_chat(db, user, display_query, answer, pred.intent, route_taken, citations, is_fallback, False)

    return ChatResponse(
        answer=answer,
        intent=pred.intent,
        confidence=pred.confidence,
        route_taken=route_taken,
        allowed_namespaces=ctx.all_namespaces_display,
        citations=citations,
        is_llm_fallback=is_fallback,
        rbac_blocked=False,
        persona_used=persona_used,
        follow_ups=follow_ups,
        thinking=thinking_trace,
        structured_data=structured_data,
    )


def _save_chat(
    db: Session,
    user: User,
    query: str,
    answer: str,
    intent: str,
    route_taken: str,
    citations: list[Citation],
    is_llm_fallback: bool,
    rbac_blocked: bool,
) -> None:
    msg = ChatMessage(
        user_id=user.id,
        role=user.role,
        user_query=query,
        eva_response=answer,
        intent=intent,
        route_taken=route_taken,
        citations_json=json.dumps([c.model_dump() for c in citations]),
        is_llm_fallback=is_llm_fallback,
        rbac_blocked=rbac_blocked,
    )
    db.add(msg)
    db.commit()
