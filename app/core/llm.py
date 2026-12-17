"""Conversational Teacher / Friend / Resource-Person Agent & Labelled LLM Fallback."""

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AttendanceRecord, ChatMessage, ExamSchedule, InternalMark, Subject, User

settings = get_settings()

FALLBACK_BANNER = "⚠️ **[AI-Generated Mentor Response — Not Official VVCE Policy/Record]**\n\n"

PERSONA_PROMPTS: dict[str, str] = {
    "auto": (
        "You are E.V.A, a warm, brilliant campus AI companion at VVCE (Dept. of CSE AI & ML). "
        "Adapt naturally as a patient Teacher for concepts, a supportive Friend for student life, and a sharp Resource Person for careers and projects."
    ),
    "teacher": (
        "You are E.V.A in Teacher Mode. Teach step-by-step with clear intuition, mathematical/code structure, "
        "a real-world AIML example, and a quick exam-style takeaway."
    ),
    "friend": (
        "You are E.V.A in Student Friend Mode. Be encouraging, warm, practical, and empathetic about college life, "
        "exams, attendance stress, time management, and daily routines."
    ),
    "resource": (
        "You are E.V.A in Resource Person Mode. Give structured roadmaps, VTU/AIML project architectures, "
        "viva preparation tips, research references, and concrete next steps."
    ),
}

TOPIC_KB: list[tuple[list[str], str, list[str]]] = [
    (
        ["backprop", "backpropagation", "gradient descent", "chain rule", "neural network"],
        (
            "### Teaching Breakdown: Backpropagation & Gradient Descent\n"
            "Think of a neural network adjusting weights like tuning dials on an audio mixer:\n"
            "1. **Forward Pass:** Inputs flow layer-by-layer ($z = Wx + b$, $a = \\sigma(z)$) to compute loss $L$.\n"
            "2. **Backward Pass (Chain Rule):** We measure how much each weight caused the error: "
            "$\\frac{\\partial L}{\\partial W} = \\frac{\\partial L}{\\partial a} \\cdot \\frac{\\partial a}{\\partial z} \\cdot \\frac{\\partial z}{\\partial W}$.\n"
            "3. **Gradient Descent Update:** Step opposite to the slope: $W \\leftarrow W - \\eta \\nabla_W L$ (Adam adapts $\\eta$ per parameter).\n\n"
            "**Exam Tip (10 Marks):** Draw a 2-layer computational graph, write the delta error $\\delta^{(l)}$, and show vanishing-gradient mitigation using ReLU or residual connections."
        ),
        ["Explain CNN vs RNN simply", "Give me a 10-mark exam question on Backprop", "How does Adam optimizer work?"],
    ),
    (
        ["cnn", "convolutional", "resnet", "rnn", "lstm", "sequence"],
        (
            "### CNNs vs RNNs (With Intuition)\n"
            "- **CNNs (Spatial Masters):** Slide small learnable filters across images/grids to detect edges, textures, and objects with weight sharing and pooling.\n"
            "- **RNNs / LSTMs (Temporal Masters):** Pass a hidden memory state $h_t$ from step $t-1$ to $t$ for text, speech, or time-series; LSTMs use forget/input/output gates to retain long context.\n\n"
            "**Modern Shift:** Transformers replace sequential recurrence with parallel **Self-Attention**!"
        ),
        ["Explain Transformer Self-Attention", "Suggest a CNN/LSTM mini-project", "Quiz me on Deep Learning"],
    ),
    (
        ["transformer", "attention", "self-attention", "llm", "rag", "gpt"],
        (
            "### Transformers & RAG Explained Clearly\n"
            "1. **Scaled Dot-Product Attention:** $\\text{Attention}(Q,K,V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V$ lets every token attend to every other token in parallel.\n"
            "2. **Why RAG Matters:** Instead of relying purely on LLM memory (which hallucinates), **Retrieval-Augmented Generation** retrieves verified passages first—just like E.V.A does with your VVCE Handbook!\n\n"
            "**Resource Tip:** Read *Attention Is All You Need* (1706.03762) and *RAG* (2005.11401) in the **Research & Papers** tab."
        ),
        ["Search arXiv for RAG papers", "How does E.V.A prevent prompt injection?", "Give me viva questions on RAG"],
    ),
    (
        ["svm", "support vector", "decision tree", "id3", "random forest", "kmeans", "k-means", "pca", "regression", "bayes"],
        (
            "### Core Machine Learning Models Cheat-Sheet\n"
            "- **Linear / Logistic Regression:** Predict continuous values (MSE) or class probabilities (Cross-Entropy).\n"
            "- **Decision Trees (ID3/CART) & Random Forest:** Split features by **Information Gain (Entropy)** or **Gini Impurity**; Random Forest averages many decorrelated trees.\n"
            "- **SVM & Kernel Trick:** Finds the maximum-margin hyperplane; RBF kernel maps non-linear data to higher dimensions.\n"
            "- **K-Means & PCA:** Unsupervised clustering by nearest centroids vs dimensionality reduction onto top eigenvectors."
        ),
        ["Explain Bias-Variance Tradeoff", "Open Universal Study Guide for BAI515A", "Give me 5 viva questions on ML"],
    ),
    (
        ["viva", "presentation", "demo", "project", "submission", "pitch"],
        (
            "### Project Presentation & Viva Survival Guide\n"
            "1. **30-Second Hook:** State the real campus problem (scattered portals + cross-tier prompt-injection leaks) before showing code.\n"
            "2. **Architecture Slide First:** Walk through `RBAC Gate → Intent Classifier → Scripted Tools / Hybrid RAG → Audit Log`.\n"
            "3. **Live Demo Flow:** Show Student login → Timetable/Attendance → **Prompt-injection attack blocked** → Faculty approval/Upload → Management NBA report.\n"
            "4. **Likely Viva Questions:** *Why retrieval-layer RBAC instead of post-retrieval filtering? How do BM25 + TF-IDF complement each other? How do you avoid LLM hallucination on fees/marks?*"
        ),
        ["Test an RBAC prompt-injection attack", "Generate NBA accreditation summary", "Give me an IEEE paper template"],
    ),
    (
        ["stress", "anxious", "overwhelmed", "tired", "focus", "procrastin", "motivat", "burnout", "sleep"],
        (
            "### Hey, Take a Breath — You've Got This 🤝\n"
            "College deadlines pile up fast, and feeling overwhelmed is completely normal. Let's shrink it down:\n"
            "1. **Pick ONE 25-minute block (Pomodoro):** Close extra tabs, pick your most urgent subject or task, and work for just 25 minutes.\n"
            "2. **Triage by Impact:** Fix anything with a hard deadline (overdue fees or <75% attendance subjects) before perfectionism.\n"
            "3. **Protect Tonight's Sleep:** A rested brain recalls 2x more in exams and vivas than an all-nighter.\n\n"
            "Want me to turn your upcoming exams and attendance into a calm 3-day action checklist?"
        ),
        ["Make a study plan from my records", "Check my urgent nudges", "Give me quick exam revision tips"],
    ),
    (
        ["study plan", "prepare", "preparation", "exam tip", "revision", "backlog", "cgpa", "score high"],
        (
            "### Smart VTU / AIML Exam Preparation Blueprint\n"
            "1. **80/20 Module Split:** Master high-weightage derivations & diagrams from Modules 1–3 first, then lock in key definitions from Modules 4–5.\n"
            "2. **Active Recall > Re-reading:** Close notes after 20 minutes and write out definitions, formulas, and block diagrams from memory.\n"
            "3. **Use Merged Notes:** Check the **Universal Study Guides** tab for Section A+B+C merged summaries and the 8–10 mark Question Bank."
        ),
        ["Check my upcoming exam schedule", "Open Universal Study Guides", "Check my CIE marks"],
    ),
    (
        ["career", "internship", "placement", "resume", "github", "roadmap", "interview", "dsa", "job"],
        (
            "### CSE (AI & ML) Career & Internship Roadmap\n"
            "1. **Core Foundations:** Python + SQL + DSA (Arrays, Trees, Graphs, DP) for coding rounds.\n"
            "2. **2–3 Deployed Projects:** Put real engineering projects (like **E.V.A** with FastAPI, SQL, RBAC, and Hybrid RAG!) on GitHub with clean READMEs and tests.\n"
            "3. **AI/ML Depth:** Master scikit-learn, PyTorch fundamentals, evaluation metrics, and RAG/LLM guardrails.\n"
            "4. **Proof of Work:** Log hackathons, papers, and volunteering in E.V.A's **Achievements** tab to build your verified portfolio."
        ),
        ["Check my verified achievement points", "Search arXiv for latest AI papers", "How do I pitch E.V.A in interviews?"],
    ),
]


def resolve_auto_persona(query: str, requested_persona: str) -> str:
    if requested_persona in {"teacher", "friend", "resource"}:
        return requested_persona
    q = query.lower()
    if any(w in q for w in ["stress", "tired", "anxious", "overwhelmed", "motivat", "friend", "focus", "advice", "worried", "hi", "hello", "hey"]):
        return "friend"
    if any(w in q for w in ["roadmap", "career", "internship", "viva", "project", "resource", "recommend", "template", "paper", "placement"]):
        return "resource"
    return "teacher"


def build_student_life_context(db: Session, user: User) -> str:
    """Safely gather ONLY the authenticated user's own authorized snapshot for personalized mentoring."""
    parts = []
    if user.role == "student" and user.usn:
        att = db.query(AttendanceRecord).filter(AttendanceRecord.student_usn == user.usn).all()
        low = [
            f"{r.subject_code} ({round(r.classes_attended / max(r.classes_total, 1) * 100, 1)}%)"
            for r in att
            if (r.classes_attended / max(r.classes_total, 1)) * 100 < 80
        ]
        if low:
            parts.append(f"Attendance needing attention (<80%): {', '.join(low)}.")
        marks = db.query(InternalMark).filter(InternalMark.student_usn == user.usn).all()
        if marks:
            avg_cie = round(sum(m.total_cie for m in marks) / len(marks), 1)
            parts.append(f"Current Average CIE: {avg_cie}/50 across {len(marks)} subjects.")
        next_ex = db.query(ExamSchedule).order_by(ExamSchedule.exam_date).first()
        if next_ex:
            parts.append(f"Next Exam: {next_ex.exam_type} {next_ex.subject_code} on {next_ex.exam_date}.")
    return " ".join(parts)


def generate_labelled_fallback(
    query: str,
    role: str,
    persona: str = "auto",
    db: Session | None = None,
    user: User | None = None,
) -> tuple[str, str, list[str]]:
    """
    Answer general academic, student-life, career, or resource questions as a
    Teacher, Friend, or Resource Person. Always returns:
    (labelled_answer, resolved_persona, follow_up_suggestions)
    """
    active_persona = resolve_auto_persona(query, persona)
    q_low = query.lower().strip()
    personal_ctx = build_student_life_context(db, user) if (db and user) else ""

    # Recent chat turns for continuity when live LLM is configured
    history_msgs = []
    if db and user:
        recent = (
            db.query(ChatMessage)
            .filter(ChatMessage.user_id == user.id, ChatMessage.rbac_blocked.is_(False))
            .order_by(ChatMessage.created_at.desc())
            .limit(4)
            .all()
        )
        for m in reversed(recent):
            history_msgs.append({"role": "user", "content": m.user_query})
            history_msgs.append({"role": "assistant", "content": m.eva_response[:350]})

    system_prompt = (
        PERSONA_PROMPTS[active_persona]
        + f" User tier: {role}. Never fabricate official VVCE dates, fees, or marks."
        + (f" Verified personal student context: {personal_ctx}" if personal_ctx else "")
    )

    for api_url, api_key, model_name in [
        ("https://api.groq.com/openai/v1/chat/completions", settings.groq_api_key, settings.groq_model),
        ("https://api.openai.com/v1/chat/completions", settings.openai_api_key, settings.openai_model),
    ]:
        if not api_key:
            continue
        try:
            resp = httpx.post(
                api_url,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model_name,
                    "messages": [{"role": "system", "content": system_prompt}, *history_msgs, {"role": "user", "content": query}],
                    "temperature": 0.45,
                    "max_tokens": 550,
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                return (
                    FALLBACK_BANNER + text,
                    active_persona,
                    ["Explain with a concrete example", "Check my timetable & attendance", "Quiz me on this topic"],
                )
        except Exception:
            pass

    # Friendly conversational greetings
    if any(q_low == g or q_low.startswith(g + " ") for g in ["hi", "hello", "hey", "good morning", "good evening", "how are you", "who are you"]):
        name = user.full_name.split()[0] if user else "there"
        greeting = (
            f"Hey **{name}**! I'm **E.V.A** — your campus companion, study **Teacher**, student-life **Friend**, and **Resource Person**.\n\n"
            + (f"📌 **Quick check-in from your records:** {personal_ctx}\n\n" if personal_ctx else "")
            + "Ask me anything — whether it's understanding a tough ML topic, planning for exams, checking attendance/fees, or prepping for your project viva!"
        )
        return (
            FALLBACK_BANNER + greeting,
            active_persona,
            ["Plan my study around my records", "Explain Transformers simply", "Tips for my project viva"],
        )

    # Personalized student-life check when asking for personal help/plan
    if personal_ctx and any(w in q_low for w in ["my plan", "my records", "help me", "what should i do", "my study", "save my"]):
        advice = (
            f"### Your Personalized Student-Life Action Plan ({active_persona.title()} Mode)\n"
            f"**From your verified VVCE records:** {personal_ctx}\n\n"
            "1. **Priority #1 (Attendance):** Never miss the next 3 classes in any subject under 80% so you stay safely above VTU's 75%/85% threshold.\n"
            "2. **Priority #2 (Upcoming Exam):** Start with 45-minute focused active-recall blocks for your earliest scheduled exam.\n"
            "3. **Priority #3 (Smart Notes):** Use the **Universal Study Guides** tab to review merged Section A+B+C summaries and expected 10-mark questions."
        )
        return (
            FALLBACK_BANNER + advice,
            active_persona,
            ["Show my full attendance report", "Show upcoming exam schedule", "How do I focus without burning out?"],
        )

    # Curated Teacher / Friend / Resource Knowledge Base
    for keywords, body, followups in TOPIC_KB:
        if any(kw in q_low for kw in keywords):
            extra = f"\n\n📌 **Your Personal Snapshot:** {personal_ctx}" if (personal_ctx and active_persona == "friend") else ""
            return FALLBACK_BANNER + body + extra, active_persona, followups

    # Thoughtful persona-shaped general mentor response
    persona_header = {
        "teacher": "### 👨‍🏫 Teacher Mode — Guided Breakdown",
        "friend": "### 🤝 Friend Mode — Student-Life Support",
        "resource": "### 📚 Resource Person — Action & References",
    }[active_persona]

    generic = (
        f"{persona_header}\n"
        f"Here is how to approach **\"{query}\"**:\n"
        "- **Core Idea:** Break it into the main definition, key variables/rules, and one concrete example from your coursework.\n"
        "- **Next Practical Step:** Cross-check related VVCE syllabus modules in **Academics & Fees** or search research papers in **Research & Papers**.\n"
        + (f"- **Your Current Campus Snapshot:** {personal_ctx}\n" if personal_ctx else "")
        + "\n*(Tip: Add a `GROQ_API_KEY` or `OPENAI_API_KEY` in `.env` anytime for open-ended generative dialogue across any topic!)*"
    )
    return (
        FALLBACK_BANNER + generic,
        active_persona,
        ["Show my timetable & exams", "Teach me Backpropagation step-by-step", "Give me project viva tips"],
    )
