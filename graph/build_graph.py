"""
build_graph.py
Wires the patient intake flow into a LangGraph StateGraph:

    START -> intake_node -> classify_node -> [conditional] -> assign_node -> END
                                            -> flag_for_review_node -> END

Each node is a thin wrapper around the already-tested functions in
agents/classifier_agent.py and utils/db_operations.py -- no new logic
is introduced here, only orchestration.
"""

from langgraph.graph import StateGraph, END

from graph.state import PatientState
from agents.classifier_agent import classify_symptoms
from utils.db_operations import (
    add_patient,
    update_patient_classification,
    assign_or_queue_patient,
    update_patient_status
)


# ---------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------

def intake_node(state: PatientState) -> PatientState:
    """Records the patient's arrival immediately -- before anything that
    could fail (the LLM call). Guarantees they're never lost."""
    patient_id = add_patient(state["name"], state["symptom_description"])
    state["patient_id"] = patient_id
    return state


def classify_node(state: PatientState) -> PatientState:
    """Calls the LLM classifier. Catches failure instead of crashing
    the graph -- the conditional edge routes accordingly."""
    try:
        result = classify_symptoms(state["symptom_description"])
        state["classified"] = True
        state["department"] = result["department"]
        state["urgency_score"] = result["urgency_score"]
        state["reasoning"] = result["reasoning"]

        update_patient_classification(
            state["patient_id"], result["department"], result["urgency_score"]
        )
    except ValueError as e:
        state["classified"] = False
        state["classification_error"] = str(e)

    return state


def assign_node(state: PatientState) -> PatientState:
    """Assigns an available doctor or adds the patient to the queue."""
    result = assign_or_queue_patient(
        state["patient_id"], state["department"], state["urgency_score"]
    )

    state["assigned"] = result["assigned"]
    if result["assigned"]:
        state["doctor_id"] = result["doctor_id"]
        state["doctor_name"] = result["doctor_name"]
        state["consultation_id"] = result["consultation_id"]
        state["outcome_message"] = f"Assigned to {result['doctor_name']}"
    else:
        state["outcome_message"] = result["message"]

    return state


def flag_for_review_node(state: PatientState) -> PatientState:
    """Classification failed -- patient stays in the system with
    status 'waiting' so hospital staff can manually triage them."""
    update_patient_status(state["patient_id"], "waiting")
    state["outcome_message"] = (
        f"Classification failed ({state.get('classification_error', 'unknown error')}). "
        f"Patient recorded, needs manual triage."
    )
    return state


# ---------------------------------------------------------------------
# Conditional routing
# ---------------------------------------------------------------------

def route_after_classification(state: PatientState) -> str:
    """Decides which node runs next based on whether classification
    succeeded."""
    if state.get("classified"):
        return "assign"
    return "flag_for_review"


# ---------------------------------------------------------------------
# Build the graph
# ---------------------------------------------------------------------

def build_patient_intake_graph():
    graph = StateGraph(PatientState)

    graph.add_node("intake", intake_node)
    graph.add_node("classify", classify_node)
    graph.add_node("assign", assign_node)
    graph.add_node("flag_for_review", flag_for_review_node)

    graph.set_entry_point("intake")
    graph.add_edge("intake", "classify")

    graph.add_conditional_edges(
        "classify",
        route_after_classification,
        {
            "assign": "assign",
            "flag_for_review": "flag_for_review"
        }
    )

    graph.add_edge("assign", END)
    graph.add_edge("flag_for_review", END)

    return graph.compile()


# ---------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------

if __name__ == "__main__":
    app = build_patient_intake_graph()

    test_patients = [
        ("Rahul Sharma", "severe chest pain and trouble breathing"),
        ("Anita Deshmukh", "mild headache and runny nose for two days"),
    ]

    for name, symptoms in test_patients:
        print(f"\n--- Processing via LangGraph: {name} ---")
        initial_state: PatientState = {
            "name": name,
            "symptom_description": symptoms,
            "patient_id": None,
            "classified": None,
            "department": None,
            "urgency_score": None,
            "reasoning": None,
            "classification_error": None,
            "assigned": None,
            "doctor_id": None,
            "doctor_name": None,
            "consultation_id": None,
            "outcome_message": None
        }
        final_state = app.invoke(initial_state)
        print(final_state)