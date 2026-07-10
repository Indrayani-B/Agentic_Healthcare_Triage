"""
assignment_agent.py
Doctor matching + queue logic. Handles what happens when a doctor
finishes a consultation:
    1. Mark the consultation complete + free up the doctor
    2. Check that doctor's department queue for the next-priority patient
    3. If someone's waiting, auto-assign them to the now-free doctor

This is intentionally NOT a LangGraph node -- it's a reactive one-shot
action triggered by a UI event (the "Mark Complete" button), not a
multi-step reasoning flow. Forcing it into the graph would add
complexity without benefit.
"""

from utils.db_operations import complete_consultation, try_reassign_from_queue


def handle_consultation_complete(consultation_id: int, doctor_id: int, department: str) -> dict:
    """
    Call this from the Streamlit 'Mark Complete' button handler.

    Returns a dict describing what happened next -- either a new patient
    was pulled from the queue and assigned, or the doctor is now free
    with nobody waiting.
    """
    # Step 1: complete the consultation, free the doctor
    complete_consultation(consultation_id, doctor_id)

    # Step 2 + 3: check the queue for this department, reassign if possible
    reassignment = try_reassign_from_queue(department)

    if reassignment is None:
        return {
            "doctor_freed": True,
            "reassigned": False,
            "message": f"Doctor is now free. No patients waiting in {department} queue."
        }

    if reassignment["assigned"]:
        return {
            "doctor_freed": True,
            "reassigned": True,
            "new_patient_doctor": reassignment["doctor_name"],
            "new_consultation_id": reassignment["consultation_id"],
            "message": f"Next patient from queue auto-assigned to {reassignment['doctor_name']}."
        }

    # Edge case: reassignment attempted but somehow failed (shouldn't
    # normally happen since we just freed a doctor in this department)
    return {
        "doctor_freed": True,
        "reassigned": False,
        "message": "Doctor freed but reassignment did not succeed. Check queue manually."
    }


# ---------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------

if __name__ == "__main__":
    from main import process_new_patient

    # Fill both general doctor slots, then queue a third
    r1 = process_new_patient("Patient A", "mild fever")
    r2 = process_new_patient("Patient B", "sore throat")
    r3 = process_new_patient("Patient C", "minor cough")  # should queue

    print("Patient A result:", r1)
    print("Patient B result:", r2)
    print("Patient C result (should be queued):", r3)

    # Now complete Patient A's consultation and confirm Patient C gets
    # auto-reassigned
    print("\n--- Completing Patient A's consultation ---")
    outcome = handle_consultation_complete(
        r1["consultation_id"], r1["doctor_id"], r1["department"]
    )
    print(outcome)