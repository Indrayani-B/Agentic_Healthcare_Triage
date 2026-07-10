"""
state.py
Shared state object that flows through every node in the patient
intake graph. Each node reads what it needs and writes its results
back into this same object.
"""

from typing import TypedDict, Optional


class PatientState(TypedDict):
    # --- input ---
    name: str
    symptom_description: str

    # --- filled in by intake_node ---
    patient_id: Optional[int]

    # --- filled in by classify_node ---
    classified: Optional[bool]
    department: Optional[str]
    urgency_score: Optional[int]
    reasoning: Optional[str]
    classification_error: Optional[str]

    # --- filled in by assign_node ---
    assigned: Optional[bool]
    doctor_id: Optional[int]
    doctor_name: Optional[str]
    consultation_id: Optional[int]
    outcome_message: Optional[str]