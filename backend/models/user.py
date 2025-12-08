from extensions import db
from datetime import datetime
from utils.timezone_utils import ist_now

def _ist_now_naive():
    """Return current IST datetime (with both date and time) as naive datetime for database defaults."""
    dt = ist_now()
    # Ensure we have both date and time components
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond)

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    fullname = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20))
    address = db.Column(db.VARCHAR(200))
    age = db.Column(db.Integer)
    gender = db.Column(db.String(10))
    active = db.Column(db.Boolean, default=True)
    agent_status = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, default=_ist_now_naive)