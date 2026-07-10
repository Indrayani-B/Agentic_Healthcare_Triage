"""
patient_pipeline.py
Stage 3: plain-Python pipeline connecting the LLM classifier to the
database layer. No LangGraph yet -- this proves the core logic works
end-to-end before we wrap it in agent/graph structure.

Flow:
    symptom text -> classify_symptoms() -> add_patient()
    -> update_patient_classification() -> assign_or_queue_patient()
    -> return final outcome
"""

from agents.classifier_agent import classify_symptoms
from utils.db_operations import (
    add_patient,
    update_patient_classification,
    assign_or_queue_patient
)


def process_new_patient(name: str, symptom_description: str) -> dict:
    """
    Full intake pipeline for one patient. Returns a dict summarizing
    what happened -- classification result plus assignment/queue outcome.

    If classification fails, the patient still exists in the DB (status
    stays 'waiting', department/urgency stay NULL) so no data is lost --
    this can be retried or flagged for manual triage.
    """
    # Step 1: record the patient's arrival immediately, before anything
    # that could fail (LLM call). This guarantees they're never "lost."
    patient_id = add_patient(name, symptom_description)

    # Step 2: classify. If this throws, we still return a partial result
    # instead of crashing the whole pipeline.
    try:
        classification = classify_symptoms(symptom_description)
    except ValueError as e:
        return {
            "patient_id": patient_id,
            "classified": False,
            "error": str(e),
            "message": "Patient recorded but classification failed. Needs manual triage."
        }

    department = classification["department"]
    urgency_score = classification["urgency_score"]
    reasoning = classification["reasoning"]

    # Step 3: save the classification result onto the patient record.
    update_patient_classification(patient_id, department, urgency_score)

    # Step 4: try to assign a doctor now, or queue if none free.
    assignment_result = assign_or_queue_patient(patient_id, department, urgency_score)

    return {
        "patient_id": patient_id,
        "classified": True,
        "department": department,
        "urgency_score": urgency_score,
        "reasoning": reasoning,
        **assignment_result  # merges in 'assigned', 'doctor_name', etc.
    }


# ---------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------

if __name__ == "__main__":
    test_patients = [
        ("Rahul Sharma", "severe chest pain and trouble breathing"),
        ("Anita Deshmukh", "mild headache and runny nose for two days"),
        ("Suresh Patil", "feeling extremely anxious, having panic attacks daily"),
        ("Meera Joshi", "twisted my ankle playing football"),
    ]

    for name, symptoms in test_patients:
        print(f"\n--- Processing: {name} ---")
        result = process_new_patient(name, symptoms)
        print(result)