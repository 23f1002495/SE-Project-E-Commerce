import sys
from pathlib import Path

backend = r"C:\Users\dinesh karthik\Downloads\final 2\final\Backend"
sys.path.insert(0, backend)

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception as e:
    print('dotenv not available or failed to load:', e)

try:
    from app import app as flask_app, initialize_defaults
except Exception as e:
    print('Failed to import app or initialize_defaults:', e)
    raise

with flask_app.app_context():
    initialize_defaults()

print('DB initialization completed')
