"""Policy chat blueprint package.

This module exports the policy_chat_bp blueprint.
The service automatically creates the FAISS vector database on first import if it doesn't exist.
"""

from flask import Blueprint, jsonify

try:
    from .routes import policy_chat_bp  # type: ignore
    # Import service to trigger vector DB creation if it doesn't exist
    try:
        from .service import get_policy_service
        # This will create the vector DB if it doesn't exist
        _ = get_policy_service()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(f"Could not initialize policy service (vector DB creation may be delayed): {exc}")
except Exception as exc:  # pragma: no cover - make import safe
    # Provide a lightweight fallback blueprint
    from flask import request
    from pathlib import Path
    
    bp = Blueprint("policy_chat", __name__, url_prefix="/api/policy-chat")
    base_dir = Path(__file__).resolve().parent
    vector_dir = base_dir / ".vector_store"
    chunks_file = vector_dir / "chunks.json"
    
    try:
        if chunks_file.exists():
            with open(chunks_file, "r", encoding="utf-8") as fh:
                _chunks = [c for c in __import__("json").load(fh)]
        else:
            _chunks = []
    except Exception:
        _chunks = []
    
    @bp.before_request
    def handle_options():
        """Handle CORS preflight OPTIONS requests."""
        if request.method == "OPTIONS":
            response = jsonify({})
            response.status_code = 200
            response.headers.add("Access-Control-Allow-Origin", "*")
            response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
            response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
            response.headers.add("Access-Control-Max-Age", "3600")
            return response
    
    @bp.route("/query", methods=["POST", "OPTIONS"])
    def _policy_fallback_query():
        """Fallback query handler when dependencies are missing."""
        if request.method == "OPTIONS":
            response = jsonify({})
            response.status_code = 200
            response.headers.add("Access-Control-Allow-Origin", "*")
            response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
            response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
            response.headers.add("Access-Control-Max-Age", "3600")
            return response
        
        return jsonify({
            "error": "Policy chat service is not available. Required dependencies (FAISS, sentence-transformers) are missing.",
            "answer": "Please install the required dependencies to use the policy chat feature."
        }), 503
    
    policy_chat_bp = bp

__all__ = ["policy_chat_bp"]

