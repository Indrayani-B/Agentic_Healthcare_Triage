# 🏥 Agentic Healthcare Triage & Coordination System 

An intelligent, production-ready healthcare routing and triage system built with **LangGraph**, **LangChain**, **ChatGroq (LLaMA 3.3 70B)**, **Streamlit**, and **SQLite**. 

This system automates patient intake, classifies clinical symptoms via an LLM, assigns patients to available department doctors in real-time, and manages a priority-based waiting list (queue) when doctors are busy.

---

## 📖 Table of Contents
1. [Key Features](#-key-features)
2. [System Architecture](#%EF%B8%8F-system-architecture)
3. [Project Directory Structure](#-project-directory-structure)
4. [Database Schema](#-database-schema)
5. [Installation & Setup](#-installation--setup)
6. [How to Run](#-how-to-run)
7. [How It Works](#-how-it-works)
8. [Testing & DB Reset](#-testing--db-reset)

---

## 🌟 Key Features

* **LLM-Powered Symptom Triage**: Employs a zero-temperature LLaMA-3.3-70B model via Groq API to categorize symptoms into wards and assess urgency scores (1-10) with clinical reasoning.
* **Stateful Orchestration (LangGraph)**: Models the patient intake, triage, and assignment lifecycle as a state machine. Ensures reliability by capturing patient arrival before any LLM execution to prevent data loss.
* **Fail-Safe Design**: If the LLM classification fails (e.g., API downtime or bad input format), the patient is preserved in the database and flagged for manual triage.
* **Priority Queue Management**: Automatically places patients in a waiting list when matching doctors are busy. Sorts the queue by **Urgency Score (Desc)** first, then by **Time Enqueued (Asc)** (FIFO tiebreaker).
* **Reactive Auto-Assignment**: When a doctor completes a consultation, the system automatically checks the queue for the next highest-priority patient in that department and routes them immediately.
* **Interactive Streamlit Dashboard**: Real-time management console containing:
  * **🩺 New Patient**: Triage form with visual feedback on classification, urgency, and doctor assignment.
  * **👨‍⚕️ Doctor Status**: Live roster showing availability, current patients, addition of new doctors, and consultation completion actions.
  * **⏳ Waiting Queue**: Visual representation of the waiting queues for each department.

---

## 🛠️ System Architecture

The project is structured around clear separation of concerns: **Database operations** manage persistent state, **LLM/LangGraph** handles intelligent decision logic, and **Streamlit** provides the reactive user interface.

### Triage & Coordination Flow
```mermaid
graph TD
    Start([Patient Submitted via UI]) --> Intake[intake_node<br/>Record patient in DB with 'waiting' status]
    Intake --> Classify[classify_node<br/>Call LLM Symptom Classifier via Groq]
    Classify --> Route{Is Classified?}
    Route -- Yes --> Assign[assign_node<br/>Assign free doctor / Add to Queue if busy]
    Route -- No --> Flag[flag_for_review_node<br/>Flag patient for manual triage]
    Assign --> End([Flow Completed])
    Flag --> End
```

### High-Level Component Interaction
```mermaid
graph LR
    UI[Streamlit Dashboard] <--> |Triggers Intake & Completion| DB[(SQLite Database)]
    UI <--> |Invokes Graph State Machine| Graph[LangGraph Orchestrator]
    Graph <--> |Executes Operations| DB
    Graph <--> |Classifies Symptoms| LLM[ChatGroq LLaMA 3.3]
```

---

## 📁 Project Structure

* **run_app.py**: Helper script to launch the Streamlit dashboard.
* **main.py**: Plain Python pipeline connecting the LLM classifier to the database layer
* **test.py**: Testing utility to reset the SQLite database.
* **hospital.db**: SQLite database storing patients, doctors, queue, and consultations.
* **agents/**: Contains the LLM classifier agent and doctor assignment agent .
* **graph/**: Contains the LangGraph workflow compilation and state definitions.
* **streamlit_app/**: Contains the interactive Streamlit dashboard interface (`app.py`).
* **utils/**: Contains database setup (`db_setup.py`) and helper operations (`db_operations.py`).

---

## 🗄️ Database Schema

The database is built on **SQLite** (`hospital.db`). Foreign keys are enforced (`PRAGMA foreign_keys = ON`) to ensure data integrity.

```mermaid
erDiagram
    doctors {
        INTEGER doctor_id PK
        TEXT name
        TEXT specialty "general / emergency / psychiatric"
        INTEGER is_available "0 or 1"
        INTEGER current_patient_id FK
    }
    patients {
        INTEGER patient_id PK
        TEXT name
        TEXT symptom_description
        TEXT department "general / emergency / psychiatric"
        INTEGER urgency_score "1 to 10"
        TEXT status "waiting / assigned / completed"
        TIMESTAMP created_at
    }
    queue {
        INTEGER queue_id PK
        INTEGER patient_id FK
        TEXT department
        INTEGER urgency_score
        TIMESTAMP enqueued_at
    }
    consultations {
        INTEGER consultation_id PK
        INTEGER patient_id FK
        INTEGER doctor_id FK
        TIMESTAMP assigned_at
        TIMESTAMP completed_at
    }

    patients ||--o| doctors : "assigned to"
    patients ||--o| queue : "placed in"
    patients ||--o{ consultations : "has"
    doctors ||--o{ consultations : "conducts"
```

---

## 🚀 Installation & Setup

### 1. Clone the repository and navigate to directory:
```bash
cd healthcare-router
```

### 2. Set up a Python Virtual Environment:
```bash
python -m venv venv
health_env\Scripts\activate      # On Windows
source health_env/bin/activate   # On macOS/Linux
```

### 3. Install Dependencies:
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables:
Create a `.env` file in the root directory and add your **Groq API Key**:
```env
GROQ_API_KEY=gsk_your_actual_groq_api_key_here
```

### 5. Initialize & Seed Database:
Run the setup script to create tables and seed default doctors (2 general, 2 emergency, 2 psychiatric):
```bash
python utils/db_setup.py
```

---

## 🖥️ How to Run

### Run the Interactive Streamlit Dashboard
The dashboard provides a real-time visual interface to submit patients, inspect the queue, and complete consultations.
```bash
python run_app.py
```
*Alternatively, you can start it directly with `streamlit run streamlit_app/app.py`.*

### Run the CLI Pipeline 
You can run the plain Python pipeline in the terminal to process a batch of mock patients:
```bash
python main.py
```

---

## ⚙️ How It Works

1. **Patient Submission**: The Streamlit intake form collects a patient's name and description of symptoms.
2. **Immediate Persistence**: The LangGraph entry point (`intake_node`) saves the patient in the DB immediately.
3. **AI Classification**: The `classify_node` invokes `llama-3.3-70b-versatile` to yield a structured JSON response specifying the `department`, `urgency_score`, and `reasoning`.
4. **Intelligent Assignment**:
   - If a doctor in the matching specialty is available, the system marks the doctor busy, creates a consultation entry, and changes the patient's status to `assigned`.
   - If all department doctors are busy, the patient is appended to the `queue` with their assigned urgency score.
5. **Autoreactive Reassignment**: When a coordinator clicks **"Mark Complete"** for a doctor on the dashboard:
   - The consultation's `completed_at` is set, and the doctor's status becomes `available`.
   - The system immediately inspects the queue for that specialty. It fetches the highest urgency patient (with oldest enqueued time as tiebreaker), assigns them to the doctor, and updates the database, all in a single transaction.

