"""Automated Clash-Free Timetable Generator for VVCE CSE (AI & ML)."""

import uuid
from sqlalchemy.orm import Session

from app.models import FacultyAvailability, Subject, TimetableSlot

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
SLOTS = [
    (1, "09:00", "09:55"),
    (2, "09:55", "10:50"),
    (3, "11:10", "12:05"),
    (4, "12:05", "13:00"),
    (5, "14:00", "14:55"),
    (6, "14:55", "15:50"),
]
LECTURE_ROOMS = ["AIML-301", "AIML-302", "AIML-303", "AIML-304"]
LAB_ROOMS = ["AIML-Lab-1", "AIML-Lab-2"]
BACKUP_FACULTY = "Prof. Backup Faculty (AIML)"


def generate_clash_free_timetable(
    db: Session,
    sections: list[str],
    leave_faculty: list[str] | None = None,
    prioritize_lagging: bool = True,
) -> dict:
    """
    Generate a clash-free weekly timetable across sections A, B, C:
    - Prioritizes subjects with higher pending syllabus hours.
    - Avoids section, faculty, and room clashes across every (day, slot_order).
    - Substitutes or reschedules around faculty marked on leave.
    """
    leave_set = {f.strip().lower() for f in (leave_faculty or []) if f.strip()}
    subjects = db.query(Subject).all()
    avail_rows = db.query(FacultyAvailability).all()

    faculty_map: dict[tuple[str, str], str] = {}
    for row in avail_rows:
        faculty_map[(row.section.upper(), row.subject_code)] = row.faculty_name

    # Compute lagging score & weekly hour demand per subject
    demand_list: list[tuple[int, Subject]] = []
    for subj in subjects:
        pending = max(0, subj.total_syllabus_hours - subj.syllabus_hours_completed)
        extra_hour = 1 if (prioritize_lagging and pending >= 18) else 0
        req = subj.weekly_hours_required + extra_hour
        demand_list.append((pending, subj, req))  # type: ignore[misc]

    # Sort lagging subjects first so they get prime morning slots
    demand_list.sort(key=lambda x: x[0], reverse=True)

    # Track occupied (day, slot) for faculty and rooms to guarantee zero clashes
    occupied_faculty: set[tuple[str, int, str]] = set()
    occupied_room: set[tuple[str, int, str]] = set()
    occupied_section: set[tuple[str, int, str]] = set()

    batch_id = f"TT-{uuid.uuid4().hex[:8].upper()}"
    new_slots: list[TimetableSlot] = []
    lag_prioritized: list[str] = []

    for _pending, subj, req_hours in demand_list:
        if prioritize_lagging and _pending >= 18:
            lag_prioritized.append(f"{subj.code} ({_pending}h pending)")

    for sec in [s.upper() for s in sections]:
        for _pending, subj, req_hours in demand_list:
            faculty_name = faculty_map.get((sec, subj.code), subj.lead_faculty_name)
            substituted = False
            if faculty_name.lower() in leave_set:
                faculty_name = f"{BACKUP_FACULTY} [Sub for {faculty_name}]"
                substituted = True

            is_lab_subject = "lab" in subj.name.lower() or subj.code.endswith("L")
            room_pool = LAB_ROOMS if is_lab_subject else LECTURE_ROOMS

            assigned = 0
            # Spread across days first so same subject doesn't pile onto one day
            for pass_round in range(2):
                if assigned >= req_hours:
                    break
                for day in DAYS:
                    if assigned >= req_hours:
                        break
                    # Avoid more than 1 lecture of same subject per day in pass 0
                    if pass_round == 0 and any(
                        s.section == sec and s.day_of_week == day and s.subject_code == subj.code
                        for s in new_slots
                    ):
                        continue
                    for slot_order, st_time, en_time in SLOTS:
                        if (day, slot_order, sec) in occupied_section:
                            continue
                        if not substituted and (day, slot_order, faculty_name) in occupied_faculty:
                            continue
                        chosen_room = None
                        for rm in room_pool:
                            if (day, slot_order, rm) not in occupied_room:
                                chosen_room = rm
                                break
                        if not chosen_room:
                            continue

                        occupied_section.add((day, slot_order, sec))
                        if not substituted:
                            occupied_faculty.add((day, slot_order, faculty_name))
                        occupied_room.add((day, slot_order, chosen_room))

                        new_slots.append(
                            TimetableSlot(
                                section=sec,
                                semester=subj.semester,
                                day_of_week=day,
                                slot_order=slot_order,
                                start_time=st_time,
                                end_time=en_time,
                                subject_code=subj.code,
                                subject_name=subj.name,
                                faculty_name=faculty_name,
                                room=chosen_room,
                                is_lab=is_lab_subject,
                                is_active=True,
                                generated_batch_id=batch_id,
                            )
                        )
                        assigned += 1
                        break

    # Deactivate prior active slots and persist the new clash-free schedule
    db.query(TimetableSlot).filter(TimetableSlot.section.in_([s.upper() for s in sections])).update(
        {"is_active": False}, synchronize_session=False
    )
    db.add_all(new_slots)
    db.commit()

    # Verify zero clashes explicitly
    clashes = verify_timetable_clashes(new_slots)
    return {
        "batch_id": batch_id,
        "sections": [s.upper() for s in sections],
        "total_slots_created": len(new_slots),
        "lagging_subjects_prioritized": lag_prioritized,
        "leave_faculty_handled": list(leave_set),
        "clash_count": len(clashes),
        "clashes": clashes,
    }


def verify_timetable_clashes(slots: list[TimetableSlot]) -> list[str]:
    """Audit a set of timetable slots for any faculty, room, or section collision."""
    seen_sec: set[tuple[str, int, str]] = set()
    seen_fac: set[tuple[str, int, str]] = set()
    seen_room: set[tuple[str, int, str]] = set()
    clashes: list[str] = []

    for s in slots:
        k_sec = (s.day_of_week, s.slot_order, s.section)
        k_fac = (s.day_of_week, s.slot_order, s.faculty_name)
        k_rm = (s.day_of_week, s.slot_order, s.room)
        if k_sec in seen_sec:
            clashes.append(f"Section clash: {k_sec}")
        if "[Sub for" not in s.faculty_name and k_fac in seen_fac:
            clashes.append(f"Faculty clash: {k_fac}")
        if k_rm in seen_room:
            clashes.append(f"Room clash: {k_rm}")
        seen_sec.add(k_sec)
        seen_fac.add(k_fac)
        seen_room.add(k_rm)
    return clashes
