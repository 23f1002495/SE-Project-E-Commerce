from flask_restx import Namespace, Resource, fields
from flask import request
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.user import User
from extensions import db
from utils.timezone_utils import ist_isoformat
from utils.rolecheck import require_role

profile_namespace=Namespace("",description="Profile API's")

profile_model=profile_namespace.model("Profile_Update_Req",{
    "fullname":fields.String(required=False),
    "address":fields.String(required=False),
    "age":fields.Integer(required=False),
    "gender":fields.String(required=False)
})


profile_swag_model=profile_namespace.model("User",{
    "id":fields.Integer(),
    "email":fields.String(),
    "fullname":fields.String(),
    "address":fields.String(),
    "role":fields.String(),
    "age":fields.Integer(),
    "gender":fields.String(),
    "created_at":fields.DateTime()
})


@profile_namespace.route("/profile")
class customer_profile(Resource):
    @jwt_required()
    @require_role('customer')
    def get(self):
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        if not user:
            return {"message": "User not found"}, 404
        
        return {
            "id": user.id,
            "email": user.email,
            "fullname": user.fullname,
            "address": user.address,
            "role": user.role,
            "age": user.age,
            "gender": user.gender,
            "created_at": ist_isoformat(user.created_at),
            "active": user.active
        }, 200


    @jwt_required()
    @require_role('customer')
    @profile_namespace.expect(profile_model)
    def put(self):
        user_id = int(get_jwt_identity())
        data = request.json or {}
        user = User.query.get(user_id)
        if not user:
            return {"message": "User not found"}, 404
        
        if "fullname" in data and data["fullname"]:
            user.fullname = data["fullname"]
        if "address" in data:
            user.address = data.get("address", "")
        if "age" in data and data["age"] is not None:
            age = int(data["age"])
            if age > 0 and age <= 120:
                user.age = age
        if "gender" in data and data["gender"]:
            gender = data["gender"].strip()
            if gender in ["Male", "Female", "Other"]:
                user.gender = gender
        
        db.session.commit()
        return {"message": "User Profile updated successfully"}, 200