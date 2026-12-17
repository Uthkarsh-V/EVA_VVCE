# E.V.A Architecture & Implementation Walkthrough

This document explains every file, table, security gate, and service implemented in E.V.A.

## 1. Request Lifecycle (E.V.A Core Trust Boundary)
Every chat request to `POST /api/chat/ask` passes through `app/core/router.py` in strict order:
1. **JWT Verification (`app/security/auth.py`)**: Extracts authenticated `User` and role (`student`, `staff`, `management`, `parent`).
2. **RBAC Gate (`app/security/rbac.py`)**:
   - Resolves allowed SQL document namespaces (`public`, `student_shared`, `staff_private`, `management_analytics`).
   - Binds student/parent data queries physically to `user.usn` or `user.parent_of_usn`.
   - Runs `detect_cross_tier_or_injection()` before classification or retrieval to catch prompt injections and cross-USN snooping.
3. **Hybrid Intent Classifier (`app/core/classifier.py`)**:
   - Combines deterministic campus keyword rules with a `scikit-learn` TF-IDF bigram cosine similarity classifier across 22 intents.
4. **Intent Authorization (`is_intent_allowed`)**:
   - Rejects any intent outside the user's tier permissions and writes to `audit_logs`.
5. **Three-Path Router**:
   - **Scripted SQL Tools (`app/core/tools.py`)**: Exact facts (timetables, exams, attendance, CIE marks, fees, notices, syllabus, nudges). Zero hallucination.
   - **Hybrid BM25 + Vector RAG (`app/core/rag.py`)**: Queries `document_chunks` with `WHERE namespace IN allowed_namespaces` **before** scoring, returning `[Source, Section]` citations.
   - **Labelled LLM Fallback (`app/core/llm.py`)**: Answers conceptual academic doubts using Groq/OpenAI (if configured in `.env`) or the built-in Python concept synthesizer, always prepending `⚠️ [AI-Generated Fallback — Not Official VVCE Policy/Record]`.
6. **Immutable Audit Trail (`audit_logs`) & Chat History (`chat_messages`)**.

## 2. Domain Modules (`app/services/`)
- **`survey_engine.py`**: Replaces static IonCUDOS forms with a 5-step conversational survey state machine (Teaching Clarity, Punctuality, Lab Support, CO Coverage, Qualitative Comment + sentiment) feeding NBA indirect CO attainment.
- **`timetable_gen.py`**: Constraint-based weekly scheduler for Sections A/B/C across 6 days × 6 slots. Enforces zero section, faculty, and room clashes, prioritizes subjects with lagging syllabus hours, and substitutes faculty marked on leave.
- **`study_guide.py`**: Merges Section A, B, and C materials per subject using TF-IDF cosine sentence deduplication into 1 Universal Study Guide, 1 PPT Slide Outline, and 1 Question Bank, gated by Senior-Most Professor approval.
- **`parent_loop.py`**: Consent-first WhatsApp gateway simulator supporting English (`en`), Kannada (`kn`), and Hindi (`hi`), enforcing verified phone, opt-in consent, quiet hours (`21:00–07:00`), and daily frequency caps.
- **`achievements.py`**: Tracks student co/extra-curricular achievements with evidence links, weighted points (`category * level`), staff verification, and semester award leaderboards.
- **`analytics.py`**: Management read-only aggregated analytics (never exposing individual student PII) and NBA/NAAC Criterion 3 report builder (`80% Direct CIE + 20% Indirect Survey`).
- **`research.py`**: Live arXiv Atom API search (with offline curated fallback) and copyable IEEE, ACM SIGCONF, and Springer LNCS LaTeX templates.
