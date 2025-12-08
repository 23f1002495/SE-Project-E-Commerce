import os
from dotenv import load_dotenv
from flask import Flask
from flask_cors import CORS
from flask_restx import Api
from flask_jwt_extended import JWTManager
from sqlalchemy import text

from extensions import db

load_dotenv()

app = Flask(__name__)

CORS(
    app,
    resources={
        r"/api/*": {
            "origins": [
                "http://localhost:8000",
                "http://127.0.0.1:8000",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
            ],
            "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"],
            "expose_headers": ["Content-Type", "Authorization"],
        }
    },
    supports_credentials=False,
)

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret")

db.init_app(app)
jwt = JWTManager(app)

api = Api(
    app,
    version='1.0',
    title='Customer Support System API',
    description='Swagger API documentation for all project modules',
    doc='/swagger'
)

from routes.authroutes import auth_namespace, ensure_admin_user
from routes.profile_mgmt import profile_namespace
from routes.products_mgmt import product_namespace
from routes.orders_mgmt import order_namespace
from routes.support_mgmt import ticket_namespace
from routes.agent_mgmt import agent_namespace
from routes.admin_mgmt import admin_namespace
from routes.cart_mgmt import cart_namespace
try:
    from live_chat.routes import live_chat_bp
except Exception as exc:  # pragma: no cover - optional feature
    live_chat_bp = None
    app.logger.warning(f"Live chat blueprint not loaded: {exc}")

try:
    from product_chat import product_chat_bp
except Exception as exc:  # pragma: no cover - optional feature
    product_chat_bp = None
    app.logger.warning(f"Product chat blueprint not loaded: {exc}")

try:
    from policy_chat import policy_chat_bp
    # Initialize policy service to create vector DB if it doesn't exist
    try:
        from policy_chat.service import get_policy_service
        # This will automatically create the FAISS vector database if it doesn't exist
        with app.app_context():
            try:
                _ = get_policy_service()
                app.logger.info("Policy chat service initialized - vector database ready")
            except Exception as init_exc:
                app.logger.warning(f"Policy chat service initialization delayed: {init_exc}")
    except ImportError:
        app.logger.warning("Policy chat service dependencies not available")
except Exception as exc:  # pragma: no cover - optional feature
    policy_chat_bp = None
    app.logger.warning(f"Policy chat blueprint not loaded: {exc}")

api.add_namespace(auth_namespace, path="/api/auth")
api.add_namespace(profile_namespace, path="/api/auth")
api.add_namespace(product_namespace, path="/api/products")
api.add_namespace(order_namespace, path="/api/orders")
api.add_namespace(ticket_namespace, path="/api/tickets")
api.add_namespace(agent_namespace, path="/api/agent")
api.add_namespace(admin_namespace, path="/api/admin")
api.add_namespace(cart_namespace, path="/api/customer/cart")
if live_chat_bp is not None:
    app.register_blueprint(live_chat_bp)
if product_chat_bp is not None:
    app.register_blueprint(product_chat_bp)
if policy_chat_bp is not None:
    app.register_blueprint(policy_chat_bp)


def _run_schema_migrations():
    with app.app_context():
        conn = db.engine.connect()
        try:
            pragma = conn.execute(text("PRAGMA table_info('orders_products')"))
            columns = {row[1] for row in pragma}

            if 'line_status' not in columns:
                conn.execute(text("ALTER TABLE orders_products ADD COLUMN line_status VARCHAR(20) DEFAULT 'pending'"))
            if 'cancelled_at' not in columns:
                conn.execute(text("ALTER TABLE orders_products ADD COLUMN cancelled_at DATETIME"))
            if 'returned_at' not in columns:
                conn.execute(text("ALTER TABLE orders_products ADD COLUMN returned_at DATETIME"))

            conn.execute(text("UPDATE orders_products SET line_status = 'pending' WHERE line_status IS NULL OR line_status = ''"))

            refunds_info = conn.execute(text("PRAGMA table_info('refunds')"))
            refund_columns = {row[1] for row in refunds_info}
            if 'order_product_id' not in refund_columns:
                conn.execute(text("ALTER TABLE refunds ADD COLUMN order_product_id INTEGER"))

            orders_info = conn.execute(text("PRAGMA table_info('orders')"))
            order_columns = {row[1] for row in orders_info}
            if 'delivery_date' not in order_columns:
                conn.execute(text("ALTER TABLE orders ADD COLUMN delivery_date DATETIME"))
            conn.execute(
                text(
                    "UPDATE orders "
                    "SET delivery_date = datetime(order_date, '+3 days') "
                    "WHERE delivery_date IS NULL AND order_date IS NOT NULL"
                )
            )

            chat_info = conn.execute(text("PRAGMA table_info('chat_sessions')"))
            chat_columns = {row[1] for row in chat_info}
            if 'session_uuid' not in chat_columns:
                conn.execute(text("ALTER TABLE chat_sessions ADD COLUMN session_uuid VARCHAR(64)"))
                conn.execute(
                    text(
                        "UPDATE chat_sessions "
                        "SET session_uuid = lower(hex(randomblob(16))) "
                        "WHERE session_uuid IS NULL OR session_uuid = ''"
                    )
                )
                if 'transferred_at' not in chat_columns:
                    conn.execute(text("ALTER TABLE chat_sessions ADD COLUMN transferred_at DATETIME"))
                if 'accepted_at' not in chat_columns:
                    conn.execute(text("ALTER TABLE chat_sessions ADD COLUMN accepted_at DATETIME"))

            conn.commit()
        finally:
            conn.close()


def initialize_defaults():
    # Ensure model metadata is registered before creating tables
    from models import user, product_management, order_management, support_management, cart_model  # noqa: F401

    db.create_all()
    _run_schema_migrations()
    ensure_admin_user()


with app.app_context():
    initialize_defaults()


@app.route('/')
def home():
    return {"message": "Backend working with Swagger setup"}


if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("PORT", 5050)))
