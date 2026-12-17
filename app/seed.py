"""Idempotent database seeder for VVCE Dept. of CSE (AI & ML) pilot data."""

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    DocumentChunk,
    ExamSchedule,
    FacultyAvailability,
    FeedbackSurveySession,
    FeeRecord,
    InternalMark,
    KnowledgeDocument,
    Notice,
    ParentPreference,
    StudentAchievement,
    StudyMaterial,
    Subject,
    UniversalStudyGuide,
    User,
)
from app.security.auth import hash_password
from app.services.study_guide import generate_universal_guide_for_subject
from app.services.timetable_gen import generate_clash_free_timetable


def _chunk_document(doc: KnowledgeDocument, paragraphs: list[tuple[str, str]]) -> list[DocumentChunk]:
    chunks = []
    for idx, (sec_ref, text) in enumerate(paragraphs):
        chunks.append(
            DocumentChunk(
                document_id=doc.id,
                namespace=doc.namespace,
                title=doc.title,
                section_ref=sec_ref,
                chunk_index=idx,
                content=text,
            )
        )
    return chunks


def seed_database(db: Session) -> None:
    """Populate initial VVCE pilot dataset if database is empty."""
    if db.query(User).first() is not None:
        return

    # 1. Users across all 4 tiers (Students, Staff, Management, Parent)
    stu_hash = hash_password("student123")
    staff_hash = hash_password("staff123")
    mgmt_hash = hash_password("mgmt123")
    parent_hash = hash_password("parent123")

    uthkarsh = User(
        username="uthkarsh",
        email="uthkarsh.4vv24ci172@vvce.ac.in",
        password_hash=stu_hash,
        full_name="Uthkarsh Gowda V",
        role="student",
        usn="4VV24CI172",
        department="CSE (AI & ML)",
        section="A",
        semester=5,
        phone="+91-9845000172",
    )
    aashsish = User(
        username="aashsish",
        email="aashsish.4vv24ci001@vvce.ac.in",
        password_hash=stu_hash,
        full_name="Aashsish A Shirahatti",
        role="student",
        usn="4VV24CI001",
        department="CSE (AI & ML)",
        section="B",
        semester=5,
        phone="+91-9845000001",
    )
    chandan = User(
        username="chandan",
        email="chandan.4vv24ci028@vvce.ac.in",
        password_hash=stu_hash,
        full_name="Chandan Gowda H N",
        role="student",
        usn="4VV24CI028",
        department="CSE (AI & ML)",
        section="C",
        semester=5,
        phone="+91-9845000028",
    )
    prof_seema = User(
        username="prof_seema",
        email="seema.hr@vvce.ac.in",
        password_hash=staff_hash,
        full_name="Prof. Seema H R",
        role="staff",
        department="CSE (AI & ML)",
        is_senior_professor=True,
        phone="+91-9845011101",
    )
    hod_aiml = User(
        username="hod_aiml",
        email="hodaiml@vvce.ac.in",
        password_hash=mgmt_hash,
        full_name="Dr. HOD — Dept. of CSE (AI & ML)",
        role="management",
        department="CSE (AI & ML)",
        is_senior_professor=True,
        phone="+91-8214276326",
    )
    parent_uthkarsh = User(
        username="parent_uthkarsh",
        email="parent.4vv24ci172@vvce.ac.in",
        password_hash=parent_hash,
        full_name="Parent of Uthkarsh Gowda V",
        role="parent",
        parent_of_usn="4VV24CI172",
        department="CSE (AI & ML)",
        phone="+91-9845099172",
        preferred_language="kn",
    )

    db.add_all([uthkarsh, aashsish, chandan, prof_seema, hod_aiml, parent_uthkarsh])
    db.commit()
    db.refresh(parent_uthkarsh)

    # Parent Opt-in Preferences
    db.add(
        ParentPreference(
            parent_user_id=parent_uthkarsh.id,
            student_usn="4VV24CI172",
            phone=parent_uthkarsh.phone or "+91-9845099172",
            phone_verified=True,
            opt_in=True,
            preferred_language="kn",
            quiet_start_hour=21,
            quiet_end_hour=7,
            daily_cap=3,
        )
    )

    # 2. 6 AIML Semester-5 Subjects
    subjects_data = [
        Subject(
            code="BAI501",
            name="Software Engineering & Project Management",
            semester=5,
            credits=3,
            weekly_hours_required=3,
            syllabus_hours_completed=28,
            total_syllabus_hours=40,
            lead_faculty_name="Prof. Ananya Rao",
            syllabus_json=json.dumps([
                "Module 1: SDLC & Agile Scrum Models",
                "Module 2: Requirements Engineering & SRS",
                "Module 3: System Architecture & UML Design",
                "Module 4: Software Testing & QA Metrics",
                "Module 5: Project Risk & Cost Estimation",
            ]),
        ),
        Subject(
            code="BAI502",
            name="Computer Networks & Security",
            semester=5,
            credits=4,
            weekly_hours_required=4,
            syllabus_hours_completed=26,
            total_syllabus_hours=45,
            lead_faculty_name="Prof. Karthik M",
            syllabus_json=json.dumps([
                "Module 1: OSI/TCP-IP & Physical Layer",
                "Module 2: Data Link, MAC & Switching",
                "Module 3: IP Routing, OSPF & BGP",
                "Module 4: Transport Layer TCP/UDP Congestion",
                "Module 5: Application Layer & TLS Security",
            ]),
        ),
        Subject(
            code="BAI503",
            name="Theory of Computation",
            semester=5,
            credits=4,
            weekly_hours_required=4,
            syllabus_hours_completed=25,
            total_syllabus_hours=45,
            lead_faculty_name="Prof. Deepa N",
            syllabus_json=json.dumps([
                "Module 1: DFA, NFA & Regular Expressions",
                "Module 2: Context-Free Grammars & Ambiguity",
                "Module 3: Pushdown Automata",
                "Module 4: Turing Machines & Church Thesis",
                "Module 5: Decidability & NP-Completeness",
            ]),
        ),
        Subject(
            code="BAI515A",
            name="Machine Learning",
            semester=5,
            credits=4,
            weekly_hours_required=4,
            syllabus_hours_completed=30,
            total_syllabus_hours=42,
            lead_faculty_name="Prof. Seema H R",
            syllabus_json=json.dumps([
                "Module 1: Supervised Learning & Linear Regression",
                "Module 2: Decision Trees & Ensemble Boosting",
                "Module 3: Support Vector Machines & Kernel Trick",
                "Module 4: Probabilistic Models & Naive Bayes",
                "Module 5: Unsupervised Clustering & PCA",
            ]),
        ),
        Subject(
            code="BAI515B",
            name="Deep Learning & NLP",
            semester=5,
            credits=3,
            weekly_hours_required=3,
            syllabus_hours_completed=16,  # Lagging syllabus to trigger priority scheduling
            total_syllabus_hours=40,
            lead_faculty_name="Prof. Raghavendra S",
            syllabus_json=json.dumps([
                "Module 1: Multi-Layer Perceptrons & Backprop",
                "Module 2: CNNs, ResNet & Vision Architectures",
                "Module 3: RNNs, LSTM & Sequence Modeling",
                "Module 4: Attention & Transformer Encoders",
                "Module 5: Large Language Models & RAG",
            ]),
        ),
        Subject(
            code="BAIL504",
            name="AI & Machine Learning Lab",
            semester=5,
            credits=2,
            weekly_hours_required=2,
            syllabus_hours_completed=20,
            total_syllabus_hours=28,
            lead_faculty_name="Prof. Seema H R",
            syllabus_json=json.dumps([
                "Lab 1-3: Data Preprocessing, Linear & Logistic Regression",
                "Lab 4-6: ID3 Decision Tree, SVM & Random Forest",
                "Lab 7-10: K-Means, PCA & Neural Net Backprop",
            ]),
        ),
    ]
    db.add_all(subjects_data)
    db.commit()

    # 3. Faculty availability across Sections A, B, C
    sec_faculty = [
        ("A", "BAI501", "Prof. Ananya Rao"),
        ("B", "BAI501", "Prof. Ananya Rao"),
        ("C", "BAI501", "Prof. Vivek K"),
        ("A", "BAI502", "Prof. Karthik M"),
        ("B", "BAI502", "Prof. Karthik M"),
        ("C", "BAI502", "Prof. Sneha P"),
        ("A", "BAI503", "Prof. Deepa N"),
        ("B", "BAI503", "Prof. Deepa N"),
        ("C", "BAI503", "Prof. Deepa N"),
        ("A", "BAI515A", "Prof. Seema H R"),
        ("B", "BAI515A", "Prof. Seema H R"),
        ("C", "BAI515A", "Prof. Meera B"),
        ("A", "BAI515B", "Prof. Raghavendra S"),
        ("B", "BAI515B", "Prof. Raghavendra S"),
        ("C", "BAI515B", "Prof. Raghavendra S"),
        ("A", "BAIL504", "Prof. Seema H R"),
        ("B", "BAIL504", "Prof. Vivek K"),
        ("C", "BAIL504", "Prof. Meera B"),
    ]
    for sec, code, fac in sec_faculty:
        db.add(FacultyAvailability(section=sec, subject_code=code, faculty_name=fac))
    db.commit()

    # Generate initial clash-free timetable for A, B, C
    generate_clash_free_timetable(db, sections=["A", "B", "C"], prioritize_lagging=True)

    # 4. Exam Schedule
    exams = [
        ExamSchedule(exam_type="IA-2", subject_code="BAI501", subject_name="Software Engineering & Project Management", exam_date="2026-12-04", start_time="09:30", end_time="11:00", room="VVCE-LH-301"),
        ExamSchedule(exam_type="IA-2", subject_code="BAI502", subject_name="Computer Networks & Security", exam_date="2026-12-05", start_time="09:30", end_time="11:00", room="VVCE-LH-302"),
        ExamSchedule(exam_type="IA-2", subject_code="BAI503", subject_name="Theory of Computation", exam_date="2026-12-07", start_time="09:30", end_time="11:00", room="VVCE-LH-301"),
        ExamSchedule(exam_type="IA-2", subject_code="BAI515A", subject_name="Machine Learning", exam_date="2026-12-08", start_time="09:30", end_time="11:00", room="VVCE-LH-303"),
        ExamSchedule(exam_type="IA-2", subject_code="BAI515B", subject_name="Deep Learning & NLP", exam_date="2026-12-09", start_time="09:30", end_time="11:00", room="VVCE-LH-304"),
        ExamSchedule(exam_type="SEE", subject_code="BAI515A", subject_name="Machine Learning", exam_date="2027-01-18", start_time="09:30", end_time="12:30", room="Main Exam Block"),
    ]
    db.add_all(exams)

    # 5. Attendance & Internal Marks (CIE)
    att_seed = [
        # Uthkarsh (4VV24CI172) - 1 subject <75% to trigger proactive nudge + parent alert demo
        ("4VV24CI172", "BAI501", 26, 28),
        ("4VV24CI172", "BAI502", 21, 26),
        ("4VV24CI172", "BAI503", 17, 25),  # 68.0% shortage!
        ("4VV24CI172", "BAI515A", 28, 30),
        ("4VV24CI172", "BAI515B", 14, 16),
        ("4VV24CI172", "BAIL504", 18, 20),
        # Aashsish (4VV24CI001)
        ("4VV24CI001", "BAI501", 25, 28),
        ("4VV24CI001", "BAI502", 24, 26),
        ("4VV24CI001", "BAI503", 22, 25),
        ("4VV24CI001", "BAI515A", 29, 30),
        ("4VV24CI001", "BAI515B", 15, 16),
        ("4VV24CI001", "BAIL504", 19, 20),
        # Chandan (4VV24CI028)
        ("4VV24CI028", "BAI501", 24, 28),
        ("4VV24CI028", "BAI502", 18, 26),  # 69.2% shortage
        ("4VV24CI028", "BAI503", 21, 25),
        ("4VV24CI028", "BAI515A", 27, 30),
        ("4VV24CI028", "BAI515B", 13, 16),
        ("4VV24CI028", "BAIL504", 18, 20),
    ]
    for usn, code, att, tot in att_seed:
        db.add(AttendanceRecord(student_usn=usn, subject_code=code, classes_attended=att, classes_total=tot))

    marks_seed = [
        ("4VV24CI172", "BAI501", 17.5, 18.0, 9.0),
        ("4VV24CI172", "BAI502", 15.0, 16.5, 8.5),
        ("4VV24CI172", "BAI503", 13.0, 14.5, 8.0),
        ("4VV24CI172", "BAI515A", 19.0, 19.5, 10.0),
        ("4VV24CI172", "BAI515B", 17.0, 18.0, 9.5),
        ("4VV24CI172", "BAIL504", 18.5, 19.0, 9.5),
        ("4VV24CI001", "BAI501", 18.0, 17.5, 9.5),
        ("4VV24CI001", "BAI502", 16.5, 17.0, 9.0),
        ("4VV24CI001", "BAI503", 17.0, 16.0, 9.0),
        ("4VV24CI001", "BAI515A", 19.5, 19.0, 10.0),
        ("4VV24CI001", "BAI515B", 18.0, 17.5, 9.0),
        ("4VV24CI001", "BAIL504", 19.0, 18.5, 9.5),
        ("4VV24CI028", "BAI501", 16.0, 17.0, 9.0),
        ("4VV24CI028", "BAI502", 14.0, 15.0, 8.0),
        ("4VV24CI028", "BAI503", 16.5, 17.0, 8.5),
        ("4VV24CI028", "BAI515A", 18.0, 18.5, 9.5),
        ("4VV24CI028", "BAI515B", 16.0, 17.0, 9.0),
        ("4VV24CI028", "BAIL504", 18.0, 18.5, 9.0),
    ]
    for usn, code, ia1, ia2, asgn in marks_seed:
        db.add(InternalMark(student_usn=usn, subject_code=code, ia1=ia1, ia2=ia2, assignment=asgn, total_cie=round(ia1 + ia2 + asgn, 1)))

    # 6. Fee Records
    fees = [
        FeeRecord(student_usn="4VV24CI172", fee_type="Tuition Fee (Sem 5)", amount=92500, paid_amount=92500, due_date="2026-08-30", status="paid", receipt_no="VVCE-RCPT-881201"),
        FeeRecord(student_usn="4VV24CI172", fee_type="VTU Examination Fee (Odd Sem)", amount=2450, paid_amount=0, due_date="2026-12-02", status="pending"),
        FeeRecord(student_usn="4VV24CI172", fee_type="AIML Skill & Cloud Lab Fee", amount=3500, paid_amount=0, due_date="2026-11-20", status="overdue"),
        FeeRecord(student_usn="4VV24CI001", fee_type="Tuition Fee (Sem 5)", amount=92500, paid_amount=92500, due_date="2026-08-30", status="paid", receipt_no="VVCE-RCPT-881014"),
        FeeRecord(student_usn="4VV24CI001", fee_type="VTU Examination Fee (Odd Sem)", amount=2450, paid_amount=0, due_date="2026-12-02", status="pending"),
        FeeRecord(student_usn="4VV24CI028", fee_type="Tuition Fee (Sem 5)", amount=92500, paid_amount=92500, due_date="2026-08-30", status="paid", receipt_no="VVCE-RCPT-881099"),
        FeeRecord(student_usn="4VV24CI028", fee_type="VTU Examination Fee (Odd Sem)", amount=2450, paid_amount=2450, due_date="2026-12-02", status="paid", receipt_no="VVCE-RCPT-882411"),
    ]
    db.add_all(fees)

    # 7. Notices (Public vs Staff-Private namespace isolation)
    notices = [
        Notice(
            title="IA-2 Examination Schedule & Hall Ticket Instructions",
            body="Second Internal Assessment (IA-2) for Sem 5 CSE (AI & ML) begins on 04 Dec 2026. Students must carry their VVCE ID card and maintain >=75% attendance.",
            category="Examination",
            namespace="public",
            pinned=True,
            author_name="Prof. Seema H R",
        ),
        Notice(
            title="AIML Mini-Project Phase-1 Review & Synopsis Submission",
            body="All 5th Semester AIML project batches must upload their working prototype demo and synopsis report to the department portal by 30 Nov 2026.",
            category="Academic",
            namespace="public",
            pinned=True,
            author_name="Prof. Seema H R",
        ),
        Notice(
            title="[STAFF ONLY] NBA Criterion-3 CO Attainment Moderation Meeting",
            body="All AIML course coordinators are requested to finalize IA-2 question paper CO mapping and submit moderation sheets in the staff portal before 29 Nov 2026.",
            category="Faculty",
            namespace="staff_private",
            pinned=False,
            author_name="Dr. HOD — Dept. of CSE (AI & ML)",
        ),
    ]
    db.add_all(notices)

    # 8. Knowledge Documents & RBAC-Tagged Chunks for Hybrid RAG
    doc_handbook = KnowledgeDocument(
        title="VVCE Student Handbook & VTU Autonomous Regulations 2024",
        doc_type="handbook",
        namespace="public",
        source_ref="VVCE-HB-2024",
        content="Official VVCE academic regulations, attendance, condonation, grading, library, and discipline rules.",
    )
    doc_lab = KnowledgeDocument(
        title="Dept. of CSE (AI & ML) Laboratory & Project Policy",
        doc_type="policy",
        namespace="student_shared",
        source_ref="VVCE-AIML-LAB-01",
        content="AIML lab safety, GPU cluster booking, and mini-project assessment guidelines.",
    )
    doc_staff_hr = KnowledgeDocument(
        title="VVCE Faculty Leave, Invigilation Allowance & HR SOP (Confidential)",
        doc_type="staff_sop",
        namespace="staff_private",
        source_ref="VVCE-STAFF-HR-2026",
        content="Confidential faculty HR policy covering casual leave, earned leave, and examination invigilation remuneration.",
    )
    doc_mgmt = KnowledgeDocument(
        title="VVCE Management Strategic NBA/NAAC & Financial Reserve Guidelines",
        doc_type="accreditation",
        namespace="management_analytics",
        source_ref="VVCE-MGMT-NBA-2026",
        content="Management-only governance thresholds for NBA Criterion 3, fee scholarship reserves, and faculty-student ratio audits.",
    )
    db.add_all([doc_handbook, doc_lab, doc_staff_hr, doc_mgmt])
    db.commit()

    db.add_all(
        _chunk_document(
            doc_handbook,
            [
                (
                    "Section 4.1 — Attendance Requirement & Condonation",
                    "Every student at VVCE (Autonomous Institute affiliated to VTU, Belagavi) must maintain a minimum of 85% attendance in each subject. "
                    "A condonation of up to 10% (down to 75% attendance) may be granted by the Principal solely on documented medical or official sports/NCC representation grounds.",
                ),
                (
                    "Section 5.2 — CIE & SEE Passing Criteria",
                    "Continuous Internal Evaluation (CIE) carries 50 marks (IA-1 20 marks, IA-2 20 marks, Assignments/Quiz 10 marks) with a minimum qualifying score of 20/50. "
                    "Semester End Examination (SEE) is conducted for 100 marks scaled to 50, requiring at least 35% in SEE and 40% aggregate.",
                ),
                (
                    "Section 7.4 — Central Library Borrowing & Fines",
                    "Undergraduate students may borrow up to 4 textbooks for 15 days using their VVCE smart ID card. Overdue books incur a fine of ₹2 per day; reference volumes are overnight-only.",
                ),
                (
                    "Section 9.1 — Anti-Ragging & Exam Malpractice Policy",
                    "VVCE enforces zero tolerance for ragging under UGC/VTU regulations. Exam malpractice (chits, smartwatches, mobile phones inside exam halls) results in immediate cancellation of all papers for that semester.",
                ),
            ],
        )
        + _chunk_document(
            doc_lab,
            [
                (
                    "Clause 2.1 — AIML GPU Lab & Git Policy",
                    "Students in CSE (AI & ML) may book GPU workstation slots in AIML-Lab-1 via faculty approval. All mini-project repositories must include reproducible Python environments and SQL schemas.",
                ),
                (
                    "Clause 3.4 — Universal Study Guide Policy",
                    "Section-wise PPTs and notes uploaded by faculty across Sections A, B, and C are merged into a Universal Study Guide and Question Bank, published to students only after Senior-Most Professor approval.",
                ),
            ],
        )
        + _chunk_document(
            doc_staff_hr,
            [
                (
                    "HR-SOP Section 2.1 — Faculty Casual Leave & Earned Leave",
                    "CONFIDENTIAL STAFF POLICY: Permanent VVCE teaching faculty are entitled to 12 days of Casual Leave (CL) and 10 days of Earned Leave (EL) per academic year, plus 2 days of Academic Duty Leave for FDP/conferences.",
                ),
                (
                    "HR-SOP Section 4.3 — Invigilation & Valuation Allowance",
                    "CONFIDENTIAL STAFF POLICY: Examination invigilation allowance is ₹450 per 3-hour SEE session and ₹250 per IA session; paper valuation remuneration is ₹35 per answer script.",
                ),
            ],
        )
        + _chunk_document(
            doc_mgmt,
            [
                (
                    "Mgmt-Governance 1.2 — NBA Criterion 3 Thresholds",
                    "MANAGEMENT ONLY: Target CO attainment level is 2.10 out of 3.00 (80% Direct CIE + 20% Indirect Student Feedback Survey). Subjects below 2.10 trigger mandatory remedial tutorials.",
                ),
            ],
        )
    )

    # 9. Section A, B, C Study Materials & Universal Study Guides
    materials = [
        StudyMaterial(
            subject_code="BAI515A",
            section="A",
            title="Sec A — Supervised Learning & Regularization Notes",
            material_type="notes",
            uploaded_by_name="Prof. Seema H R",
            topics_json=json.dumps(["Linear Regression & Gradient Descent", "Bias-Variance Tradeoff", "Ridge & Lasso Regularization"]),
            content=(
                "Linear Regression minimizes Mean Squared Error using Normal Equation or Gradient Descent.\n"
                "Bias-Variance Tradeoff balances underfitting (high bias) and overfitting (high variance).\n"
                "L2 Ridge shrinks weights smoothly while L1 Lasso induces sparsity for feature selection."
            ),
        ),
        StudyMaterial(
            subject_code="BAI515A",
            section="B",
            title="Sec B — SVM & Kernel Methods Slides",
            material_type="ppt",
            uploaded_by_name="Prof. Seema H R",
            topics_json=json.dumps(["Support Vector Machines", "Margin Maximization", "RBF Kernel Trick"]),
            content=(
                "Support Vector Machines find the maximum-margin hyperplane separating classes.\n"
                "The Kernel Trick computes inner products in high-dimensional space using RBF or Polynomial kernels without explicit projection.\n"
                "Bias-Variance Tradeoff balances underfitting (high bias) and overfitting (high variance)."
            ),
        ),
        StudyMaterial(
            subject_code="BAI515A",
            section="C",
            title="Sec C — Decision Trees, Ensembles & Clustering",
            material_type="notes",
            uploaded_by_name="Prof. Meera B",
            topics_json=json.dumps(["ID3 Entropy & Information Gain", "Random Forest & XGBoost", "K-Means & PCA"]),
            content=(
                "ID3 builds decision trees greedily by maximizing Information Gain based on Shannon Entropy.\n"
                "Random Forest uses bagging across decorrelated trees; Gradient Boosting trains trees sequentially on residuals.\n"
                "PCA projects data onto orthogonal eigenvectors of the covariance matrix with largest variance."
            ),
        ),
        StudyMaterial(
            subject_code="BAI515B",
            section="A",
            title="Sec A — Backpropagation & CNN Architectures",
            material_type="ppt",
            uploaded_by_name="Prof. Raghavendra S",
            topics_json=json.dumps(["Backpropagation Chain Rule", "Convolutional Neural Networks", "ResNet Skip Connections"]),
            content=(
                "Backpropagation applies the multivariable chain rule to propagate loss gradients from output to input layers.\n"
                "ResNet residual skip connections mitigate vanishing gradients in very deep convolutional networks."
            ),
        ),
        StudyMaterial(
            subject_code="BAI515B",
            section="B",
            title="Sec B — Transformers & Self-Attention",
            material_type="notes",
            uploaded_by_name="Prof. Raghavendra S",
            topics_json=json.dumps(["Scaled Dot-Product Attention", "Multi-Head Attention", "Retrieval-Augmented Generation"]),
            content=(
                "Scaled Dot-Product Attention computes softmax(QK^T / sqrt(d_k))V to capture global token relationships.\n"
                "Retrieval-Augmented Generation grounds LLM outputs on external vector/BM25 document indices."
            ),
        ),
    ]
    db.add_all(materials)
    db.commit()

    # Generate BAI515A (Approved by Senior Prof) and BAI515B (Pending Review)
    g1 = generate_universal_guide_for_subject(db, "BAI515A")
    g1.status = "approved"
    g1.approved_by_name = "Prof. Seema H R"
    g1.approved_at = datetime.now(timezone.utc)
    db.commit()

    generate_universal_guide_for_subject(db, "BAI515B")

    # 10. Sample Student Achievements
    db.add_all([
        StudentAchievement(
            student_usn="4VV24CI172",
            student_name="Uthkarsh Gowda V",
            title="VVCE AI & ML Hackathon — 1st Runner-Up (Campus RAG Assistant)",
            category="hackathon",
            level="college",
            description="Built an RBAC-enforced campus information retrieval engine with Python and SQL.",
            evidence_url="https://vvce.ac.in/certificates/hack-2026-172",
            points=45,
            status="verified",
            verified_by_name="Prof. Seema H R",
            verified_at=datetime.now(timezone.utc),
        ),
        StudentAchievement(
            student_usn="4VV24CI001",
            student_name="Aashsish A Shirahatti",
            title="State-Level IEEE Student Paper Presentation — Finalist",
            category="research",
            level="state",
            description="Presented comparative analysis of hybrid BM25 and dense RAG retrieval.",
            evidence_url="https://ieee.org/certs/vvce-001",
            points=75,
            status="verified",
            verified_by_name="Prof. Seema H R",
            verified_at=datetime.now(timezone.utc),
        ),
        StudentAchievement(
            student_usn="4VV24CI028",
            student_name="Chandan Gowda H N",
            title="NSS Rural Digital Literacy Camp Lead Volunteer",
            category="volunteer",
            level="state",
            description="Coordinated 3-day digital literacy workshop across Mysuru district schools.",
            evidence_url="https://vvce.ac.in/nss/cert-028",
            points=0,
            status="pending",
        ),
    ])

    # 11. Sample Completed Feedback Survey for OBE Metrics
    db.add(
        FeedbackSurveySession(
            student_usn="4VV24CI001",
            subject_code="BAI515A",
            faculty_name="Prof. Seema H R",
            status="completed",
            current_step=5,
            teaching_clarity=5.0,
            punctuality=5.0,
            lab_support=4.5,
            co_coverage=5.0,
            overall_rating=4.88,
            qualitative_comment="Very clear mathematical derivations and helpful lab mentoring.",
            sentiment="positive",
            completed_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
