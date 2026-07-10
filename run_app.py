"""
run_app.py
Launches the Streamlit dashboard. Run with:
    python run_app.py
"""

import subprocess
import os

if __name__ == "__main__":
    app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "streamlit_app", "app.py")
    subprocess.run(["streamlit", "run", app_path])