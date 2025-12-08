from flask_restx import Namespace, Resource, fields
from datetime import timedelta
from datetime import timedelta
from flask import request
from models.user import User
from utils.authutils import hash_password, verify_password
from utils.timezone_utils import ist_isoformat
from extensions import db
from flask_jwt_extended import jwt_required, create_access_token

auth_namespace = Namespace('auth', description="Authentication API's")

user_model = auth_namespace.model('User', {
    "fullname": fields.String(required=True, description="User full name"),
    'email': fields.String(required=True, description='User email'),
    'password': fields.String(required=True, description='User password'),
    'role': fields.String(required=True, description='User role')
})

login_model = auth_namespace.model('Login', {
    'email': fields.String(required=True, description='User email'),
    'password': fields.String(required=True, description='User password'),
})


def ensure_admin_user():
    """Create a default admin account if none exists."""
    email = "admin@shopassist.com"
    admin = User.query.filter_by(email=email).first()
    if admin:
        admin.role = "admin"
        admin.active = True
        admin.agent_status = None
        db.session.commit()
        return admin

    admin = User(
        fullname="Store Admin",
        email=email,
        password=hash_password("Admin@123"),
        role="admin",
        address="Corporate HQ",
        age=32,
        gender="Other",
        active=True,
        agent_status=None,
    )
    db.session.add(admin)
    db.session.commit()
    return admin


def ensure_test_agent():
    """Seed a demo agent account if not present."""
    email = "agent@test.com"
    agent = User.query.filter_by(email=email).first()
    if agent:
        return agent

    agent = User(
        fullname="Test Agent",
        email=email,
        password=hash_password("password123"),
        role="agent",
        address="123 Support Lane",
        age=30,
        gender="Other",
        active=True,
        agent_status="approved",
    )
    db.session.add(agent)
    db.session.commit()
    return agent


def _user_payload(user: User) -> dict:
    """Return user data with role and sensitive fields.
    NOTE: Callers must verify the requester has authorization to see this user's role.
    """
    return {
        "id": user.id,
        "fullname": user.fullname,
        "email": user.email,
        "role": user.role,
        "address": user.address,
        "age": user.age,
        "gender": user.gender,
        "active": user.active,
        "agent_status": user.agent_status,
        "created_at": ist_isoformat(user.created_at),
    }


def _verify_user_role(user_id: int, required_role: str) -> bool:
    """Check if user exists and has the required role."""
    user = User.query.get(user_id)
    if not user:
        return False
    return (user.role or "").lower() == required_role.lower()


@auth_namespace.route('/register')
class register(Resource):
    def options(self):  # type: ignore[override]
        return {}, 204

    @auth_namespace.expect(user_model)
    def post(self):
        data = request.json or {}
        fullname = (data.get('fullname') or "").strip()
        email = (data.get('email') or "").strip().lower()
        role = (data.get('role') or "customer").strip().lower()
        password = data.get('password') or ""

        if not fullname:
            return {'message': 'Full name is required.'}, 400
        if not email:
            return {'message': 'Email is required.'}, 400
        if not password or len(password) < 8:
            return {'message': 'Password must be at least 8 characters long.'}, 400
        if role not in {"customer", "agent"}:
            return {'message': 'Role must be either "customer" or "agent".'}, 400
        if role == "admin":
            return {'message': 'Admin accounts can only be created by the system.'}, 400

        if User.query.filter_by(email=email).first():
            return {'message': 'User already exists'}, 400

        hashed_pw = hash_password(password)
        is_agent = role == "agent"

        new_user = User(
            fullname=fullname,
            email=email,
            password=hashed_pw,
            role=role,
            address=data.get('address'),
            age=data.get('age'),
            gender=data.get('gender'),
            active=not is_agent,
            agent_status="pending" if is_agent else None,
        )
        try:
            db.session.add(new_user)
            db.session.commit()
        except Exception:  # pragma: no cover
            db.session.rollback()
            return {'message': 'Unable to complete registration. Please try again.'}, 500

        if is_agent:
            return {'message': 'Agent registration received. Await administrator approval.'}, 201
        return {'message': 'User registered successfully'}, 201


@auth_namespace.route('/login')
class login(Resource):
    def options(self):  # type: ignore[override]
        return {}, 204

    @auth_namespace.expect(login_model)
    def post(self):
        data = request.json or {}
        email = (data.get('email') or "").strip().lower()
        password = data.get('password') or ""
        if not email or not password:
            return {'message': 'Email and password are required'}, 400

        user = User.query.filter_by(email=email).first()
        if user and verify_password(user.password, password):
            if user.role == "agent":
                if user.agent_status == "pending":
                    return {'message': 'Agent request pending administrator approval.'}, 403
                if user.agent_status == "rejected":
                    return {'message': 'Agent request rejected by administrator. Please contact support.'}, 403
            if not user.active:
                return {'message': 'Account is inactive. Please contact support.'}, 403
            token = create_access_token(
                identity=str(user.id),
                additional_claims={"role": user.role},
                expires_delta=timedelta(hours=24),
            )
            return {'token': token, 'user': _user_payload(user)}, 200
        return {'message': 'Invalid email or password'}, 401


@auth_namespace.route("/logout")
class logout(Resource):
    @jwt_required()
    def post(self):
        return {"message": "User logged out successfully"}, 200