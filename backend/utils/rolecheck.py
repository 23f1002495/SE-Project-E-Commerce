"""Role-based access control utilities for protected endpoints."""

from functools import wraps
from flask_jwt_extended import get_jwt
from flask_restx import abort
from models.user import User


def require_role(*allowed_roles):
    """Decorator to enforce role-based access control.
    
    Usage:
        @require_role('customer')
        def get(self):
            ...
        
        @require_role('agent', 'admin')
        def post(self):
            ...
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            claims = get_jwt()
            user_id = claims.get('sub')  # JWT identity is stored as 'sub'
            
            if not user_id:
                abort(401, 'Unauthorized: Missing user identity')
            
            try:
                user = User.query.get(int(user_id))
            except (ValueError, TypeError):
                abort(401, 'Unauthorized: Invalid user identity')
            
            if not user:
                abort(401, 'Unauthorized: User not found')
            
            user_role = (user.role or '').lower()
            allowed_roles_lower = [r.lower() for r in allowed_roles]
            
            if user_role not in allowed_roles_lower:
                abort(403, f'Forbidden: This endpoint requires one of {allowed_roles}. Your role is {user.role}.')
            
            return fn(*args, **kwargs)
        return wrapper
    return decorator
