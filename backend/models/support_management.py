from extensions import db
from datetime import datetime
import uuid
from utils.timezone_utils import ist_now

def _ist_now_naive():
    """Return current IST datetime (with both date and time) as naive datetime for database defaults."""
    dt = ist_now()
    # Ensure we have both date and time components
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond)

class Tickets(db.Model):
    __tablename__ = "tickets"
    
    ticket_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    ticket_title = db.Column(db.String(100), nullable=False)
    ticket_desc = db.Column(db.String(300), nullable=False)
    date_created = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    ticket_status = db.Column(db.String(20), default='open', nullable=False)
    assigned_agent_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    # Relationships
    comments = db.relationship('TicketComments', backref='ticket', lazy=True, cascade='all, delete-orphan')
    chat_sessions = db.relationship('ChatSessions', backref='ticket', lazy=True)
    agent_tickets = db.relationship('AgentTickets', backref='ticket', lazy=True)
    
    def create_ticket(self):
        """Create a new ticket"""
        db.session.add(self)
        db.session.commit()
        return self
    
    def update_ticket(self, **kwargs):
        """Update ticket fields"""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        db.session.commit()
        return self
    
    def close_ticket(self):
        """Close the ticket"""
        self.ticket_status = 'closed'
        db.session.commit()
        return self
    
    def assign_agent(self, agent_id):
        """Assign an agent to the ticket"""
        self.assigned_agent_id = agent_id
        db.session.commit()
        return self


class TicketComments(db.Model):
    __tablename__ = "ticket_comments"
    
    cmt_id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.ticket_id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    cmt_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    last_update = db.Column(db.DateTime, default=_ist_now_naive, onupdate=_ist_now_naive, nullable=False)


class ChatSessions(db.Model):
    __tablename__ = "chat_sessions"
    
    chat_session_id = db.Column(db.Integer, primary_key=True)
    session_uuid = db.Column(db.String(64), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    agent_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.ticket_id'), nullable=True)
    conv_chat = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending', nullable=False)
    ai_summary = db.Column(db.Text, nullable=True)
    language = db.Column(db.String(50), nullable=True)
    start_time = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    end_time = db.Column(db.DateTime, nullable=True)
    transferred_at = db.Column(db.DateTime, nullable=True)
    accepted_at = db.Column(db.DateTime, nullable=True)
    feedback = db.Column(db.Text, nullable=True)
    rating = db.Column(db.Float, nullable=True)
    
    # Relationships
    messages = db.relationship('ChatMessages', backref='chat_session', lazy=True, cascade='all, delete-orphan')
    agent_tickets = db.relationship('AgentTickets', backref='chat_session', lazy=True)


class ChatMessages(db.Model):
    __tablename__ = "chat_messages"
    
    chat_msg_id = db.Column(db.Integer, primary_key=True)
    chat_session_id = db.Column(db.Integer, db.ForeignKey('chat_sessions.chat_session_id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    chat_msg_text = db.Column(db.Text, nullable=False)
    chat_msg_type = db.Column(db.String(100), nullable=False)  # 'user', 'agent', 'system'
    chat_started_at = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)


class AgentTickets(db.Model):
    __tablename__ = "agent_tickets"
    id=db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.ticket_id'), nullable=True)
    chat_session_id = db.Column(db.Integer, db.ForeignKey('chat_sessions.chat_session_id'), nullable=True)
    ticket_status = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    end_time = db.Column(db.DateTime, nullable=True)
    avg_handle_time = db.Column(db.Integer, nullable=True)
    avg_rating = db.Column(db.Float, nullable=True)
    no_of_queries_solved = db.Column(db.Integer, default=0, nullable=False)
    
    def resolve_ticket(self, ticket_id):
        """Resolve a ticket"""
        if self.ticket_id == ticket_id:
            self.ticket_status = 'resolved'
            self.end_time = ist_now()
            db.session.commit()
        return self
    
    def update_avg_rating(self):
        """Update average rating for the agent"""
        
        db.session.commit()
        return self
    
    def handle_chat(self, conv_chat):
        """Handle a chat conversation"""
        if self.chat_session_id:
            chat_session = ChatSessions.query.get(self.chat_session_id)
            if chat_session:
                chat_session.conv_chat = conv_chat
                db.session.commit()
        return self
    
    def update_availability(self, status):
        """Update agent availability status"""

        db.session.commit()
        return self
    
    def view_assigned_tickets(self):
        """View all tickets assigned to this agent"""
        return Tickets.query.filter_by(assigned_agent_id=self.agent_id).all()
    
    def accept_ticket(self, ticket_id):
        """Accept a ticket assignment"""
        ticket = Tickets.query.get(ticket_id)
        if ticket:
            ticket.ticket_status = 'in progress'
            self.ticket_id = ticket_id
            self.start_time = ist_now()
            db.session.commit()
        return self
    
    def close_ticket(self, ticket_id):
        """Close a ticket"""
        ticket = Tickets.query.get(ticket_id)
        if ticket:
            ticket.ticket_status = 'closed'
            self.end_time = ist_now()
            self.no_of_queries_solved += 1
            db.session.commit()
        return self

