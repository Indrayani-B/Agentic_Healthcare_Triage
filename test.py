# from main import process_new_patient
# result = process_new_patient('Third General Patient', 'mild fever and sore throat')
# print(result)

import sqlite3
conn = sqlite3.connect('hospital.db')
cur = conn.cursor()
cur.execute('DELETE FROM patients')
cur.execute('DELETE FROM queue')
cur.execute('DELETE FROM consultations')
cur.execute('UPDATE doctors SET is_available=1, current_patient_id=NULL')
conn.commit()
conn.close()
print('Reset done')