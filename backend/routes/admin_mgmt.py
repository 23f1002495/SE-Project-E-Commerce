def _validate_product_payload(data: dict) -> dict:
    try:
        price = float(data["price"])
    except (KeyError, TypeError, ValueError):
        admin_namespace.abort(400, "A valid numeric price is required.")
    try:
        qty = int(data["qty"])
    except (KeyError, TypeError, ValueError):
        admin_namespace.abort(400, "Quantity must be a whole number.")

    if price <= 0:
        admin_namespace.abort(400, "Price must be greater than zero.")
    if qty <= 0:
        admin_namespace.abort(400, "Quantity must be greater than zero.")
    return {"price": price, "qty": qty}

from datetime import datetime, timedelta

from flask import request
from flask_restx import Namespace, Resource, fields
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from sqlalchemy import func

from extensions import db
from models.product_management import Products, Specifications
from models.user import User
from models.support_management import ChatSessions, AgentTickets
from utils.rolecheck import require_role
from utils.timezone_utils import ist_now, ensure_ist_aware

admin_namespace = Namespace("admin", description="Admin Management APIs")

spec_model = admin_namespace.model(
    "Specification",
    {
        "spec_id": fields.Integer(readOnly=True),
        "spec_title": fields.String(required=True),
        "spec_desc": fields.String(required=True),
    },
)

product_model = admin_namespace.model(
    "Product",
    {
        "product_id": fields.Integer(readOnly=True),
        "product_name": fields.String(required=True),
        "product_desc": fields.String(required=True),
        "price": fields.Float(required=True),
        "qty": fields.Integer(required=True),
        "stock_status": fields.String,
        "images": fields.String,
        "specifications": fields.List(fields.Nested(spec_model)),
    },
)

product_create_model = admin_namespace.model(
    "ProductCreate",
    {
        "product_name": fields.String(required=True),
        "product_desc": fields.String(required=True),
        "price": fields.Float(required=True),
        "qty": fields.Integer(required=True),
        "images": fields.String,
    },
)

agent_model = admin_namespace.model(
    "Agent",
    {
        "id": fields.Integer(readOnly=True),
        "fullname": fields.String,
        "email": fields.String,
        "active": fields.Boolean,
        "agent_status": fields.String,
    },
)


def _require_admin():
    claims = get_jwt()
    if claims.get("role") != "admin":
        admin_namespace.abort(403, "Administrator privileges required.")
    try:
        return int(get_jwt_identity())
    except (TypeError, ValueError):
        admin_namespace.abort(403, "Invalid administrator identity.")


def _product_payload(product: Products) -> dict:
    return {
        "product_id": product.product_id,
        "product_name": product.product_name,
        "product_desc": product.product_desc,
        "price": float(product.price),
        "qty": product.qty,
        "stock_status": product.stock_status,
        "images": product.images,
        "specifications": [
            {
                "spec_id": spec.spec_id,
                "spec_title": spec.spec_title,
                "spec_desc": spec.spec_desc,
            }
            for spec in product.specifications
        ],
    }


@admin_namespace.route("/summary")
class AdminSummary(Resource):
    @jwt_required()
    @require_role('admin')
    def get(self):
        now = ist_now()
        seven_days_ago = now - timedelta(days=6)

        # Chat metrics
        answered_chats = (
            db.session.query(func.count(ChatSessions.chat_session_id))
            .filter(func.lower(ChatSessions.status) != "pending")
            .scalar()
        ) or 0
        pending_chats = (
            db.session.query(func.count(ChatSessions.chat_session_id))
            .filter(func.lower(ChatSessions.status) == "transferred")
            .scalar()
        ) or 0

        # Average waiting time (transfer -> agent acceptance)
        waiting_intervals = []
        waiting_rows = (
            db.session.query(ChatSessions.transferred_at, ChatSessions.accepted_at)
            .filter(ChatSessions.transferred_at.isnot(None), ChatSessions.accepted_at.isnot(None))
            .all()
        )
        for transferred_at, accepted_at in waiting_rows:
            if transferred_at and accepted_at:
                transferred_aware = ensure_ist_aware(transferred_at)
                accepted_aware = ensure_ist_aware(accepted_at)
                if accepted_aware >= transferred_aware:
                    waiting_intervals.append((accepted_aware - transferred_aware).total_seconds())
        avg_waiting_time = int(sum(waiting_intervals) / len(waiting_intervals)) if waiting_intervals else 0

        # Average handling time (chat duration or agent ticket fallback)
        handling_intervals = []
        duration_rows = (
            db.session.query(ChatSessions.start_time, ChatSessions.end_time)
            .filter(ChatSessions.start_time.isnot(None), ChatSessions.end_time.isnot(None))
            .all()
        )
        for start_time, end_time in duration_rows:
            if start_time and end_time:
                start_aware = ensure_ist_aware(start_time)
                end_aware = ensure_ist_aware(end_time)
                if end_aware > start_aware:
                    handling_intervals.append((end_aware - start_aware).total_seconds())
        if handling_intervals:
            avg_handling_time = int(sum(handling_intervals) / len(handling_intervals))
        else:
            fallback_values = [ticket.avg_handle_time for ticket in AgentTickets.query.filter(AgentTickets.avg_handle_time.isnot(None)).all()]
            avg_handling_time = int(sum(fallback_values) / len(fallback_values)) if fallback_values else 0

        # Weekly chat volume (Mon-Sun)
        week_counts = {idx: 0 for idx in range(7)}
        weekly_sessions = (
            ChatSessions.query.filter(ChatSessions.start_time >= seven_days_ago).all()
        )
        for session in weekly_sessions:
            if session.start_time:
                day_idx = session.start_time.weekday()
                week_counts[day_idx] = week_counts.get(day_idx, 0) + 1
        weekly_volume = [week_counts.get(idx, 0) for idx in range(7)]

        # Satisfaction metrics from chat ratings (1-5)
        rating_rows = (
            db.session.query(ChatSessions.rating)
            .filter(ChatSessions.rating.isnot(None))
            .all()
        )
        ratings = [float(row[0]) for row in rating_rows if row[0] is not None]
        satisfaction_score = int(round((sum(ratings) / len(ratings)) / 5 * 100)) if ratings else 0
        total_ratings = len(ratings)

        bucket_template = {star: 0 for star in range(1, 6)}
        for rating in ratings:
            bucket = min(5, max(1, int(round(rating))))
            bucket_template[bucket] += 1
        rating_buckets = [
            {"star": star, "count": bucket_template.get(star, 0)}
            for star in range(5, 0, -1)
        ]

        review_rows = (
            db.session.query(ChatSessions.feedback, ChatSessions.rating, User.fullname, ChatSessions.start_time)
            .join(User, User.id == ChatSessions.user_id)
            .filter(ChatSessions.feedback.isnot(None), ChatSessions.feedback != "")
            .order_by(ChatSessions.start_time.desc())
            .limit(4)
            .all()
        )
        top_reviews = [
            {
                "user": fullname or "Customer",
                "rating": float(rating) if rating is not None else 0,
                "text": feedback,
            }
            for feedback, rating, fullname, _ in review_rows
        ]

        return {
            "metrics": {
                "answered_chats": answered_chats,
                "pending_chats": pending_chats,
                "avg_waiting_time_seconds": avg_waiting_time,
                "avg_handling_time_seconds": avg_handling_time,
            },
            "charts": {
                "weekly_chat_volume": weekly_volume,
            },
            "satisfaction": {
                "score": satisfaction_score,
                "total_ratings": total_ratings,
            },
            "feedback": {
                "rating_buckets": rating_buckets,
                "top_reviews": top_reviews,
            },
        }, 200


@admin_namespace.route("/products")
class ProductList(Resource):
    @jwt_required()
    @require_role('admin')
    @admin_namespace.marshal_list_with(product_model)
    def get(self):
        search_data = request.args.get("search")
        query = Products.query
        if search_data:
            query = query.filter(Products.product_name.ilike(f"%{search_data}%"))
        return query.order_by(Products.product_name.asc()).all()

    @jwt_required()
    @require_role('admin')
    @admin_namespace.expect(product_create_model, validate=True)
    @admin_namespace.marshal_with(product_model, code=201)
    def post(self):
        data = request.json or {}
        validated = _validate_product_payload(data)
        product = Products(
            product_name=data["product_name"],
            product_desc=data["product_desc"],
            price=validated["price"],
            qty=validated["qty"],
            stock_status=data.get("stock_status", "In Stock"),
            images=data.get("images"),
        )
        product.update_stock(validated["qty"], commit=False)
        db.session.add(product)
        db.session.commit()
        return _product_payload(product), 201


@admin_namespace.route("/products/<int:product_id>")
class ProductDetail(Resource):
    @jwt_required()
    @require_role('admin')
    @admin_namespace.marshal_with(product_model)
    def get(self, product_id: int):
        product = Products.query.get_or_404(product_id, description="Product not found.")
        return _product_payload(product)

    @jwt_required()
    @require_role('admin')
    @admin_namespace.expect(product_create_model, validate=True)
    @admin_namespace.marshal_with(product_model)
    def put(self, product_id: int):
        product = Products.query.get_or_404(product_id, description="Product not found.")
        data = request.json or {}
        validated = _validate_product_payload(data)
        product.product_name = data["product_name"]
        product.product_desc = data["product_desc"]
        product.price = validated["price"]
        product.update_stock(validated["qty"], commit=False)
        product.stock_status = data.get("stock_status", product.stock_status)
        product.images = data.get("images", product.images)
        db.session.commit()
        return _product_payload(product)

    @jwt_required()
    @require_role('admin')
    def delete(self, product_id: int):
        product = Products.query.get_or_404(product_id, description="Product not found.")
        db.session.delete(product)
        db.session.commit()
        return {"message": "Product deleted."}, 200


@admin_namespace.route("/products/<int:product_id>/specifications")
class ProductSpecifications(Resource):
    spec_list_model = admin_namespace.model(
        "SpecificationList",
        {
            "specifications": fields.List(fields.Nested(spec_model)),
        },
    )

    @jwt_required()
    @require_role('admin')
    @admin_namespace.expect(spec_list_model, validate=True)
    def put(self, product_id: int):
        product = Products.query.get_or_404(product_id, description="Product not found.")
        product.specifications.clear()
        data = request.json or {}
        for spec in data.get("specifications", []):
            new_spec = Specifications(
                product_id=product.product_id,
                spec_title=spec["spec_title"],
                spec_desc=spec["spec_desc"],
            )
            db.session.add(new_spec)
        db.session.commit()
        return {"message": "Specifications updated."}, 200


@admin_namespace.route("/agents/pending")
class PendingAgents(Resource):
    @jwt_required()
    @require_role('admin')
    @admin_namespace.marshal_list_with(agent_model)
    def get(self):
        pending = (
            User.query.filter(
                User.role == "agent",
                User.agent_status == "pending",
            )
            .order_by(User.created_at.asc())
            .all()
        )
        return pending


@admin_namespace.route("/agents/<int:user_id>/approve")
class ApproveAgent(Resource):
    @jwt_required()
    @require_role('admin')
    def post(self, user_id: int):
        agent = User.query.filter_by(id=user_id, role="agent").first()
        if not agent:
            admin_namespace.abort(404, "Agent not found.")
        if agent.active and agent.agent_status == "approved":
            return {"message": "Agent already approved."}, 200
        agent.active = True
        agent.agent_status = "approved"
        db.session.commit()
        return {"message": "Agent approved successfully."}, 200


@admin_namespace.route("/agents/<int:user_id>/reject")
class RejectAgent(Resource):
    @jwt_required()
    @require_role('admin')
    def post(self, user_id: int):
        agent = User.query.filter_by(id=user_id, role="agent").first()
        if not agent:
            admin_namespace.abort(404, "Agent not found.")
        agent.active = False
        agent.agent_status = "rejected"
        db.session.commit()
        return {"message": "Agent rejected and marked as inactive."}, 200