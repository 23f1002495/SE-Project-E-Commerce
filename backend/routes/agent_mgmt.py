from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any, Dict, List

from flask import request
from flask_restx import Namespace, Resource
from flask_jwt_extended import jwt_required

from extensions import db
from decimal import Decimal

from models.order_management import Orders, OrdersProducts, Refunds
from models.product_management import Products
from models.support_management import (
    AgentTickets,
    ChatMessages,
    ChatSessions,
    TicketComments,
    Tickets,
)
from models.user import User
from routes.authroutes import ensure_test_agent
from utils.authutils import hash_password
from utils.timezone_utils import ist_isoformat, ist_now
from utils.rolecheck import require_role
from sqlalchemy import or_
import json

# translate helper to ensure agents always receive English text
try:
    from live_chat.routes import _translate_to_english
except Exception:
    # Fallback: no-op translator if import fails (shouldn't normally happen)
    def _translate_to_english(text: str) -> str:
        return text


agent_namespace = Namespace("agent", description="Agent management APIs")


def _isoformat(value: datetime | None) -> str | None:
    return ist_isoformat(value)


def _normalize_status_value(status: str | None) -> str:
    raw = (status or "").replace("_", " ").replace("-", " ").lower()
    normalized = " ".join(raw.split())
    if normalized == "inprogress":
        return "in progress"
    return normalized


def _map_ticket(ticket: Tickets) -> Dict[str, Any]:
    customer = User.query.get(ticket.user_id)
    assigned_agent = User.query.get(ticket.assigned_agent_id) if ticket.assigned_agent_id else None
    normalized_status = _normalize_status_value(ticket.ticket_status)

    if ticket.assigned_agent_id is None:
        if normalized_status in {"", "pending", "in progress"}:
            normalized_status = "open"
    else:
        if normalized_status in {"", "open"}:
            normalized_status = "pending"

    raw_status = normalized_status or "open"

    comments_payload: List[Dict[str, Any]] = []
    for comment in sorted(ticket.comments, key=lambda c: c.created_at or ist_now()):
        commenter = User.query.get(comment.user_id)
        comments_payload.append(
            {
                "comment_id": comment.cmt_id,
                "user_id": comment.user_id,
                "user_name": commenter.fullname if commenter else None,
                "text": comment.cmt_text,
                "created_at": _isoformat(comment.created_at),
            }
        )

    return {
        "ticket_id": ticket.ticket_id,
        "customer_id": ticket.user_id,
        "customer_name": customer.fullname if customer else None,
        "subject": ticket.subject,
        "title": ticket.ticket_title,
        "description": ticket.ticket_desc,
        "status": raw_status or "open",
        "assigned_agent_id": ticket.assigned_agent_id,
        "assigned_agent_name": assigned_agent.fullname if assigned_agent else None,
        "created_at": _isoformat(ticket.date_created),
        "comments": comments_payload,
    }


@agent_namespace.route("/chats")
class ChatList(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self):
        status = request.args.get("status")
        query = ChatSessions.query
        if status:
            query = query.filter(ChatSessions.status == status.lower())
        sessions: List[ChatSessions] = query.order_by(ChatSessions.start_time.asc()).all()

        chats: List[Dict[str, Any]] = []
        for session in sessions:
            customer = User.query.get(session.user_id)
            ticket = session.ticket
            chats.append(
                {
                    "chat_session_id": session.chat_session_id,
                    "customer_id": session.user_id,
                    "customer_name": customer.fullname if customer else None,
                    "agent_id": session.agent_id,
                    "status": session.status,
                    "ticket_id": session.ticket_id,
                    "ticket_subject": ticket.ticket_title if ticket else None,
                    "ticket_status": ticket.ticket_status if ticket else None,
                    "language": session.language,
                    "started_at": _isoformat(session.start_time),
                    "ended_at": _isoformat(session.end_time),
                }
            )

        return {"count": len(chats), "chats": chats}, 200


@agent_namespace.route("/chats/<int:chat_id>/accept")
class ChatAccept(Resource):
    @jwt_required()
    @require_role('agent')
    def post(self, chat_id: int):
        payload = request.get_json(silent=True) or {}
        agent_id = payload.get("agent_id")
        if not agent_id:
            agent_namespace.abort(400, "agent_id is required.")

        session = ChatSessions.query.get(chat_id)
        if session is None:
            agent_namespace.abort(404, f"Chat session {chat_id} not found.")

        session.agent_id = agent_id
        session.status = "active"
        session.start_time = session.start_time or ist_now()

        ticket = session.ticket
        if ticket and ticket.assigned_agent_id != agent_id:
            ticket.assigned_agent_id = agent_id
            ticket.ticket_status = "in progress"
            db.session.add(ticket)

        agent_ticket = AgentTickets.query.filter_by(agent_id=agent_id).first()
        if agent_ticket is None:
            agent_ticket = AgentTickets(
                agent_id=agent_id,
                user_id=session.user_id,
                ticket_id=session.ticket_id,
                chat_session_id=session.chat_session_id,
                ticket_status="in progress",
                start_time=ist_now(),
            )
            db.session.add(agent_ticket)
        else:
            agent_ticket.user_id = session.user_id
            agent_ticket.ticket_id = session.ticket_id
            agent_ticket.chat_session_id = session.chat_session_id
            agent_ticket.ticket_status = "in progress"
            agent_ticket.start_time = ist_now()

        db.session.add(session)
        db.session.commit()

        customer = User.query.get(session.user_id)
        return {
            "chat_session_id": session.chat_session_id,
            "agent_id": session.agent_id,
            "customer_id": session.user_id,
            "customer_name": customer.fullname if customer else None,
            "status": session.status,
            "ticket_id": session.ticket_id,
            "started_at": _isoformat(session.start_time),
        }, 200


@agent_namespace.route("/chats/<int:chat_id>")
class ChatDetail(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self, chat_id: int):
        session = ChatSessions.query.get(chat_id)
        if session is None:
            agent_namespace.abort(404, f"Chat session {chat_id} not found.")

        customer = User.query.get(session.user_id)
        agent = User.query.get(session.agent_id) if session.agent_id else None
        ticket = session.ticket

        # Ensure agent sees messages in English regardless of session language
        raw_messages = [
            {
                "chat_msg_id": msg.chat_msg_id,
                "sender_user_id": msg.user_id,
                "chat_msg_type": msg.chat_msg_type,
                "text": msg.chat_msg_text,
                "sent_at": _isoformat(msg.chat_started_at),
            }
            for msg in sorted(session.messages, key=lambda m: m.chat_started_at)
        ]

        messages = []
        for m in raw_messages:
            text = m.get("text") or ""
            try:
                # Translate to English for agent display
                text_en = _translate_to_english(text)
            except Exception:
                text_en = text
            newm = dict(m)
            newm["text"] = text_en
            messages.append(newm)

        # Translate ai_summary to English too, if present
        ai_summary_out = session.ai_summary
        if ai_summary_out:
            try:
                # If it's a JSON string, parse and translate fields
                parsed = json.loads(ai_summary_out)
                if isinstance(parsed, dict):
                    for k, v in parsed.items():
                        if isinstance(v, str):
                            try:
                                parsed[k] = _translate_to_english(v)
                            except Exception:
                                pass
                        elif isinstance(v, list):
                            parsed[k] = [(_translate_to_english(x) if isinstance(x, str) else x) for x in v]
                    ai_summary_out = parsed
                else:
                    # Not a dict - translate as plain text
                    ai_summary_out = _translate_to_english(str(ai_summary_out))
            except Exception:
                try:
                    ai_summary_out = _translate_to_english(str(ai_summary_out))
                except Exception:
                    pass

        return {
            "chat_session_id": session.chat_session_id,
            "status": session.status,
            "language": session.language,
            "ai_summary": ai_summary_out,
            "customer": {
                "id": session.user_id,
                "name": customer.fullname if customer else None,
            },
            "agent": {
                "id": session.agent_id,
                "name": agent.fullname if agent else None,
            },
            "ticket": _map_ticket(ticket) if ticket else None,
            "messages": messages,
        }, 200


@agent_namespace.route("/chats/<int:chat_id>/messages")
class ChatMessagesResource(Resource):
    @jwt_required()
    @require_role('agent')
    def post(self, chat_id: int):
        session = ChatSessions.query.get(chat_id)
        if session is None:
            agent_namespace.abort(404, f"Chat session {chat_id} not found.")

        payload = request.get_json(silent=True) or {}
        text = (payload.get("text") or "").strip()
        if not text:
            agent_namespace.abort(400, "text is required.")

        user_id = payload.get("user_id")
        if not user_id:
            agent_namespace.abort(400, "user_id is required.")

        chat_msg_type = payload.get("chat_msg_type") or (
            "agent" if user_id == session.agent_id else "customer"
        )

        message = ChatMessages(
            chat_session_id=session.chat_session_id,
            user_id=user_id,
            chat_msg_text=text,
            chat_msg_type=chat_msg_type,
        )
        db.session.add(message)
        db.session.commit()

        return {
            "chat_msg_id": message.chat_msg_id,
            "chat_session_id": message.chat_session_id,
            "user_id": message.user_id,
            "chat_msg_type": message.chat_msg_type,
            "text": message.chat_msg_text,
            "sent_at": _isoformat(message.chat_started_at),
        }, 201


@agent_namespace.route("/chats/<int:chat_id>/status")
class ChatStatus(Resource):
    @jwt_required()
    @require_role('agent')
    def patch(self, chat_id: int):
        session = ChatSessions.query.get(chat_id)
        if session is None:
            agent_namespace.abort(404, f"Chat session {chat_id} not found.")

        payload = request.get_json(silent=True) or {}

        status = payload.get("status")
        if status:
            session.status = status.lower()
            if session.status in {"closed", "resolved"}:
                session.end_time = ist_now()

        if "ai_summary" in payload:
            session.ai_summary = payload["ai_summary"]
        if "feedback" in payload:
            session.feedback = payload["feedback"]
        if "rating" in payload:
            session.rating = payload["rating"]

        db.session.add(session)
        db.session.commit()

        return {
            "chat_session_id": session.chat_session_id,
            "status": session.status,
            "ended_at": _isoformat(session.end_time),
            "ai_summary": session.ai_summary,
            "feedback": session.feedback,
            "rating": session.rating,
        }, 200


@agent_namespace.route("/dashboard")
class AgentDashboard(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self):
        agent_id = request.args.get("agent_id", type=int)
        if not agent_id:
            agent_namespace.abort(400, "agent_id query parameter is required.")

        search_data = request.args.get("search")
        query = (
            Tickets.query.filter(
                or_(Tickets.assigned_agent_id == agent_id, Tickets.assigned_agent_id.is_(None))
            )
        )
        
        # Apply search filter if provided
        if search_data:
            search_filter = or_(
                Tickets.subject.ilike(f"%{search_data}%"),
                Tickets.description.ilike(f"%{search_data}%")
            )
            query = query.filter(search_filter)
        
        tickets_list = query.order_by(Tickets.date_created.desc()).all()
        ticket_rows = [_map_ticket(ticket) for ticket in tickets_list]

        assigned_statuses: List[str] = []
        for row in ticket_rows:
            if row["assigned_agent_id"] == agent_id:
                normalized = _normalize_status_value(row["status"])
                if normalized == "pending":
                    # Treat pending tickets that are already assigned as in-progress
                    assigned_statuses.append("in progress")
                else:
                    assigned_statuses.append(normalized)

        status_summary = Counter(assigned_statuses)
        open_available = sum(
            1
            for row in ticket_rows
            if row["assigned_agent_id"] is None
            and _normalize_status_value(row["status"]) in {"", "open", "pending"}
        )

        metrics = {
            "total_assigned": sum(status_summary.values()),
            "open_tickets": open_available,
            "pending": status_summary.get("pending", 0),
            "in_progress": status_summary.get("in progress", 0),
            "resolved": status_summary.get("resolved", 0),
            "closed": status_summary.get("closed", 0),
            "active_chats": ChatSessions.query.filter(
                ChatSessions.agent_id == agent_id, ChatSessions.status == "active"
            ).count(),
            "pending_chats": ChatSessions.query.filter(
                ChatSessions.status == "pending"
            ).count(),
        }

        agent_ticket_record = AgentTickets.query.filter_by(agent_id=agent_id).first()
        agent_snapshot = (
            {
                "avg_handle_time": agent_ticket_record.avg_handle_time,
                "avg_rating": agent_ticket_record.avg_rating,
                "queries_solved": agent_ticket_record.no_of_queries_solved,
            }
            if agent_ticket_record
            else None
        )

        return {
            "tickets": ticket_rows,
            "metrics": metrics,
            "agent_snapshot": agent_snapshot,
        }, 200


@agent_namespace.route("/tickets/<int:ticket_id>/accept")
class AgentTicketAccept(Resource):
    @jwt_required()
    @require_role('agent')
    def post(self, ticket_id: int):
        payload = request.get_json(silent=True) or {}
        agent_id = payload.get("agent_id")
        if not agent_id:
            agent_namespace.abort(400, "agent_id is required.")

        ticket = Tickets.query.get(ticket_id)
        if ticket is None:
            agent_namespace.abort(404, f"Ticket {ticket_id} not found.")

        status = (ticket.ticket_status or "").lower()

        if ticket.assigned_agent_id and ticket.assigned_agent_id != agent_id:
            return {
                "message": "Ticket already assigned to another agent.",
                "ticket": _map_ticket(ticket),
            }, 409
        if ticket.assigned_agent_id is None and status not in {"", "open", "pending", "in progress"}:
            return {
                "message": "Ticket cannot be accepted in its current state.",
                "ticket": _map_ticket(ticket),
            }, 409
        if ticket.assigned_agent_id == agent_id and status in {"pending", "in progress"}:
            return {
                "message": "Ticket already accepted.",
                "ticket": _map_ticket(ticket),
            }, 200
        if ticket.assigned_agent_id == agent_id and status in {"closed", "resolved"}:
            agent_namespace.abort(400, "Ticket is already closed.")

        now = ist_now()
        ticket.assigned_agent_id = agent_id
        ticket.ticket_status = "pending"

        agent_ticket = AgentTickets.query.filter_by(ticket_id=ticket_id).first()
        if agent_ticket is None:
            agent_ticket = AgentTickets(
                agent_id=agent_id,
                user_id=ticket.user_id,
                ticket_id=ticket_id,
                ticket_status="pending",
                start_time=now,
            )
            db.session.add(agent_ticket)
        else:
            agent_ticket.agent_id = agent_id
            agent_ticket.ticket_status = "pending"
            agent_ticket.start_time = agent_ticket.start_time or now

        db.session.commit()

        return {"message": "Ticket accepted.", "ticket": _map_ticket(ticket)}, 200


@agent_namespace.route("/tickets/<int:ticket_id>/close")
class AgentTicketClose(Resource):
    @jwt_required()
    @require_role('agent')
    def patch(self, ticket_id: int):
        payload = request.get_json(silent=True) or {}
        agent_id = payload.get("agent_id")
        closing_comment = (payload.get("comment") or "").strip()
        if not agent_id:
            agent_namespace.abort(400, "agent_id is required.")

        ticket = Tickets.query.get(ticket_id)
        if ticket is None:
            agent_namespace.abort(404, f"Ticket {ticket_id} not found.")

        if ticket.assigned_agent_id != agent_id:
            agent_namespace.abort(403, "You are not assigned to this ticket.")

        status = (ticket.ticket_status or "").lower()
        if status in {"closed", "resolved"}:
            return {
                "message": "Ticket already closed.",
                "ticket": _map_ticket(ticket),
            }, 200
        if status in {"", "open"}:
            agent_namespace.abort(400, "Ticket must be accepted before it can be closed.")

        ticket.ticket_status = "closed"
        ticket.assigned_agent_id = agent_id

        if closing_comment:
            comment = TicketComments(
                ticket_id=ticket_id,
                user_id=agent_id,
                cmt_text=closing_comment,
            )
            db.session.add(comment)

        agent_ticket = AgentTickets.query.filter_by(ticket_id=ticket_id, agent_id=agent_id).first()
        if agent_ticket:
            agent_ticket.ticket_status = "closed"
            agent_ticket.end_time = ist_now()
            agent_ticket.no_of_queries_solved = (agent_ticket.no_of_queries_solved or 0) + 1

        db.session.commit()

        ticket = Tickets.query.get(ticket_id)
        return {"message": "Ticket closed.", "ticket": _map_ticket(ticket)}, 200


@agent_namespace.route("/tickets/<int:ticket_id>/comments")
class AgentTicketComments(Resource):
    @jwt_required()
    @require_role('agent')
    def post(self, ticket_id: int):
        payload = request.get_json(silent=True) or {}
        agent_id = payload.get("agent_id")
        comment_text = (payload.get("comment") or "").strip()

        if not agent_id:
            agent_namespace.abort(400, "agent_id is required.")
        if not comment_text:
            agent_namespace.abort(400, "comment text is required.")

        ticket = Tickets.query.get(ticket_id)
        if ticket is None:
            agent_namespace.abort(404, f"Ticket {ticket_id} not found.")

        if ticket.assigned_agent_id and ticket.assigned_agent_id != agent_id:
            agent_namespace.abort(403, "You are not assigned to this ticket.")

        if ticket.assigned_agent_id is None:
            ticket.assigned_agent_id = agent_id
            if not ticket.ticket_status or ticket.ticket_status.lower() in {"", "open"}:
                ticket.ticket_status = "pending"

        comment = TicketComments(
            ticket_id=ticket_id,
            user_id=agent_id,
            cmt_text=comment_text,
        )
        db.session.add(comment)
        db.session.commit()

        ticket = Tickets.query.get(ticket_id)
        return {"message": "Comment added.", "ticket": _map_ticket(ticket)}, 201


@agent_namespace.route("/customers/<int:customer_id>")
class CustomerProfile(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self, customer_id: int):
        customer = User.query.get(customer_id)
        if customer is None:
            agent_namespace.abort(404, f"Customer {customer_id} not found.")

        return {
            "id": customer.id,
            "fullname": customer.fullname,
            "email": customer.email,
            "address": customer.address,
            "age": customer.age,
            "gender": customer.gender,
            "active": customer.active,
            "joined_at": _isoformat(customer.created_at),
        }, 200


@agent_namespace.route("/customers/<int:customer_id>/orders")
class CustomerOrders(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self, customer_id: int):
        customer = User.query.get(customer_id)
        if customer is None:
            agent_namespace.abort(404, f"Customer {customer_id} not found.")

        orders = (
            Orders.query.filter(Orders.user_id == customer_id)
            .order_by(Orders.order_date.desc())
            .all()
        )

        order_payload: List[Dict[str, Any]] = []
        for order in orders:
            # Update status based on delivery date
            order.update_status_based_on_delivery_date()
            
            items: List[Dict[str, Any]] = []
            for item in order.order_products:
                product = Products.query.get(item.product_id)
                # Get refund information for this item
                refund = Refunds.query.filter_by(order_product_id=item.order_product_id).order_by(Refunds.requested_at.desc()).first()
                
                items.append(
                    {
                        "order_product_id": item.order_product_id,
                        "product_id": item.product_id,
                        "product_name": product.product_name if product else None,
                        "product_image": product.images if product else None,
                        "qty": item.qty,
                        "unit_price": float(item.unit_price),
                        "discount": float(item.discount),
                        "total_amount": float(item.total_amount),
                        "line_status": item.line_status,
                        "cancelled_at": _isoformat(item.cancelled_at) if item.cancelled_at else None,
                        "returned_at": _isoformat(item.returned_at) if item.returned_at else None,
                        "refund_status": refund.status if refund else None,
                        "refund_amount": float(refund.refund_amt) if refund else None,
                        "refund_requested_at": _isoformat(refund.requested_at) if refund else None,
                        "refund_date": _isoformat(refund.refunded_at) if refund and refund.refunded_at else None,
                    }
                )

            order_payload.append(
                {
                    "order_id": order.order_id,
                    "status": order.status,
                    "amount": float(order.amount),
                    "order_date": _isoformat(order.order_date),
                    "delivery_date": _isoformat(order.delivery_date) if order.delivery_date else None,
                    "shipping_address": order.shipping_address,
                    "items": items,
                }
            )
        
        # Commit all status updates
        db.session.commit()

        return {"count": len(order_payload), "orders": order_payload}, 200


@agent_namespace.route("/customers/<int:customer_id>/tickets")
class CustomerTickets(Resource):
    @jwt_required()
    @require_role('agent')
    def get(self, customer_id: int):
        customer = User.query.get(customer_id)
        if customer is None:
            agent_namespace.abort(404, f"Customer {customer_id} not found.")

        tickets = (
            Tickets.query.filter(Tickets.user_id == customer_id)
            .order_by(Tickets.date_created.desc())
            .all()
        )

        ticket_payload = [_map_ticket(ticket) for ticket in tickets]
        return {"count": len(ticket_payload), "tickets": ticket_payload}, 200


def _ensure_product(name: str, desc: str, price: Decimal) -> Products:
    product = Products.query.filter_by(product_name=name).first()
    if product:
        return product
    product = Products(
        product_name=name,
        product_desc=desc,
        price=price,
        qty=25,
        stock_status="In Stock",
        images="",
    )
    db.session.add(product)
    db.session.flush()
    return product


def ensure_sample_agent_data() -> None:
    """Seed representative agent data so the UI has content."""
    agent = ensure_test_agent()

    sample_customers = [
        {
            "email": "jane.smith@email.com",
            "fullname": "Jane Smith",
            "address": "123 Lakeview Apartments, Pune",
            "age": 29,
            "gender": "Female",
        },
        {
            "email": "michael.brown@email.com",
            "fullname": "Michael Brown",
            "address": "21, Skyline Towers, Bengaluru",
            "age": 34,
            "gender": "Male",
        },
    ]

    customers: Dict[str, User] = {}
    for data in sample_customers:
        user = User.query.filter_by(email=data["email"]).first()
        if not user:
            user = User(
                fullname=data["fullname"],
                email=data["email"],
                password=hash_password("customer123"),
                role="customer",
                address=data["address"],
                age=data["age"],
                gender=data["gender"],
                active=True,
            )
            db.session.add(user)
            db.session.flush()
        customers[data["email"]] = user

    products = {
        "HP 15 ULTRA 5 LAPTOP": _ensure_product(
            "HP 15 ULTRA 5 LAPTOP",
            "Intel Core Ultra 5, 16GB RAM, 1TB SSD, 5.4GHz clock speed.",
            Decimal("68490.00"),
        ),
        "ASUS VIVOBOOK 15": _ensure_product(
            "ASUS VIVOBOOK 15",
            "13th Gen Intel i5, 16GB RAM, 512GB SSD, 5.0GHz clock speed.",
            Decimal("59990.00"),
        ),
        "DELL INSPIRON 15": _ensure_product(
            "DELL INSPIRON 15",
            "11th Gen Intel i7, 16GB RAM, 1TB SSD, 4.8GHz clock speed.",
            Decimal("72990.00"),
        ),
    }

    if not Orders.query.get(101):
        order = Orders(
            order_id=101,
            user_id=customers["jane.smith@email.com"].id,
            order_date=datetime(2025, 9, 25, 12, 0, 0),
            status="delivered",
            amount=Decimal("68490.00"),
            shipping_address=customers["jane.smith@email.com"].address,
        )
        db.session.add(order)
        db.session.flush()
        db.session.add(
            OrdersProducts(
                order_product_id=1001,
                order_id=order.order_id,
                product_id=products["HP 15 ULTRA 5 LAPTOP"].product_id,
                qty=1,
                unit_price=products["HP 15 ULTRA 5 LAPTOP"].price,
                discount=Decimal("0.00"),
                total_amount=products["HP 15 ULTRA 5 LAPTOP"].price,
            )
        )

    if not Orders.query.get(102):
        order = Orders(
            order_id=102,
            user_id=customers["jane.smith@email.com"].id,
            order_date=datetime(2025, 9, 28, 15, 45, 0),
            status="out for delivery",
            amount=Decimal("59990.00"),
            shipping_address=customers["jane.smith@email.com"].address,
        )
        db.session.add(order)
        db.session.flush()
        db.session.add(
            OrdersProducts(
                order_product_id=1002,
                order_id=order.order_id,
                product_id=products["ASUS VIVOBOOK 15"].product_id,
                qty=1,
                unit_price=products["ASUS VIVOBOOK 15"].price,
                discount=Decimal("0.00"),
                total_amount=products["ASUS VIVOBOOK 15"].price,
            )
        )

    if not Orders.query.get(103):
        order = Orders(
            order_id=103,
            user_id=customers["michael.brown@email.com"].id,
            order_date=datetime(2025, 10, 1, 11, 30, 0),
            status="cancelled",
            amount=Decimal("72990.00"),
            shipping_address=customers["michael.brown@email.com"].address,
        )
        db.session.add(order)
        db.session.flush()
        db.session.add(
            OrdersProducts(
                order_product_id=1003,
                order_id=order.order_id,
                product_id=products["DELL INSPIRON 15"].product_id,
                qty=1,
                unit_price=products["DELL INSPIRON 15"].price,
                discount=Decimal("0.00"),
                total_amount=products["DELL INSPIRON 15"].price,
            )
        )

    db.session.flush()

    ticket = Tickets.query.filter_by(ticket_title="Refund Inquiry").first()
    if not ticket:
        ticket = Tickets(
            ticket_id=201,
            user_id=customers["jane.smith@email.com"].id,
            subject="Refund Inquiry",
            ticket_title="Refund Inquiry",
            ticket_desc="Customer wants an update on refund timeline.",
            ticket_status="pending",
            assigned_agent_id=agent.id,
            date_created=datetime(2025, 10, 1, 9, 30, 0),
        )
        db.session.add(ticket)

    ticket2 = Tickets.query.filter_by(ticket_title="Payment Failure").first()
    if not ticket2:
        ticket2 = Tickets(
            ticket_id=202,
            user_id=customers["michael.brown@email.com"].id,
            subject="Payment Failure",
            ticket_title="Payment Failure",
            ticket_desc="Customer reports transaction failure during checkout.",
            ticket_status="in progress",
            assigned_agent_id=agent.id,
            date_created=datetime(2025, 10, 2, 14, 20, 0),
        )
        db.session.add(ticket2)

    db.session.flush()

    chat = ChatSessions.query.get(101)
    if not chat:
        chat = ChatSessions(
            chat_session_id=101,
            user_id=customers["jane.smith@email.com"].id,
            agent_id=agent.id,
            ticket_id=ticket.ticket_id,
            status="active",
            ai_summary="Provided refund timeline; pending customer confirmation.",
            language="English",
            start_time=datetime(2025, 10, 1, 10, 0, 0),
        )
        db.session.add(chat)
        db.session.flush()
        db.session.add(
            ChatMessages(
                chat_session_id=chat.chat_session_id,
                user_id=customers["jane.smith@email.com"].id,
                chat_msg_text="Hi, I haven't received my refund yet.",
                chat_msg_type="customer",
                chat_started_at=datetime(2025, 10, 1, 10, 1, 0),
            )
        )
        db.session.add(
            ChatMessages(
                chat_session_id=chat.chat_session_id,
                user_id=agent.id,
                chat_msg_text="Thanks for reaching out. Refunds typically clear within 2-3 business days.",
                chat_msg_type="agent",
                chat_started_at=datetime(2025, 10, 1, 10, 2, 0),
            )
        )

    chat2 = ChatSessions.query.get(102)
    if not chat2:
        chat2 = ChatSessions(
            chat_session_id=102,
            user_id=customers["michael.brown@email.com"].id,
            agent_id=agent.id,
            ticket_id=ticket2.ticket_id,
            status="pending",
            language="English",
            start_time=datetime(2025, 10, 2, 15, 0, 0),
        )
        db.session.add(chat2)
        db.session.flush()

    if not AgentTickets.query.filter_by(agent_id=agent.id, ticket_id=ticket.ticket_id).first():
        db.session.add(
            AgentTickets(
                agent_id=agent.id,
                user_id=customers["jane.smith@email.com"].id,
                ticket_id=ticket.ticket_id,
                chat_session_id=chat.chat_session_id,
                ticket_status="in progress",
                start_time=datetime(2025, 10, 1, 10, 0, 0),
                avg_handle_time=12,
                avg_rating=4.6,
                no_of_queries_solved=3,
            )
        )

    db.session.commit()

