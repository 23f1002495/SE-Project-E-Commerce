"""HTTP endpoints for the policy RAG assistant."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt
from models.user import User

from policy_chat.service import get_policy_service
from policy_chat.memory_manager import get_memory_manager

policy_chat_bp = Blueprint("policy_chat", __name__, url_prefix="/api/policy-chat")


@policy_chat_bp.before_request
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


@policy_chat_bp.route("/query", methods=["POST", "OPTIONS"])
def query_policy():
    """Handle policy query requests with RAG and context management."""
    # Handle OPTIONS
    if request.method == "OPTIONS":
        response = jsonify({})
        response.status_code = 200
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
        response.headers.add("Access-Control-Max-Age", "3600")
        return response
    
    # Authenticate and authorize
    try:
        verify_jwt_in_request()
    except Exception:
        return jsonify({"error": "Unauthorized: JWT token required"}), 401
    
    claims = get_jwt()
    user_id = claims.get('sub')
    
    if not user_id:
        return jsonify({"error": "Unauthorized: Missing user identity"}), 401
    
    try:
        user = User.query.get(int(user_id))
    except (ValueError, TypeError):
        return jsonify({"error": "Unauthorized: Invalid user identity"}), 401
    
    if not user:
        return jsonify({"error": "Unauthorized: User not found"}), 401
    
    user_role = (user.role or '').lower()
    if user_role != 'agent':
        return jsonify({"error": f"Forbidden: This endpoint requires agent role. Your role is {user.role}."}), 403
    
    # Get request data
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or data.get("message") or "").strip()
    
    if not question:
        return jsonify({"error": "question is required"}), 400
    
    # Get or create session ID
    session_id = data.get("session_id")
    if not session_id or not isinstance(session_id, str) or len(session_id.strip()) == 0:
        user_id_str = str(user_id) if user_id else 'default'
        session_id = f"agent_{user_id_str}_policy_chat"
    
    session_id = session_id.strip()
    
    # Validate session_id format
    if not session_id.startswith("agent_") or not session_id.endswith("_policy_chat"):
        user_id_str = str(user_id) if user_id else 'default'
        session_id = f"agent_{user_id_str}_policy_chat"
    
    # Get memory manager
    memory_manager = get_memory_manager()
    conversation_history = data.get("history") or data.get("conversation") or []
    
    # Load history if provided (only if memory is empty or small)
    memory = memory_manager.get_memory(session_id)
    existing_count = len(memory.chat_memory.messages) if memory and memory.chat_memory.messages else 0
    
    if conversation_history and (existing_count == 0 or existing_count < len(conversation_history) // 2):
        memory_manager.load_history(session_id, conversation_history)
    
    # Add current user message to memory
    memory = memory_manager.get_memory(session_id)
    if memory:
        existing_contents = [msg.content.strip().lower() for msg in memory.chat_memory.messages if hasattr(msg, 'content')]
        if question.strip().lower() not in existing_contents:
            memory_manager.add_message(session_id, "user", question)
    
    # Get conversation context from memory
    conversation_context = memory_manager.get_conversation_context(session_id)
    
    # Build history from memory for service
    memory = memory_manager.get_memory(session_id)
    memory_based_history = []
    if memory and memory.chat_memory.messages:
        for msg in memory.chat_memory.messages:
            if hasattr(msg, 'content'):
                msg_type_name = type(msg).__name__
                if msg_type_name == 'HumanMessage':
                    memory_based_history.append({"role": "user", "content": msg.content})
                elif msg_type_name == 'AIMessage':
                    memory_based_history.append({"role": "assistant", "content": msg.content})
    
    # Use memory-based history if available
    final_history = memory_based_history if memory_based_history else conversation_history
    
    # Get answer from service - this will use RAG
    try:
        service = get_policy_service()
        result = service.answer(
            question=question,
            conversation_history=final_history,
            conversation_context=conversation_context,
            session_id=session_id
        )
        
        # Add AI response to memory
        if result.get("answer"):
            memory_manager.add_message(session_id, "assistant", result["answer"])
        
        return jsonify(result), 200
    
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 500
    except Exception as exc:
        import logging
        logging.getLogger(__name__).error(f"Error processing policy query: {exc}", exc_info=True)
        return jsonify({"error": "Unable to process policy query", "details": str(exc)}), 500

