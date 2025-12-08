"""Routes for the shopping assistant (product chat)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from utils.rolecheck import require_role

from product_chat.service import product_chat_service

product_chat_bp = Blueprint("product_chat", __name__, url_prefix="/api/product-chat")


@product_chat_bp.route("/query", methods=["POST"])
@jwt_required()
@require_role('customer')
def product_chat_query():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    language = (data.get("language") or "en").strip().lower()
    product_id = data.get("productId") or data.get("product_id") or None
    conversation_id = data.get("conversationId") or data.get("conversation_id") or None
    
    try:
        if product_id is not None:
            product_id = int(product_id)
    except (TypeError, ValueError):
        product_id = None

    if not message:
        return jsonify({"error": "message is required"}), 400

    result = product_chat_service.answer(
        message,
        language=language,
        product_id=product_id,
        conversation_id=conversation_id,
    )
    return jsonify(result), 200

