"""Hybrid Deterministic + Scikit-Learn TF-IDF Intent Classifier for E.V.A."""

import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class IntentPrediction:
    intent: str
    confidence: float
    method: str


# Curated training phrases per intent across all 4 tiers
INTENT_EXEMPLARS: dict[str, list[str]] = {
    "timetable_lookup": [
        "what is my timetable today",
        "show class schedule for section A",
        "when is machine learning class",
        "monday tuesday wednesday timetable",
        "which room is deep learning lecture",
    ],
    "exam_schedule": [
        "when is the internal assessment exam",
        "show ia1 ia2 exam dates",
        "see exam timetable",
        "upcoming exam schedule and hall",
    ],
    "attendance_lookup": [
        "what is my attendance percentage",
        "check my attendance shortage",
        "how many classes did i attend",
        "am i above 75 percent attendance",
        "child attendance status",
    ],
    "internal_marks": [
        "show my internal marks cie",
        "what did i score in ia1 and ia2",
        "assignment marks and cie total",
        "my child marks and results",
    ],
    "fee_dues": [
        "what are my pending fee dues",
        "tuition fee deadline and amount",
        "exam fee due date",
        "show my fee receipt and balance",
    ],
    "notices_lookup": [
        "latest campus notices and announcements",
        "any new circular from hod aiml",
        "pinned college notifications",
        "recent department announcements",
    ],
    "syllabus_lookup": [
        "show syllabus for machine learning",
        "what are the modules in deep learning",
        "course outcomes for aiml subjects",
        "semester 5 syllabus list",
    ],
    "handbook_rag": [
        "what does the vvce handbook say about attendance condonation",
        "library borrowing rules and fine",
        "vtu passing criteria and grading policy",
        "ragging anti ragging policy dress code",
        "exam malpractice rules in handbook",
    ],
    "feedback_survey": [
        "i want to give faculty feedback survey",
        "start course feedback conversation",
        "rate professor teaching ioncudos replacement",
        "submit semester feedback survey",
    ],
    "universal_study_guide": [
        "open universal study guide for section a b c",
        "merged ppt and question bank for subject",
        "show approved study material and notes",
    ],
    "achievements_lookup": [
        "show my achievement points and awards",
        "hackathon and volunteer points leaderboard",
        "co curricular award status",
    ],
    "proactive_nudges": [
        "any urgent deadlines or alerts for me",
        "show my nudges and reminders",
        "what urgent items do i have this week",
    ],
    "study_plan": [
        "as internals are near get me study plan",
        "create a personalized ia study schedule",
        "revision plan for upcoming exams",
        "how should i prepare for internal assessments",
        "make a study timetable for my subjects",
    ],
    "arxiv_research": [
        "search arxiv papers on transformers",
        "find research papers and ieee template",
        "springer lncs acm conference template",
    ],
    "staff_attendance_summary": [
        "show class attendance summary for my section",
        "which students have low attendance in my subject",
        "faculty attendance report",
    ],
    "staff_draft_notice": [
        "draft a notice for aiml students",
        "compose an announcement about lab internal",
        "prepare lesson plan or circular",
    ],
    "staff_policy_rag": [
        "faculty casual leave and earned leave rules",
        "staff invigilation allowance policy",
        "staff hr sop and appraisal guidelines",
    ],
    "staff_survey_results": [
        "show student feedback survey scores for my course",
        "course outcome attainment from surveys",
    ],
    "management_analytics": [
        "show management analytics dashboard",
        "fee collection report and at risk count",
        "department attendance and result trends",
    ],
    "management_accreditation": [
        "generate nba and naac accreditation report",
        "obe attainment summary for criterion 3",
    ],
    "timetable_generate": [
        "generate clash free timetable",
        "regenerate schedule because faculty is on leave",
        "prioritize lagging syllabus in weekly timetable",
    ],
    "parent_alerts": [
        "check parent whatsapp alerts and opt in",
        "multilingual parent notification settings kannada hindi",
    ],
    "doubt_fallback": [
        "what can you help me with how can you assist",
        "suggest final year ai machine learning project ideas",
        "explain backpropagation and gradient descent",
        "what is the difference between cnn and rnn",
        "help me understand transformer self attention mechanism simply",
        "how does adam optimizer gradient descent momentum work",
        "give me a 10 mark exam question and quiz me on backprop",
        "teach me machine learning syllabus modules step by step",
        "how does k means clustering work",
        "how is f1 score precision recall calculated in ml",
        "explain dbms normalization 1nf 2nf 3nf sql joins",
        "explain python modules functions oop data structures",
        "what is deadlock paging virtual memory in operating system",
        "explain bias variance overfitting regularization",
        "write python code for binary search graph bfs dfs",
        "what is machine learning supervised vs unsupervised learning",
        "hi hello who are you help me with college stress",
        "i feel stressed anxious overwhelmed tired about exams",
    ],
}

# High-precision keyword overrides to ensure deterministic routing on clear campus queries
DETERMINISTIC_RULES: list[tuple[str, list[str]]] = [
    ("staff_policy_rag", ["casual leave", "earned leave", "invigilation", "staff hr", "faculty leave policy"]),
    ("staff_draft_notice", ["draft a notice", "draft notice", "compose notice", "write a circular"]),
    ("staff_survey_results", ["survey results", "feedback results", "feedback scores"]),
    ("staff_attendance_summary", ["class attendance summary", "section attendance summary", "students with low attendance"]),
    ("management_accreditation", ["nba", "naac", "accreditation report", "obe attainment"]),
    ("management_analytics", ["management analytics", "fee collection report", "at-risk student", "at risk count", "result trends"]),
    ("timetable_generate", ["generate timetable", "clash-free timetable", "clash free timetable", "regenerate timetable"]),
    ("feedback_survey", ["feedback survey", "give feedback", "faculty feedback", "start survey", "ioncudos"]),
    ("universal_study_guide", ["universal study guide", "universal study guides", "study guide", "study guides", "question bank", "question banks", "merged notes", "universal ppt"]),
    ("achievements_lookup", ["my achievement", "achievement points", "my points", "award", "leaderboard", "volunteer points"]),
    ("arxiv_research", ["arxiv", "research paper", "ieee template", "acm template", "springer"]),
    ("parent_alerts", ["whatsapp alert", "parent alert", "kannada", "hindi", "quiet hours"]),
    ("proactive_nudges", ["nudge", "reminder", "urgent deadline"]),
    ("study_plan", ["study plan", "revision plan", "exam plan", "prep plan", "study schedule", "internals are near", "interansl", "prepare for internals", "prepare for ia", "ia study"]),
    ("handbook_rag", ["handbook", "condonation", "malpractice", "library", "grading policy", "vtu regulation", "college policy", "what does the policy", "dress code", "anti-ragging"]),
    ("exam_schedule", ["exam schedule", "exam timetable", "ia1 date", "ia-1", "ia2 date", "ia-2", "see exam", "hall ticket"]),
    ("timetable_lookup", ["timetable", "class schedule", "classes today", "lecture room", "class period", "which period"]),
    ("attendance_lookup", ["attendance", "classes attended", "shortage", "75%"]),
    ("internal_marks", ["internal marks", "cie marks", "cie score", "my marks", "ia1 marks", "ia2 marks", "child marks"]),
    ("fee_dues", ["fee", "fees", "tuition", "dues", "receipt", "due date"]),
    ("notices_lookup", ["notice", "notices", "announcement", "circular"]),
    ("syllabus_lookup", ["syllabus", "course modules", "modules in ", "course outcomes", "subject credits"]),
]


class IntentClassifier:
    """Combines deterministic campus keyword rules with TF-IDF cosine classification."""

    def __init__(self) -> None:
        self.labels: list[str] = []
        corpus: list[str] = []
        for intent, phrases in INTENT_EXEMPLARS.items():
            for phrase in phrases:
                self.labels.append(intent)
                corpus.append(phrase)
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform(corpus)

    def classify(self, query: str) -> IntentPrediction:
        q_clean = re.sub(r"\s+", " ", query.strip().lower())
        if not q_clean:
            return IntentPrediction(intent="doubt_fallback", confidence=0.0, method="empty")

        # 1. Deterministic high-precision phrase match (word-boundary safe so 'fee' never matches 'feel')
        for intent, keywords in DETERMINISTIC_RULES:
            for kw in keywords:
                if re.search(rf"\b{re.escape(kw)}\b", q_clean):
                    return IntentPrediction(intent=intent, confidence=0.96, method="deterministic")

        # 1b. Explicit educational / mentoring triggers before fuzzy TF-IDF (prevents 'Self-Attention' -> nudges or '10-mark exam question' -> exam_schedule)
        educational_markers = (
            "teach me",
            "explain ",
            "quiz me",
            "10-mark",
            "10 mark",
            "exam question",
            "how does ",
            "difference between",
            "step-by-step",
            "step by step",
        )
        if any(m in q_clean for m in educational_markers):
            return IntentPrediction(intent="doubt_fallback", confidence=0.92, method="mentor_rule")

        # 2. TF-IDF Cosine Similarity over curated exemplars
        q_vec = self.vectorizer.transform([q_clean])
        sims = cosine_similarity(q_vec, self.matrix)[0]
        best_idx = int(np.argmax(sims))
        best_score = float(sims[best_idx])

        if best_score >= 0.32:
            return IntentPrediction(
                intent=self.labels[best_idx],
                confidence=round(min(0.95, 0.5 + best_score * 0.5), 3),
                method="tfidf_cosine",
            )

        return IntentPrediction(intent="doubt_fallback", confidence=0.45, method="fallback")


_classifier_singleton: IntentClassifier | None = None


def get_classifier() -> IntentClassifier:
    global _classifier_singleton
    if _classifier_singleton is None:
        _classifier_singleton = IntentClassifier()
    return _classifier_singleton
