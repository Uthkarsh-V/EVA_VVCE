"""Export current VVCE pilot rows from SQLite into idempotent PostgreSQL INSERT statements."""

import sqlite3

TABLES = [
    "users",
    "subjects",
    "timetable_slots",
    "faculty_availability",
    "exam_schedules",
    "attendance_records",
    "internal_marks",
    "fee_records",
    "notices",
    "knowledge_documents",
    "document_chunks",
    "feedback_survey_sessions",
    "study_materials",
    "universal_study_guides",
    "student_achievements",
    "parent_preferences",
]

BOOL_COLS = {
    "is_senior_professor",
    "is_active",
    "is_lab",
    "on_leave",
    "pinned",
    "phone_verified",
    "opt_in",
    "is_llm_fallback",
    "rbac_blocked",
}


def pg_val(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main() -> None:
    conn = sqlite3.connect("eva_vvce.db")
    conn.row_factory = sqlite3.Row
    sql_parts: list[str] = []

    for table in TABLES:
        rows = conn.execute(f"SELECT * FROM {table}").fetchall()
        if not rows:
            continue
        cols = list(rows[0].keys())
        col_list = ", ".join(cols)
        for row in rows:
            vals = []
            for c in cols:
                v = row[c]
                if c in BOOL_COLS and v is not None:
                    v = bool(v)
                vals.append(pg_val(v))
            sql_parts.append(f"INSERT INTO {table} ({col_list}) VALUES ({', '.join(vals)}) ON CONFLICT DO NOTHING;")
        sql_parts.append(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 1));")

    with open("supabase/seed_data.sql", "w", encoding="utf-8") as fh:
        fh.write("\n".join(sql_parts) + "\n")
    print(f"Exported {len(sql_parts)} SQL statements to supabase/seed_data.sql")


if __name__ == "__main__":
    main()
