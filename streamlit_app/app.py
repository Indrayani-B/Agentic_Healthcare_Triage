"""
app.py
Streamlit dashboard for the Healthcare Triage & Coordination Agent.
Wired to the LangGraph pipeline (graph/build_graph.py).
"""

import sys
import os
import sqlite3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
from graph.build_graph import build_patient_intake_graph
from graph.state import PatientState
from agents.assignment_agent import handle_consultation_complete
from utils.db_operations import (list_doctors, list_queue, get_patient_name, find_active_duplicate,  add_doctor, remove_doctor)
from utils.db_setup import DB_PATH


st.set_page_config(page_title="Healthcare Triage Agent", layout="wide", page_icon="🏥")

DEPT_META = {
    "emergency":  {"color": "#e03131", "icon": "🔴", "label": "Emergency"},
    "psychiatric": {"color": "#7048e8", "icon": "🟣", "label": "Psychiatric"},
    "general":    {"color": "#2f9e44", "icon": "🟢", "label": "General"},
}


@st.cache_resource
def get_graph():
    return build_patient_intake_graph()


graph_app = get_graph()

st.title("🏥 Agentic Healthcare Triage & Coordination System")
st.caption("LangGraph agent → symptom classification → doctor assignment → priority waiting-list")

# -----------------------------------------------------------------------
# TOP METRICS
# -----------------------------------------------------------------------

doctors = list_doctors()
queue_rows = list_queue()

available_count = sum(1 for d in doctors if d[3] == 1)
busy_count = len(doctors) - available_count

m1, m2, m3, m4 = st.columns(4)
m1.metric("Doctors available", available_count)
m2.metric("Doctors busy", busy_count)
m3.metric("Patients waiting", len(queue_rows))
m4.metric("Total doctors", len(doctors))

st.divider()

tab_intake, tab_doctors, tab_queue = st.tabs(["🩺 New Patient", "👨‍⚕️ Doctor Status", "⏳ Waiting Queue"])

# -----------------------------------------------------------------------
# TAB 1: Patient Intake
# -----------------------------------------------------------------------

with tab_intake:
    st.subheader("Submit Patient's Symptoms for Triage")

    # Show the result of the last submission (survives the rerun below)
    if "last_intake_result" in st.session_state:
        res = st.session_state.pop("last_intake_result")
        if res["type"] == "error":
            st.error(res["message"])
        elif res["type"] == "duplicate":
            st.warning(res["message"])
        else:
            dept = res["department"]
            meta = DEPT_META[dept]
            st.markdown(
                f"<div style='padding:14px;border-radius:10px;background:{meta['color']}15;"
                f"border:1px solid {meta['color']}40;'>"
                f"<span style='font-size:1.3em;'>{meta['icon']} <b>{meta['label']}</b> ward"
                f"&nbsp;&nbsp;|&nbsp;&nbsp;Urgency <b>{res['urgency']}/10</b></span>"
                f"</div>",
                unsafe_allow_html=True
            )
            st.write(f"**Agent reasoning:** {res['reasoning']}")
            if res["assigned"]:
                st.success(f"✅ **{res['patient_name']}** assigned to **{res['doctor_name']}**")
            else:
                st.info(f"⏳ No {dept} doctor free right now — **{res['patient_name']}** added to the queue.")

    col1, col2, col3 = st.columns([1, 2, 1])  # middle column is narrower

    with col2:
        with st.container(border=True):
            st.markdown(
                    """
                    <h3 style='text-align: center; margin-bottom: 20px;'>
                        📝 Patient Intake Form
                    </h3>
                    """,
                    unsafe_allow_html=True
                )

            with st.form("intake_form", clear_on_submit=True):
                patient_name = st.text_input("Patient name")
                symptom_text = st.text_area("Describe your symptoms", height=120)
                submitted = st.form_submit_button(
                    "Submit to Triage Agent",
                    use_container_width=True
                )

    if submitted:
        if not patient_name or not symptom_text:
            st.warning("Please enter both a name and symptom description.")
        else:
            existing = find_active_duplicate(patient_name.strip(), symptom_text.strip())
            if existing:
                existing_status = existing[5]  # status column
                st.session_state["last_intake_result"] = {
                    "type": "duplicate",
                    "message": f"**{patient_name}** already has an active case with these symptoms "
                               f"(status: **{existing_status}**). They must be marked complete before "
                               f"resubmitting the same case."
                }
                st.rerun()
            else:
                with st.spinner("Agent is analyzing symptoms and routing..."):
                    initial_state: PatientState = {
                        "name": patient_name.strip(),
                        "symptom_description": symptom_text.strip(),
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
                    result = graph_app.invoke(initial_state)

                if not result.get("classified"):
                    st.session_state["last_intake_result"] = {
                        "type": "error",
                        "message": f"Classification failed: {result.get('classification_error')}. "
                                   f"Patient recorded, flagged for manual triage."
                    }
                else:
                    st.session_state["last_intake_result"] = {
                        "type": "success",
                        "department": result["department"],
                        "urgency": result["urgency_score"],
                        "reasoning": result["reasoning"],
                        "assigned": result["assigned"],
                        "doctor_name": result.get("doctor_name"),
                        "patient_name": patient_name.strip()
                    }
                # Rerun so the top metrics + doctor board reflect the new state immediately
                st.rerun()

# -----------------------------------------------------------------------
# TAB 2: Doctor Status Board
# -----------------------------------------------------------------------

with tab_doctors:
    st.subheader("Doctor Availability")
 
    with st.expander("➕ Add New Doctor"):
        with st.form("add_doctor_form", clear_on_submit=True):
            new_doc_name = st.text_input("Doctor name")
            new_doc_specialty = st.selectbox("Specialty", ["general", "emergency", "psychiatric"])
            add_submitted = st.form_submit_button("Add Doctor")
 
        if add_submitted:
            if not new_doc_name.strip():
                st.warning("Please enter a doctor name.")
            else:
                add_doctor(new_doc_name.strip(), new_doc_specialty)
                st.success(f"{new_doc_name.strip()} added to {new_doc_specialty}.")
                st.rerun()
 
    cols = st.columns(3)
    for i, dept in enumerate(["general", "emergency", "psychiatric"]):
        meta = DEPT_META[dept]
        with cols[i]:
            st.markdown(f"#### {meta['icon']} {meta['label']}")
            dept_doctors = [d for d in doctors if d[2] == dept]
 
            if not dept_doctors:
                st.caption("No doctors in this department.")
 
            for doctor_id, name, spec, is_available, current_patient_id in dept_doctors:
                with st.container(border=True):
                    if is_available:
                        st.markdown(f"🟢 **{name}**")
                        st.caption("Available")
 
                        remove_col, _ = st.columns([1, 2])
                        with remove_col:
                            if st.button("🗑️ Remove", key=f"remove_{doctor_id}"):
                                result = remove_doctor(doctor_id)
                                if result["removed"]:
                                    st.success(result["message"])
                                else:
                                    st.error(result["message"])
                                st.rerun()
                    else:
                        patient_name_display = get_patient_name(current_patient_id)
                        st.markdown(f"🔴 **{name}**")
                        st.caption(f"With: {patient_name_display}")
 
                        if st.button("Mark Complete", key=f"complete_{doctor_id}", use_container_width=True):
                            conn = sqlite3.connect(DB_PATH)
                            cur = conn.cursor()
                            cur.execute(
                                """SELECT consultation_id FROM consultations
                                   WHERE doctor_id = ? AND completed_at IS NULL
                                   ORDER BY assigned_at DESC LIMIT 1""",
                                (doctor_id,)
                            )
                            row = cur.fetchone()
                            conn.close()
 
                            if row:
                                consultation_id = row[0]
                                outcome = handle_consultation_complete(consultation_id, doctor_id, spec)
                                if outcome["reassigned"]:
                                    st.success(outcome["message"])
                                else:
                                    st.info(outcome["message"])
                                st.rerun()
                            else:
                                st.error("Could not find matching consultation record.")
 
# -----------------------------------------------------------------------
# TAB 3: Live Queue
# -----------------------------------------------------------------------
 
with tab_queue:
    st.subheader("Patients Waiting")
 
    if not queue_rows:
        st.success("No patients currently waiting.")
    else:
        cols = st.columns(3)
        for i, dept in enumerate(["general", "emergency", "psychiatric"]):
            meta = DEPT_META[dept]
            with cols[i]:
                st.markdown(f"#### {meta['icon']} {meta['label']}")
                dept_queue = [q for q in queue_rows if q[2] == dept]
 
                if not dept_queue:
                    st.caption("Queue empty")
                else:
                    for queue_id, patient_id, d, urgency, enqueued_at in dept_queue:
                        p_name = get_patient_name(patient_id)
                        with st.container(border=True):
                            st.markdown(f"**{p_name}**")
                            st.caption(f"Urgency {urgency}/10 · waiting since {enqueued_at}")
 
st.divider()
st.caption("Built with LangGraph + Groq + Streamlit + SQLite")