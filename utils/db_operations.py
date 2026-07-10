"""
db_operations.py
All read/write functions the rest of the app uses to talk to hospital.db.
Nothing in here is AI-specific -- pure database logic. Keeping it isolated
means we can unit-test the queue/assignment behavior without ever calling
the LLM.
"""

from utils.db_setup import get_connection


# ---------------------------------------------------------------------
# PATIENTS
# ---------------------------------------------------------------------

def add_patient(name: str, symptom_description: str) -> int:
    """Inserts a new patient with status 'waiting' (department/urgency
    get filled in later once the LLM classifies them). Returns patient_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO patients (name, symptom_description, status)
           VALUES (?, ?, 'waiting')""",
        (name, symptom_description)
    )
    patient_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return patient_id


def update_patient_classification(patient_id: int, department: str, urgency_score: int):
    """Called after the LLM classifies the patient's symptoms."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """UPDATE patients SET department = ?, urgency_score = ?
           WHERE patient_id = ?""",
        (department, urgency_score, patient_id)
    )
    conn.commit()
    conn.close()


def update_patient_status(patient_id: int, status: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE patients SET status = ? WHERE patient_id = ?",
        (status, patient_id)
    )
    conn.commit()
    conn.close()


def get_patient(patient_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,))
    row = cursor.fetchone()
    conn.close()
    return row


def get_patient_name(patient_id: int) -> str:
    """Quick name lookup -- used everywhere the UI needs to show a
    human-readable label instead of a raw patient_id."""
    row = get_patient(patient_id)
    return row[1] if row else f"Unknown (#{patient_id})"


def find_active_duplicate(name: str, symptom_description: str):
    """
    Checks if a patient with the same name AND same symptom text already
    has an active record (status != 'completed'). Used to block accidental
    double-submission from the intake form. Returns the existing patient
    row if found, else None.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """SELECT * FROM patients
           WHERE name = ? AND symptom_description = ? AND status != 'completed'
           ORDER BY created_at DESC LIMIT 1""",
        (name, symptom_description)
    )
    row = cursor.fetchone()
    conn.close()
    return row


def add_patient_with_classification(name: str, symptom_description: str,
                                     department: str, urgency_score: int) -> int:
    """Convenience wrapper for when classification has already succeeded
    and you want intake + classification recorded in one call."""
    patient_id = add_patient(name, symptom_description)
    update_patient_classification(patient_id, department, urgency_score)
    return patient_id


# ---------------------------------------------------------------------
# DOCTORS
# ---------------------------------------------------------------------

def get_available_doctor(department: str):
    """Returns one available doctor row for the given department, or
    None if nobody is free right now."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """SELECT * FROM doctors
           WHERE specialty = ? AND is_available = 1
           LIMIT 1""",
        (department,)
    )
    row = cursor.fetchone()
    conn.close()
    return row


def mark_doctor_busy(doctor_id: int, patient_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """UPDATE doctors SET is_available = 0, current_patient_id = ?
           WHERE doctor_id = ?""",
        (patient_id, doctor_id)
    )
    conn.commit()
    conn.close()


def mark_doctor_free(doctor_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """UPDATE doctors SET is_available = 1, current_patient_id = NULL
           WHERE doctor_id = ?""",
        (doctor_id,)
    )
    conn.commit()
    conn.close()


def list_doctors():
    """Used by the Streamlit dashboard to show current doctor status."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM doctors ORDER BY specialty, doctor_id")
    rows = cursor.fetchall()
    conn.close()
    return rows


def add_doctor(name: str, specialty: str) -> int:
    """Adds a new doctor, available by default. Returns doctor_id."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO doctors (name, specialty, is_available) VALUES (?, ?, 1)",
        (name, specialty)
    )
    doctor_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return doctor_id


def remove_doctor(doctor_id: int) -> dict:
    """
    Removes a doctor -- but only if they're not currently mid-consultation.
    Returns {'removed': bool, 'message': str} so the UI can show why it
    failed instead of silently doing nothing.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT is_available, name FROM doctors WHERE doctor_id = ?", (doctor_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return {"removed": False, "message": "Doctor not found."}

    is_available, name = row
    if not is_available:
        conn.close()
        return {
            "removed": False,
            "message": f"{name} is currently with a patient. Mark their consultation "
                       f"complete before removing them."
        }

    cursor.execute("DELETE FROM doctors WHERE doctor_id = ?", (doctor_id,))
    conn.commit()
    conn.close()
    return {"removed": True, "message": f"{name} removed."}


# ---------------------------------------------------------------------
# QUEUE
# ---------------------------------------------------------------------

def add_to_queue(patient_id: int, department: str, urgency_score: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO queue (patient_id, department, urgency_score)
           VALUES (?, ?, ?)""",
        (patient_id, department, urgency_score)
    )
    conn.commit()
    conn.close()


def get_next_in_queue(department: str):
    """The core prioritization query: highest urgency first, then
    whoever has been waiting longest (FIFO tiebreaker)."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """SELECT * FROM queue
           WHERE department = ?
           ORDER BY urgency_score DESC, enqueued_at ASC
           LIMIT 1""",
        (department,)
    )
    row = cursor.fetchone()
    conn.close()
    return row


def remove_from_queue(queue_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM queue WHERE queue_id = ?", (queue_id,))
    conn.commit()
    conn.close()


def list_queue(department: str = None):
    """Used by the Streamlit dashboard. Pass a department to filter,
    or leave blank to see the full waiting list across all wards."""
    conn = get_connection()
    cursor = conn.cursor()
    if department:
        cursor.execute(
            """SELECT * FROM queue WHERE department = ?
               ORDER BY urgency_score DESC, enqueued_at ASC""",
            (department,)
        )
    else:
        cursor.execute(
            "SELECT * FROM queue ORDER BY urgency_score DESC, enqueued_at ASC"
        )
    rows = cursor.fetchall()
    conn.close()
    return rows


# ---------------------------------------------------------------------
# CONSULTATIONS
# ---------------------------------------------------------------------

def create_consultation(patient_id: int, doctor_id: int) -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO consultations (patient_id, doctor_id)
           VALUES (?, ?)""",
        (patient_id, doctor_id)
    )
    consultation_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return consultation_id


def complete_consultation(consultation_id: int, doctor_id: int):
    """Marks the consultation done, frees up the doctor, and marks the
    patient's status as completed. This is the trigger point that should
    kick off reassignment from the queue."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """UPDATE consultations SET completed_at = CURRENT_TIMESTAMP
           WHERE consultation_id = ?""",
        (consultation_id,)
    )
    # look up which patient this consultation belongs to, mark them completed
    cursor.execute(
        "SELECT patient_id FROM consultations WHERE consultation_id = ?",
        (consultation_id,)
    )
    row = cursor.fetchone()
    conn.commit()
    conn.close()

    mark_doctor_free(doctor_id)
    if row:
        update_patient_status(row[0], "completed")


# ---------------------------------------------------------------------
# HIGH-LEVEL HELPER -- ties doctor lookup + queue together
# ---------------------------------------------------------------------

def assign_or_queue_patient(patient_id: int, department: str, urgency_score: int):
    """
    The core routing decision:
    - If a doctor is free in the right department, assign immediately.
    - Otherwise, add the patient to that department's queue.
    Returns a dict describing what happened, so the calling agent/node
    can report it back to the user.
    """
    doctor = get_available_doctor(department)

    if doctor:
        doctor_id = doctor[0]  # doctor_id is the first column
        mark_doctor_busy(doctor_id, patient_id)
        consultation_id = create_consultation(patient_id, doctor_id)
        update_patient_status(patient_id, "assigned")
        return {
            "assigned": True,
            "doctor_id": doctor_id,
            "doctor_name": doctor[1],
            "consultation_id": consultation_id
        }
    else:
        add_to_queue(patient_id, department, urgency_score)
        return {
            "assigned": False,
            "message": f"No {department} doctor available. Added to queue."
        }


def try_reassign_from_queue(department: str):
    """
    Call this right after a doctor becomes free (i.e. inside
    complete_consultation's caller). Pulls the next-priority patient
    from that department's queue, if any, and assigns them.
    """
    next_patient_row = get_next_in_queue(department)
    if not next_patient_row:
        return None  # nobody waiting for this department

    queue_id, patient_id, dept, urgency_score, enqueued_at = next_patient_row

    result = assign_or_queue_patient(patient_id, dept, urgency_score)
    if result["assigned"]:
        remove_from_queue(queue_id)
    return result