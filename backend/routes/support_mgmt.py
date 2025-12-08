from flask_restx import Namespace, Resource, fields
from flask import request
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.support_management import Tickets, TicketComments
from extensions import db
from utils.timezone_utils import ist_isoformat
from utils.rolecheck import require_role

ticket_namespace=Namespace("tickets",description="Ticket Management API's")

create_ticket_model=ticket_namespace.model("Create_Ticket",{
    "subject":fields.String(required=True),
    "ticket_msg":fields.String(required=True),
})

ticket_model=ticket_namespace.model("Ticket_Details",{
    "ticket_id":fields.Integer(),
    "subject":fields.String(),
    "ticket_desc":fields.String(),
    "ticket_status":fields.String(),
    "date_created":fields.DateTime(),
})

@ticket_namespace.route("")
class ticket_create(Resource):
    @jwt_required()
    @require_role('customer')
    @ticket_namespace.marshal_list_with(ticket_model)
    def get(self):
        user_id=int(get_jwt_identity())
        search_data = request.args.get("search")
        query = Tickets.query.filter_by(user_id=user_id)
        if search_data:
            query = query.filter(
                Tickets.subject.ilike(f"%{search_data}%")
            )
        tickets = query.order_by(Tickets.date_created.desc()).all()
        return tickets, 200
    

    @jwt_required()
    @require_role('customer')
    @ticket_namespace.expect(create_ticket_model)
    def post(self):
        data = request.json or {}
        subject = (data.get("subject") or "").strip()
        message = (data.get("ticket_msg") or "").strip()

        if not subject:
            return {"message": "Subject is required."}, 400
        if not message:
            return {"message": "Ticket message is required."}, 400

        user_id = int(get_jwt_identity())
        ticket = Tickets(
            user_id=user_id,
            subject=subject,
            ticket_title=subject,
            ticket_desc=message,
            ticket_status="open",
            assigned_agent_id=None,
        )

        db.session.add(ticket)
        db.session.commit()

        return {
            "message": "Ticket successfully created. An agent will review and accept it shortly.",
            "ticket_id": ticket.ticket_id,
        }, 201


@ticket_namespace.route("/<int:ticket_id>")
class ticket_details_cmts(Resource):
    @jwt_required()
    @require_role('customer')
    def get(self, ticket_id):
        user_id = int(get_jwt_identity())
        ticket = Tickets.query.get(ticket_id)
        if ticket is None or ticket.user_id != user_id:
            return {"message": "Ticket not found"}, 404

        ticket_details_cmts = {
            "ticket_id": ticket.ticket_id,
            "subject": ticket.subject,
            "ticket_desc": ticket.ticket_desc,
            "description": ticket.ticket_desc,
            "ticket_status": ticket.ticket_status,
            "date_created": ist_isoformat(ticket.date_created),
            "comments": [{
                "cmt_id": cmt.cmt_id,
                "message": cmt.cmt_text,
                "created_at": ist_isoformat(cmt.created_at),
            } for cmt in ticket.comments
            ]
        }
        return ticket_details_cmts, 200
    

@ticket_namespace.route("/<int:ticket_id>/comments")
class add_cmt(Resource):
    @jwt_required()
    @require_role('customer')
    def post(self, ticket_id):
        data = request.json or {}
        user_id = int(get_jwt_identity())
        ticket = Tickets.query.get(ticket_id)
        if ticket is None or ticket.user_id != user_id:
            return {"message": "Ticket not found."}, 404

        status = (ticket.ticket_status or "").strip().lower()
        if status in {"closed", "resolved"}:
            return {"message": "Ticket is closed. Comments are read-only."}, 400

        message = (data.get("ticket_msg") or "").strip()
        if not message:
            return {"message": "message field is required"}, 400

        cmt = TicketComments(ticket_id=ticket_id, user_id=user_id, cmt_text=message)
        db.session.add(cmt)
        db.session.commit()
        return {"message": "Comment added successfully"}, 201