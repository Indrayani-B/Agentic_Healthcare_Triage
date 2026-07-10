import sqlite3
import os

# DB file will be created in the project root directory
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),  "hospital.db" ) 


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")  # Enable foreign key support
    return conn

def create_tables():
    conn = get_connection()
    cursor = conn.cursor()
    
    
    #    # --- doctors ---------------------------------------------------
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS doctors (
            doctor_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialty TEXT NOT NULL CHECK (specialty IN ('general', 'emergency', 'psychiatric')),
            is_available INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
            current_patient_id INTEGER,
            FOREIGN KEY (current_patient_id) REFERENCES patients(patient_id)
        )
    """)
 
    # --- patients ----------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            symptom_description TEXT NOT NULL,
            department TEXT CHECK (department IN ('general', 'emergency', 'psychiatric')),
            urgency_score INTEGER CHECK (urgency_score BETWEEN 1 AND 10),
            status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'assigned', 'completed')),
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
 
    # --- queue -------------------------------------------------------
    # Only holds rows for patients currently waiting for a doctor.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            department TEXT NOT NULL CHECK (department IN ('general', 'emergency', 'psychiatric')),
            urgency_score INTEGER NOT NULL CHECK (urgency_score BETWEEN 1 AND 10),
            enqueued_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
        )
    """)
 
    # --- consultations -------------------------------------------------
    # Historical log -- doubles as your audit trail / demo artifact.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS consultations (
            consultation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            doctor_id INTEGER NOT NULL,
            assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
            FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
        )
    """)
 
    conn.commit()
    conn.close()
    print(f"Database ready at: {DB_PATH}")
 
 
def seed_doctors():
    """Adds a small set of sample doctors so the system has something
    to route patients to. Safe to run multiple times -- checks first."""
    conn = get_connection()
    cursor = conn.cursor()
 
    cursor.execute("SELECT COUNT(*) FROM doctors")
    if cursor.fetchone()[0] > 0:
        print("Doctors already seeded, skipping.")
        conn.close()
        return
 
    sample_doctors = [
        ("Dr. Anjali Rao", "general"),
        ("Dr. Vikram Shah", "general"),
        ("Dr. Priya Menon", "emergency"),
        ("Dr. Karan Desai", "emergency"),
        ("Dr. Neha Kulkarni", "psychiatric"),
        ("Dr. Rohan Iyer", "psychiatric"),
    ]
 
    cursor.executemany(
        "INSERT INTO doctors (name, specialty, is_available) VALUES (?, ?, 1)",
        sample_doctors
    )
 
    conn.commit()
    conn.close()
    print(f"Seeded {len(sample_doctors)} doctors.")
 
 
if __name__ == "__main__":
    create_tables()
    seed_doctors()