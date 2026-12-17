-- E.V.A (Educational Virtual Assistant) - Supabase / PostgreSQL Schema
-- Mirrors app/models.py with indexes and Row-Level Security (RLS) enabled on all public tables.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(80) UNIQUE NOT NULL,
    email VARCHAR(120) UNIQUE NOT NULL,
    password_hash VARCHAR(256) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    role VARCHAR(32) NOT NULL CHECK (role IN ('student', 'staff', 'management', 'parent')),
    usn VARCHAR(32) UNIQUE,
    department VARCHAR(64) DEFAULT 'CSE (AI & ML)',
    section VARCHAR(8),
    semester INTEGER,
    is_senior_professor BOOLEAN DEFAULT FALSE,
    parent_of_usn VARCHAR(32),
    phone VARCHAR(24),
    preferred_language VARCHAR(8) DEFAULT 'en',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS subjects (
    id SERIAL PRIMARY KEY,
    code VARCHAR(24) UNIQUE NOT NULL,
    name VARCHAR(160) NOT NULL,
    department VARCHAR(64) DEFAULT 'CSE (AI & ML)',
    semester INTEGER DEFAULT 5,
    credits INTEGER DEFAULT 4,
    weekly_hours_required INTEGER DEFAULT 4,
    syllabus_hours_completed INTEGER DEFAULT 20,
    total_syllabus_hours INTEGER DEFAULT 40,
    co_count INTEGER DEFAULT 5,
    syllabus_json TEXT DEFAULT '[]',
    lead_faculty_name VARCHAR(120) DEFAULT 'Prof. Seema H R'
);

CREATE TABLE IF NOT EXISTS timetable_slots (
    id SERIAL PRIMARY KEY,
    section VARCHAR(8) NOT NULL,
    semester INTEGER DEFAULT 5,
    day_of_week VARCHAR(16) NOT NULL,
    slot_order INTEGER NOT NULL,
    start_time VARCHAR(16) NOT NULL,
    end_time VARCHAR(16) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    subject_name VARCHAR(160) NOT NULL,
    faculty_name VARCHAR(120) NOT NULL,
    room VARCHAR(32) NOT NULL,
    is_lab BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    generated_batch_id VARCHAR(64)
);

CREATE TABLE IF NOT EXISTS faculty_availability (
    id SERIAL PRIMARY KEY,
    faculty_name VARCHAR(120) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    section VARCHAR(8) NOT NULL,
    on_leave BOOLEAN DEFAULT FALSE,
    unavailable_days_json TEXT DEFAULT '[]',
    preferred_slots_json TEXT DEFAULT '[1,2,3,4,5,6]'
);

CREATE TABLE IF NOT EXISTS exam_schedules (
    id SERIAL PRIMARY KEY,
    exam_type VARCHAR(32) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    subject_name VARCHAR(160) NOT NULL,
    semester INTEGER DEFAULT 5,
    exam_date VARCHAR(32) NOT NULL,
    start_time VARCHAR(16) NOT NULL,
    end_time VARCHAR(16) NOT NULL,
    room VARCHAR(48) NOT NULL
);

CREATE TABLE IF NOT EXISTS attendance_records (
    id SERIAL PRIMARY KEY,
    student_usn VARCHAR(32) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    classes_attended INTEGER DEFAULT 0,
    classes_total INTEGER DEFAULT 0,
    last_updated TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(student_usn, subject_code)
);

CREATE TABLE IF NOT EXISTS internal_marks (
    id SERIAL PRIMARY KEY,
    student_usn VARCHAR(32) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    ia1 DOUBLE PRECISION DEFAULT 0,
    ia2 DOUBLE PRECISION DEFAULT 0,
    assignment DOUBLE PRECISION DEFAULT 0,
    total_cie DOUBLE PRECISION DEFAULT 0,
    max_cie DOUBLE PRECISION DEFAULT 50,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(student_usn, subject_code)
);

CREATE TABLE IF NOT EXISTS fee_records (
    id SERIAL PRIMARY KEY,
    student_usn VARCHAR(32) NOT NULL,
    fee_type VARCHAR(80) NOT NULL,
    academic_year VARCHAR(24) DEFAULT '2026-27',
    amount DOUBLE PRECISION NOT NULL,
    paid_amount DOUBLE PRECISION DEFAULT 0,
    due_date VARCHAR(32) NOT NULL,
    status VARCHAR(24) DEFAULT 'pending',
    receipt_no VARCHAR(64),
    paid_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS notices (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    category VARCHAR(48) DEFAULT 'General',
    department VARCHAR(64) DEFAULT 'CSE (AI & ML)',
    namespace VARCHAR(48) DEFAULT 'public',
    pinned BOOLEAN DEFAULT FALSE,
    author_name VARCHAR(120) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    doc_type VARCHAR(48) NOT NULL,
    namespace VARCHAR(48) NOT NULL,
    source_ref VARCHAR(160) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    namespace VARCHAR(48) NOT NULL,
    title VARCHAR(200) NOT NULL,
    section_ref VARCHAR(160) NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_survey_sessions (
    id SERIAL PRIMARY KEY,
    student_usn VARCHAR(32) NOT NULL,
    subject_code VARCHAR(24) NOT NULL,
    faculty_name VARCHAR(120) NOT NULL,
    status VARCHAR(24) DEFAULT 'in_progress',
    current_step INTEGER DEFAULT 1,
    answers_json TEXT DEFAULT '{}',
    teaching_clarity DOUBLE PRECISION,
    punctuality DOUBLE PRECISION,
    lab_support DOUBLE PRECISION,
    co_coverage DOUBLE PRECISION,
    overall_rating DOUBLE PRECISION,
    qualitative_comment TEXT,
    sentiment VARCHAR(24),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS study_materials (
    id SERIAL PRIMARY KEY,
    subject_code VARCHAR(24) NOT NULL,
    section VARCHAR(8) NOT NULL,
    title VARCHAR(200) NOT NULL,
    material_type VARCHAR(32) DEFAULT 'notes',
    uploaded_by_name VARCHAR(120) NOT NULL,
    topics_json TEXT DEFAULT '[]',
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS universal_study_guides (
    id SERIAL PRIMARY KEY,
    subject_code VARCHAR(24) UNIQUE NOT NULL,
    subject_name VARCHAR(160) NOT NULL,
    merged_from_sections VARCHAR(64) DEFAULT 'A, B, C',
    study_guide_md TEXT NOT NULL,
    ppt_outline_json TEXT DEFAULT '[]',
    question_bank_json TEXT DEFAULT '[]',
    status VARCHAR(32) DEFAULT 'pending_review',
    approved_by_name VARCHAR(120),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS student_achievements (
    id SERIAL PRIMARY KEY,
    student_usn VARCHAR(32) NOT NULL,
    student_name VARCHAR(120) NOT NULL,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(32) NOT NULL,
    level VARCHAR(32) DEFAULT 'college',
    description TEXT NOT NULL,
    evidence_url VARCHAR(300) NOT NULL,
    points INTEGER DEFAULT 0,
    status VARCHAR(24) DEFAULT 'pending',
    verified_by_name VARCHAR(120),
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS parent_preferences (
    id SERIAL PRIMARY KEY,
    parent_user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    student_usn VARCHAR(32) NOT NULL,
    phone VARCHAR(24) NOT NULL,
    phone_verified BOOLEAN DEFAULT TRUE,
    opt_in BOOLEAN DEFAULT TRUE,
    preferred_language VARCHAR(8) DEFAULT 'en',
    quiet_start_hour INTEGER DEFAULT 21,
    quiet_end_hour INTEGER DEFAULT 7,
    daily_cap INTEGER DEFAULT 3
);

CREATE TABLE IF NOT EXISTS parent_alerts (
    id SERIAL PRIMARY KEY,
    parent_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    student_usn VARCHAR(32) NOT NULL,
    alert_type VARCHAR(48) NOT NULL,
    language VARCHAR(8) DEFAULT 'en',
    message_text TEXT NOT NULL,
    status VARCHAR(48) DEFAULT 'sent',
    reason VARCHAR(200) DEFAULT 'Delivered via WhatsApp Gateway',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(32) NOT NULL,
    user_query TEXT NOT NULL,
    eva_response TEXT NOT NULL,
    intent VARCHAR(64) NOT NULL,
    route_taken VARCHAR(48) NOT NULL,
    citations_json TEXT DEFAULT '[]',
    is_llm_fallback BOOLEAN DEFAULT FALSE,
    rbac_blocked BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    username VARCHAR(80) DEFAULT 'anonymous',
    role VARCHAR(32) DEFAULT 'anonymous',
    action VARCHAR(80) NOT NULL,
    namespace_requested VARCHAR(120) DEFAULT '',
    namespaces_allowed VARCHAR(240) DEFAULT '',
    intent VARCHAR(64) DEFAULT '',
    route_taken VARCHAR(48) DEFAULT '',
    rbac_status VARCHAR(32) DEFAULT 'allowed',
    detail TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes on foreign keys and retrieval-gate columns
CREATE INDEX IF NOT EXISTS idx_timetable_sec_active ON timetable_slots(section, is_active);
CREATE INDEX IF NOT EXISTS idx_att_student ON attendance_records(student_usn);
CREATE INDEX IF NOT EXISTS idx_marks_student ON internal_marks(student_usn);
CREATE INDEX IF NOT EXISTS idx_fees_student_status ON fee_records(student_usn, status);
CREATE INDEX IF NOT EXISTS idx_notices_ns ON notices(namespace);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_ns ON document_chunks(namespace);
CREATE INDEX IF NOT EXISTS idx_surveys_student ON feedback_survey_sessions(student_usn, subject_code);
CREATE INDEX IF NOT EXISTS idx_materials_subj ON study_materials(subject_code, section);
CREATE INDEX IF NOT EXISTS idx_ach_student_status ON student_achievements(student_usn, status);
CREATE INDEX IF NOT EXISTS idx_parent_alerts_parent ON parent_alerts(parent_user_id);
CREATE INDEX IF NOT EXISTS idx_chat_user_id ON chat_messages(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_rbac_created ON audit_logs(rbac_status, created_at DESC);

-- Enable Row-Level Security on ALL exposed public tables (defense-in-depth alongside Python RBAC Gate)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE timetable_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE faculty_availability ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE internal_marks ENABLE ROW LEVEL SECURITY;
ALTER TABLE fee_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE notices ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback_survey_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_materials ENABLE ROW LEVEL SECURITY;
ALTER TABLE universal_study_guides ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_achievements ENABLE ROW LEVEL SECURITY;
ALTER TABLE parent_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE parent_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Namespace-isolated RLS SELECT policies using app_metadata.role (never user_metadata)
DROP POLICY IF EXISTS eva_chunk_namespace_gate ON document_chunks;
CREATE POLICY eva_chunk_namespace_gate ON document_chunks
    FOR SELECT
    TO authenticated
    USING (
        namespace = 'public'
        OR (((select auth.jwt()) -> 'app_metadata' ->> 'role') = 'student' AND namespace IN ('public', 'student_shared'))
        OR (((select auth.jwt()) -> 'app_metadata' ->> 'role') = 'staff' AND namespace IN ('public', 'student_shared', 'staff_private'))
        OR (((select auth.jwt()) -> 'app_metadata' ->> 'role') = 'management' AND namespace IN ('public', 'staff_private', 'management_analytics'))
    );

DROP POLICY IF EXISTS eva_notices_namespace_gate ON notices;
CREATE POLICY eva_notices_namespace_gate ON notices
    FOR SELECT
    TO authenticated
    USING (
        namespace = 'public'
        OR (((select auth.jwt()) -> 'app_metadata' ->> 'role') = 'staff' AND namespace IN ('public', 'staff_private'))
        OR (((select auth.jwt()) -> 'app_metadata' ->> 'role') = 'management' AND namespace IN ('public', 'staff_private', 'management_analytics'))
    );
