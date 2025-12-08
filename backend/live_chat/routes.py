"""Flask blueprint exposing live chat endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import json
import time
import uuid
import re
import hashlib
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from utils.timezone_utils import ist_now
import os
import base64
import json as _json
from flask_jwt_extended import get_jwt_identity, jwt_required

from live_chat.chat_service import LiveChatService
from live_chat.escalation import (
    build_summary,
    format_summary_text,
    looks_like_escalation_text,
)
from live_chat.session_storage import (
    append_message,
    get_conversation,
    get_conversation_state,
    update_conversation_state,
)
from extensions import db
from models.user import User
from models.support_management import ChatSessions, AgentTickets


live_chat_bp = Blueprint("live_chat", __name__, url_prefix="/api/live-chat")

# Shared in-memory session store for live chat sessions
sessions: Dict[str, Dict[str, Any]] = {}


@live_chat_bp.before_request
def handle_options():
    """Handle CORS preflight OPTIONS requests before JWT validation."""
    if request.method == "OPTIONS":
        # Create response with CORS headers
        response = jsonify({})
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        response.headers.add("Access-Control-Max-Age", "3600")
        return response


def _get_service() -> LiveChatService:
    service: LiveChatService | None = current_app.extensions.get("live_chat_service")  # type: ignore[index]
    if service is None:
        service = LiveChatService()
        current_app.extensions["live_chat_service"] = service
    return service


def _get_current_user() -> User | None:
    """Get current user from JWT token. Returns None if JWT is not available or invalid.
    
    This function should be called from routes that have @jwt_required(optional=True) decorator.
    """
    try:
        identity = get_jwt_identity()
        if identity is None:
            return None
        return User.query.filter_by(id=int(identity)).first()
    except RuntimeError:
        # JWT not available (endpoint doesn't require auth or JWT not verified)
        return None
    except Exception:
        return None


def _language_display_name(code: str) -> str:
    code = (code or "").strip().lower()
    mapping = {"en": "English", "hi": "Hindi", "te": "Telugu", "ta": "Tamil"}
    return mapping.get(code, code or "target language")


def _generate_summary(session_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Produce the best available summary for a session."""
    service = None
    try:
        service = _get_service()
        summary = service.summarize_conversation(
            session_payload.get("messages", []),
            session_payload.get("language"),
        )
        if summary:
            summary_text = (summary.get("summaryText") or summary.get("issue") or "").lower()
            if summary_text and looks_like_escalation_text(summary_text):
                raise ValueError("AI summary collapsed to escalation text")
            return summary
    except Exception as exc:  # pragma: no cover - log but fallback
        current_app.logger.warning("AI summary failed: %s", exc)
    return build_summary(session_payload)


def _session_user_id(session_payload: Dict[str, Any] | None, user: User | None) -> int | None:
    if user:
        return user.id
    if not session_payload:
        return None
    return session_payload.get("user_id") or session_payload.get("userId")


def _persist_session_to_db(session_id: str, session_payload: Dict[str, Any], user: User | None = None) -> None:
    if not session_id or not session_payload:
        return
    user_id = _session_user_id(session_payload, user)
    if not user_id:
        return
    try:
        record = ChatSessions.query.filter_by(session_uuid=session_id).first()
        if record is None:
            record = ChatSessions(
                session_uuid=session_id,
                user_id=user_id,
                status=session_payload.get("status") or "active",
                language=session_payload.get("language"),
            )
            db.session.add(record)
        else:
            if record.user_id != user_id:
                record.user_id = user_id
        status_value = session_payload.get("status") or record.status or "active"
        record.status = status_value
        status_lower = (status_value or "").lower()
        record.language = session_payload.get("language") or record.language
        agent_id = session_payload.get("agentId") or session_payload.get("agent_id")
        if agent_id:
            record.agent_id = agent_id
        now_ts = ist_now()
        if status_lower == "transferred" and record.transferred_at is None:
            record.transferred_at = now_ts
        if status_lower == "accepted":
            if record.transferred_at is None:
                record.transferred_at = now_ts
            if record.accepted_at is None:
                record.accepted_at = now_ts
        messages = session_payload.get("messages", [])
        try:
            record.conv_chat = json.dumps(messages, ensure_ascii=False)
        except Exception:
            record.conv_chat = json.dumps([], ensure_ascii=False)
        summary = session_payload.get("summary")
        if summary:
            try:
                record.ai_summary = json.dumps(summary, ensure_ascii=False)
            except Exception:
                record.ai_summary = None
        if session_payload.get("rating") is not None:
            record.rating = session_payload.get("rating")
        if session_payload.get("feedback"):
            record.feedback = session_payload.get("feedback")
        if status_lower in {"ended", "resolved", "closed"} and record.end_time is None:
            record.end_time = now_ts
        elif status_lower not in {"ended", "resolved", "closed"}:
            record.end_time = None
        if not record.start_time:
            record.start_time = now_ts
        db.session.commit()
    except Exception as exc:  # pragma: no cover - defensive logging
        current_app.logger.warning("Could not persist chat session %s: %s", session_id, exc)
        db.session.rollback()


def _deserialize_json(text_value: str | None, fallback: Any) -> Any:
    if not text_value:
        return fallback
    try:
        return json.loads(text_value)
    except Exception:
        return fallback


def _serialize_db_session(session_id: str, user: User | None, allow_agent: bool = False) -> Dict[str, Any] | None:
    """Serialize a database chat session to dict format.
    
    Args:
        session_id: The session UUID
        user: The current user (for access control)
        allow_agent: If True, allow access if user is the assigned agent (even if not the customer)
    """
    record = ChatSessions.query.filter_by(session_uuid=session_id).first()
    if record is None:
        return None
    
    # Access control: user must be either the customer (user_id) or the assigned agent (agent_id)
    if user:
        is_customer = record.user_id == user.id
        is_agent = allow_agent and record.agent_id == user.id
        if not is_customer and not is_agent:
            return None
    
    messages = _deserialize_json(record.conv_chat, [])
    summary = _deserialize_json(record.ai_summary, None)
    owner = User.query.filter_by(id=record.user_id).first()
    return {
        "sessionId": record.session_uuid,
        "status": record.status,
        "customerName": owner.fullname if owner else "Customer",
        "topic": (summary or {}).get("issue") if isinstance(summary, dict) else None,
        "summary": summary,
        "messages": messages,
        "createdAt": int(record.start_time.timestamp() * 1000) if record.start_time else None,
        "language": record.language,
        "rating": record.rating,
    }


def _history_rows_for_user(user: User, limit: int = 10) -> List[Dict[str, Any]]:
    rows = (
        ChatSessions.query.filter_by(user_id=user.id)
        .order_by(ChatSessions.start_time.desc())
        .limit(limit)
        .all()
    )
    history: List[Dict[str, Any]] = []
    for record in rows:
        messages = _deserialize_json(record.conv_chat, [])
        last_text = ""
        for entry in reversed(messages):
            txt = entry.get("text") or entry.get("content")
            if txt:
                last_text = txt.strip()
                if last_text:
                    break
        summary = _deserialize_json(record.ai_summary, None)
        history.append(
            {
                "sessionId": record.session_uuid,
                "status": record.status,
                "startedAt": record.start_time.isoformat() if record.start_time else None,
                "endedAt": record.end_time.isoformat() if record.end_time else None,
                "summary": summary,
                "lastMessage": last_text,
            }
        )
    return history


def _apply_agent_rating(record: ChatSessions, rating: int) -> None:
    """Update aggregate agent rating metrics."""
    if not record.agent_id:
        return
    agent_ticket = AgentTickets.query.filter_by(agent_id=record.agent_id).first()
    if agent_ticket is None:
        agent_ticket = AgentTickets(
            agent_id=record.agent_id,
            user_id=record.user_id,
            ticket_id=record.ticket_id,
            chat_session_id=record.chat_session_id,
            ticket_status="closed",
            start_time=record.start_time or ist_now(),
            end_time=ist_now(),
            no_of_queries_solved=1,
            avg_rating=rating,
        )
        db.session.add(agent_ticket)
    else:
        solved = agent_ticket.no_of_queries_solved or 0
        avg = agent_ticket.avg_rating or 0
        new_count = solved + 1
        agent_ticket.avg_rating = ((avg * solved) + rating) / (new_count or 1) if solved else rating
        agent_ticket.no_of_queries_solved = new_count
        agent_ticket.end_time = ist_now()
        db.session.add(agent_ticket)


_DEVANAGARI_RANGE = range(0x0900, 0x0980)
_TAMIL_RANGE = range(0x0B80, 0x0C00)


def _detect_language(text: str) -> str:
    if not text:
        return "en"
    chars = {ord(c) for c in text}
    if any(cp in _TAMIL_RANGE for cp in chars):
        return "ta"
    if any(cp in _DEVANAGARI_RANGE for cp in chars):
        return "hi"
    if any(0x0C00 <= cp <= 0x0C7F for cp in chars):  # Telugu script range
        return "te"
    return "en"


def _call_genai(prompt: str) -> Tuple[str, str | None]:
    service = _get_service()
    try:
        if not getattr(service, "client", None):
            current_app.logger.warning("Generative client unavailable; skipping AI call.")
            return "", "no_client"

        response = service.client.generate_content(
            prompt,
            generation_config={"temperature": service.settings.temperature},
        )
        text = getattr(response, "text", "") or ""
        text = text.strip()
        if text:
            return text, None
        return "", "empty_text"
    except Exception as exc:  # pragma: no cover - defensive logging
        current_app.logger.exception("Gemini request failed: %s", exc)
        return "", f"error:{exc.__class__.__name__}"


# Translation cache to prevent changes
_translation_cache: Dict[str, str] = {}

def _clean_translation_output(text: str, target_language: str) -> str:
    """Clean translation output to extract only the target language text, removing English explanations.
    
    For Hindi (hi), extracts only Devanagari script text and removes English explanations.
    Also removes language labels like {Telugu}, {Tamil}, {Hindi}, etc.
    """
    if not text:
        return text
    
    t = target_language.strip().lower()
    
    # Remove language labels in curly braces like {Telugu}, {Tamil}, {Hindi}, {English}
    text = re.sub(r'\{[^}]*\s*(Telugu|Tamil|Hindi|English|తెలుగు|தமிழ்|हिन्दी)[^}]*\}\s*', '', text, flags=re.IGNORECASE)
    # Also remove any remaining curly braces with language names
    text = re.sub(r'\{[^}]*[Tt]elugu[^}]*\}\s*', '', text)
    text = re.sub(r'\{[^}]*[Tt]amil[^}]*\}\s*', '', text)
    text = re.sub(r'\{[^}]*[Hh]indi[^}]*\}\s*', '', text)
    text = re.sub(r'\{[^}]*[Ee]nglish[^}]*\}\s*', '', text)
    
    # For Hindi, extract only Devanagari script text
    if t == 'hi' or t.startswith('hi-'):
        # Pattern to match Devanagari script (Unicode range: \u0900-\u097F)
        devanagari_pattern = r'[\u0900-\u097F\s,\.!?;:()\-]+'
        matches = re.findall(devanagari_pattern, text)
        if matches:
            # Join all Devanagari text, clean up extra whitespace
            cleaned = ' '.join(matches).strip()
            # Remove any remaining English words or explanations
            # Keep only lines that contain Devanagari characters
            lines = cleaned.split('\n')
            hindi_lines = [line.strip() for line in lines if re.search(r'[\u0900-\u097F]', line)]
            if hindi_lines:
                return ' '.join(hindi_lines).strip()
    
    # For Telugu, extract only Telugu script text (Unicode range: \u0C00-\u0C7F)
    if t == 'te' or t.startswith('te-'):
        telugu_pattern = r'[\u0C00-\u0C7F\s,\.!?;:()\-]+'
        matches = re.findall(telugu_pattern, text)
        if matches:
            cleaned = ' '.join(matches).strip()
            lines = cleaned.split('\n')
            telugu_lines = [line.strip() for line in lines if re.search(r'[\u0C00-\u0C7F]', line)]
            if telugu_lines:
                return ' '.join(telugu_lines).strip()
    
    # For Tamil, extract only Tamil script text (Unicode range: \u0B80-\u0BFF)
    if t == 'ta' or t.startswith('ta-'):
        tamil_pattern = r'[\u0B80-\u0BFF\s,\.!?;:()\-]+'
        matches = re.findall(tamil_pattern, text)
        if matches:
            cleaned = ' '.join(matches).strip()
            lines = cleaned.split('\n')
            tamil_lines = [line.strip() for line in lines if re.search(r'[\u0B80-\u0BFF]', line)]
            if tamil_lines:
                return ' '.join(tamil_lines).strip()
    
    # For other languages, try to extract text after common markers
    # Remove common explanation patterns
    text = re.sub(r'^\s*(Here are|Here is|Option \d+|Explanation|Note|Recommendation).*?:\s*', '', text, flags=re.IGNORECASE | re.MULTILINE)
    text = re.sub(r'\*\*Option \d+.*?\*\*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\([^)]*\)', '', text)  # Remove parenthetical explanations
    
    # Extract text between quotes or after ">" markers
    quoted = re.findall(r'["\']([^"\']+)["\']', text)
    if quoted:
        return quoted[0].strip()
    
    arrowed = re.findall(r'>\s*([^\n]+)', text)
    if arrowed:
        return arrowed[0].strip()
    
    # If no special markers, return first substantial line
    lines = [line.strip() for line in text.split('\n') if line.strip() and not line.strip().startswith('*')]
    if lines:
        return lines[0]
    
    return text.strip()

def _translate_text(text: str, target_language: str) -> str:
    """Attempt to translate `text` into `target_language` using the generative client.

    Uses caching to ensure stable translations and cleans output to remove English explanations.
    If the client is unavailable or translation fails, return the original text.
    """
    if not text:
        return text
    if not target_language:
        return text
    t = target_language.strip().lower()
    if not t or t.startswith("en"):
        return text
    
    # Check cache first (use hash of text + language as key)
    cache_key = hashlib.md5(f"{text}:{t}".encode('utf-8')).hexdigest()
    if cache_key in _translation_cache:
        return _translation_cache[cache_key]
    
    try:
        lang_name = _language_display_name(t)
        # Stricter prompt: ONLY return translation, no explanations
        prompt = (
            f"Translate the following customer-support agent message into {lang_name}. "
            "IMPORTANT: Return ONLY the translated text in {lang_name}. "
            "Do NOT include any explanations, options, or English text. "
            "Do NOT include phrases like 'Here are options' or 'Option 1'. "
            "Return ONLY the direct translation of the message. "
            "Keep meaning identical, be concise and customer-friendly, and preserve any order IDs or numeric codes as-is.\n\n"
            f"Original text:\n{text}\n\n"
            f"Translation in {lang_name} (ONLY the translation, nothing else):"
        )
        translated, err = _call_genai(prompt)
        if not err and translated:
            # Clean the output to remove any English explanations
            cleaned = _clean_translation_output(translated.strip(), t)
            if cleaned and cleaned != text:  # Only cache if we got a valid translation
                _translation_cache[cache_key] = cleaned
                return cleaned
    except Exception:
        pass
    return text


def _translate_to_english(text: str) -> str:
    """Translate arbitrary customer text into professional English for agent display.

    Uses caching to ensure stable translations. If the client is unavailable or translation fails,
    return the original text unchanged.
    """
    if not text:
        return text
    # quick check: if the text looks like English, return as-is
    try:
        ld = _detect_language(text)
        if not ld or ld.startswith("en"):
            return text
    except Exception:
        pass
    
    # Check cache first (use hash of text as key for English translations)
    cache_key = hashlib.md5(f"to_en:{text}".encode('utf-8')).hexdigest()
    if cache_key in _translation_cache:
        return _translation_cache[cache_key]
    
    try:
        prompt = (
            "Translate the following customer message into clear, concise professional English suitable for a human support agent. "
            "Preserve any order numbers, tracking codes, email addresses or numeric identifiers exactly as they appear. "
            "Return ONLY the translation, no explanations.\n\n"
            f"Text:\n{text}\n\n"
            "Translation:"
        )
        translated, err = _call_genai(prompt)
        if not err and translated:
            translated_clean = translated.strip()
            # Cache the translation to prevent changes
            if translated_clean and translated_clean != text:
                _translation_cache[cache_key] = translated_clean
                return translated_clean
    except Exception:
        pass
    return text


def _compute_sentiment(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    user_texts = [m.get("text", "") for m in messages if m.get("role") == "user"]
    if not user_texts:
        return {"label": "neutral", "score": 0.0, "advice": "Keep a friendly, helpful tone."}
    recent = " \n".join(user_texts[-3:]).lower()

    positive = {"thank", "thanks", "great", "good", "awesome", "fine", "resolved"}
    neg_basic = {
        "bad",
        "worse",
        "worst",
        "issue",
        "problem",
        "delay",
        "late",
        "broken",
        "cannot",
        "can't",
        "not working",
        "not happy",
    }
    neg_anger = {"angry", "furious", "outrage", "unacceptable", "ridiculous"}
    neg_frustr = {"frustrated", "frustrating", "upset", "annoyed", "confused"}
    neg_multi = {"गुस्सा", "नाराज", "तक्रार", "समस्या", "राग", "கோபம்", "பிரச்சனை", "புகார்"}

    score = 0
    score += sum(2 for w in neg_anger if w in recent) * -1
    score += sum(1 for w in neg_frustr if w in recent) * -1
    score += sum(1 for w in neg_basic if w in recent) * -1
    score += sum(1 for w in positive if w in recent)
    score += sum(2 for w in neg_multi if w in recent) * -1

    label = "neutral"
    advice = "Keep a friendly, helpful tone. Ask one focused question."
    if score <= -4 or any(w in recent for w in neg_anger):
        label = "angry"
        advice = (
            "Acknowledge frustration, apologize sincerely, and offer clear, concrete next steps. Keep responses short."
        )
    elif score <= -2 or any(w in recent for w in neg_frustr):
        label = "frustrated"
        advice = "Use an empathetic tone, reassure the customer you’ll help, and guide them through one next step."
    elif score >= 2:
        label = "positive"
        advice = "Maintain friendly tone. Confirm resolution or offer further help."

    norm = max(-1.0, min(1.0, score / 5.0))
    return {"label": label, "score": norm, "advice": advice}


def _session_history(session_payload: Dict[str, Any]) -> List[Dict[str, str]]:
    """Extract conversation history from session payload, filtering out system messages."""
    history: List[Dict[str, str]] = []
    for msg in session_payload.get("messages", []):
        text = msg.get("text") or msg.get("content") or ""
        if not text or not text.strip():
            continue
        role = (msg.get("role") or "user").lower()
        # Skip system messages and agent-only messages from history
        if role == "system" or msg.get("agentOnly"):
            continue
        history.append({"role": role, "content": text.strip()})
    return history


def _conversation_history(conversation_id: str, user_id: int) -> List[Dict[str, str]]:
    convo = get_conversation(conversation_id, user_id)
    if not convo:
        return []
    history: List[Dict[str, str]] = []
    for entry in convo.get("messages", []):
        text = entry.get("content") or entry.get("text") or ""
        if not text:
            continue
        role = entry.get("role") or ("user" if entry.get("author_id") == user_id else "agent")
        history.append({"role": role, "content": text})
    return history


@live_chat_bp.route('/voice/transcribe', methods=['POST'])
def transcribe_audio():
    """Accept a JSON body with base64 `audio` and optional `language`.

    Uses local voice service for STT.
    Returns JSON: { text: str, confidence: float } or { error: str }
    """
    try:
        payload = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "invalid_json"}), 400

    if not payload or not payload.get('audio'):
        return jsonify({"error": "missing_audio"}), 400

    audio_b64 = payload.get('audio')
    language = payload.get('language')  # Optional - None means auto-detect
    if language:
        language = language.strip()
    hints = payload.get('hints')  # Optional hints for transcription

    try:
        from .voice_service import transcribe_audio_from_base64
        result = transcribe_audio_from_base64(audio_b64, language=language, hints=hints)
        
        # Log the result for debugging
        current_app.logger.info(f"STT result: text_length={len(result.get('text', ''))}, error={result.get('error')}, confidence={result.get('confidence')}")
        
        # Check for errors
        if "error" in result:
            error_type = result.get("error")
            # Return error with proper status code
            if error_type in ("no_speech_detected", ""):
                # Empty result is valid, return 200 with empty text
                return jsonify({
                    "text": "",
                    "confidence": 0.0,
                    "language": result.get("language", "auto"),
                    "error": error_type,
                    "message": result.get("message", "No speech detected")
                })
            else:
                # Real error, return 400
                return jsonify(result), 400
        
        # Return in expected format with detected language
        return jsonify({
            "text": result.get("text", ""),
            "confidence": result.get("confidence", 0.0),
            "language": result.get("detected_language") or result.get("language", "auto"),
            "error": None,
            "message": None
        })
    except Exception as e:
        import traceback
        current_app.logger.error(f'STT error: {str(e)}\n{traceback.format_exc()}')
        return jsonify({
            "error": "stt_failed", 
            "message": f"Speech-to-Text failed: {str(e)}",
            "text": "",
            "confidence": 0.0
        }), 500


@live_chat_bp.route('/voice/speak', methods=['POST'])
def speak_text():
    """Synthesize `text` to audio using local voice service.

    Request JSON: { "text": "...", "language": "en" }
    Response JSON: { "audio": "<base64>", "contentType": "audio/wav" } or { "error": "..." }
    """
    try:
        payload = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "invalid_json"}), 400

    text = (payload.get('text') or '').strip()
    language = (payload.get('language') or 'en').strip()
    if not text:
        return jsonify({"error": "missing_text"}), 400

    try:
        from .voice_service import synthesize_speech_to_base64
        result = synthesize_speech_to_base64(text, language=language)
        
        if "error" in result:
            return jsonify(result), 400
        
        # Return in expected format (matching frontend expectations)
        return jsonify({
            "audio": result.get("audio_base64", ""),
            "contentType": result.get("content_type", "audio/wav")
        })
    except Exception as e:
        current_app.logger.error('TTS error: %s', e)
        return jsonify({"error": "tts_failed", "message": f"Text-to-Speech failed: {str(e)}"}), 500


def _similar_recent_requests(session_payload: Dict[str, Any]) -> bool:
    user_msgs = [m.get("text", "") for m in session_payload.get("messages", []) if m.get("role") == "user"]
    if len(user_msgs) < 2:
        return False
    a = user_msgs[-1].lower().strip()
    b = user_msgs[-2].lower().strip()
    if not a or not b:
        return False
    ta = {token for token in a.split() if len(token) > 1}
    tb = {token for token in b.split() if len(token) > 1}
    if not ta or not tb:
        return False
    overlap = len(ta & tb) / float(len(ta | tb))
    return overlap >= 0.75


_FALLBACK_RESPONSES = {
    "ta": "நான் உதவ தயாராக இருக்கிறேன். உங்கள் பிரச்சினையை மேலும் விளக்க முடியுமா?",
    "hi": "मैं मदद के लिए यहाँ हूँ। कृपया अपनी समस्या के बारे में थोड़ा और बताएँ।",
    "te": "నేను సహాయం చేయడానికి ఇక్కడ ఉన్నాను. దయచేసి మీ సమస్య గురించి కొంచెం మరింత వివరించగలరా?",
    "en": "I'm here to help. Could you briefly describe the key detail I should look at first?",
}


@live_chat_bp.route("/turn", methods=["POST"])
@jwt_required()
def conversation_turn():
    payload: Dict[str, Any] = request.get_json(force=True, silent=True) or {}
    message = (payload.get("message") or payload.get("text") or "").strip()
    conversation_id = (payload.get("conversation_id") or "").strip()
    attachments = payload.get("attachments", [])
    metadata = payload.get("metadata", {}) or {}

    if not conversation_id:
        return jsonify({"error": "conversation_id is required"}), 400
    if not message:
        return jsonify({"error": "message is required"}), 400

    user = _get_current_user()
    if not user:
        return jsonify({"error": "User not found"}), 404

    user_metadata = dict(metadata)
    if attachments:
        user_metadata["attachments"] = attachments

    append_message(
        conversation_id,
        {
            "role": "user",
            "content": message,
            "metadata": user_metadata,
            "author_id": user.id,
        },
        user_id=user.id,
    )

    history = _conversation_history(conversation_id, user.id)[-10:]
    service = _get_service()
    # prefer session language if present, otherwise detect from message
    session_lang = None
    try:
        session_lang = sessions.get(conversation_id, {}).get("language")
    except Exception:
        session_lang = None
    result = service.answer(customer=user, query=message, conversation_history=history, target_language=session_lang)
    agent_text = result.get("answer", "")

    agent_entry = append_message(
        conversation_id,
        {
            "role": "agent",
            "content": agent_text,
            "metadata": {"model": service.settings.model_name},
            "author_id": "agent",
        },
        user_id=user.id,
    )

    update_conversation_state(
        conversation_id,
        user.id,
        {"last_reply": agent_text, "last_updated_by": "agent"},
    )

    return (
        jsonify(
            {
                "response": agent_text,
                "intent": None,
                "model": service.settings.model_name,
                "guardrail": None,
                "citations": result.get("sources", []),
                "agent_message_id": agent_entry["id"],
            }
        ),
        200,
    )


@live_chat_bp.route("/answer", methods=["POST"])
@jwt_required(optional=True)
def generate_answer():
    payload: Dict[str, Any] = request.get_json(force=True, silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return jsonify({"message": "Question is required"}), 400

    user = _get_current_user()
    conversation_history = payload.get("conversation_history", [])
    
    # Ensure conversation_history is a list of dicts
    if not isinstance(conversation_history, list):
        conversation_history = []
    
    target_language = (payload.get("targetLanguage") or payload.get("target_language") or "").strip() or None
    response = _get_service().answer(
        customer=user,
        query=question,
        conversation_history=conversation_history,
        target_language=target_language,
    )
    return jsonify(response), 200


@live_chat_bp.route("/orders/<int:order_id>", methods=["GET"])
@jwt_required()
def order_summary(order_id: int):
    summary = _get_service().get_order_summary(order_id)
    if not summary:
        return jsonify({"message": "Order not found"}), 404
    return jsonify(summary), 200


@live_chat_bp.route("/session/<session_id>", methods=["GET"])
@jwt_required(optional=True)
def get_session(session_id: str):
    user = _get_current_user()
    payload = sessions.get(session_id)
    if payload:
        session_user_id = payload.get("user_id") or payload.get("userId")
        if user and session_user_id not in (None, user.id):
            # Log at debug level since this is expected when users try to access other users' sessions
            current_app.logger.debug(f"Session {session_id} access denied for user {user.id}")
            return jsonify({"error": "Session not found"}), 404

        # Prepare a copy of payload for customer-facing responses.
        # Only translate messages that match the current language selection.
        # Previous messages stay in their original language.
        out_messages = []
        current_lang = request.args.get("targetLanguage") or request.args.get("language") or payload.get("language") or ""
        current_lang = current_lang.strip().lower()
        
        for m in payload.get("messages", []):
            try:
                role = (m.get("role") or "").lower()
                message_lang = m.get("language") or ""  # Language when message was created
                
                # Only translate agent/assistant messages if:
                # 1. Current language is not English
                # 2. Message language matches current language (message was created in this language)
                # This ensures only new messages get translated, previous messages stay in their original language
                if role in ("agent", "assistant") and current_lang and not current_lang.startswith("en"):
                    # Check if this message was created in the current language
                    if message_lang == current_lang:
                        original_text = m.get("text") or m.get("content") or ""
                        # Translate using cached function (ensures stable translations)
                        translated = _translate_text(original_text, current_lang)
                        # Return a copy with translated text for customer
                        newm = dict(m)
                        newm["text"] = translated
                        out_messages.append(newm)
                    else:
                        # Message was created in a different language - keep it as is (don't re-translate)
                        out_messages.append(m)
                else:
                    out_messages.append(m)
            except Exception:
                out_messages.append(m)

        return (
            jsonify(
                {
                    "sessionId": session_id,
                    "status": payload.get("status"),
                    "customerName": payload.get("customerName"),
                    "topic": payload.get("topic"),
                    "summary": payload.get("summary"),
                    "messages": out_messages,
                    "createdAt": payload.get("createdAt"),
                    "language": payload.get("language"),
                    "rating": payload.get("rating"),
                }
            ),
            200,
        )
    db_payload = _serialize_db_session(session_id, user)
    if not db_payload:
        # Log at debug level since missing sessions are expected (expired/deleted sessions, polling cleanup)
        current_app.logger.debug(f"Session {session_id} not found in memory or database")
        return jsonify({"error": "Session not found"}), 404
    
    # Load session into memory for future operations (e.g., ending chat)
    # Convert database format to in-memory format
    if session_id not in sessions:
        sessions[session_id] = {
            "status": db_payload.get("status") or "active",
            "language": db_payload.get("language"),
            "messages": db_payload.get("messages", []),
            "summary": db_payload.get("summary"),
            "user_id": user.id if user else None,
            "userId": user.id if user else None,
        }
    
    # Only translate messages that match the current language selection
    # Previous messages stay in their original language
    current_lang = request.args.get("targetLanguage") or request.args.get("language") or (db_payload.get("language") or "").strip().lower()
    current_lang = current_lang.strip().lower()
    
    if current_lang and not current_lang.startswith("en"):
        out_messages = []
        for m in db_payload.get("messages", []):
            try:
                role = (m.get("role") or "").lower()
                message_lang = m.get("language") or ""  # Language when message was created
                
                # Only translate if message was created in the current language
                if role in ("agent", "assistant") and message_lang == current_lang:
                    original_text = m.get("text") or m.get("content") or ""
                    translated = _translate_text(original_text, current_lang)
                    newm = dict(m)
                    newm["text"] = translated
                    out_messages.append(newm)
                else:
                    # Keep message in its original language
                    out_messages.append(m)
            except Exception:
                out_messages.append(m)
        db_payload["messages"] = out_messages
    
    return jsonify(db_payload), 200


@live_chat_bp.route("/history", methods=["GET", "OPTIONS"])
@jwt_required(optional=True)
def chat_history():
    # Handle OPTIONS preflight (before_request should catch this, but just in case)
    if request.method == "OPTIONS":
        response = jsonify({})
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "GET, OPTIONS")
        return response
    user = _get_current_user()
    if not user:
        return jsonify({"history": []}), 200
    try:
        limit = int(request.args.get("limit", 10))
    except (TypeError, ValueError):
        limit = 10
    limit = max(1, min(limit, 25))
    history = _history_rows_for_user(user, limit)
    return jsonify({"history": history}), 200


@live_chat_bp.route("/session", methods=["POST"])
def create_session():
    data = request.get_json(silent=True) or {}
    customer_name = (data.get("customerName") or "Customer").strip()
    topic = (data.get("topic") or "").strip()
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        "customerName": customer_name,
        "topic": topic,
        "messages": [],
        "status": "active",
        "summary": None,
        "createdAt": int(time.time() * 1000),
        "language": data.get("targetLanguage"),
    }
    return jsonify({"sessionId": session_id, "customerName": customer_name, "topic": topic}), 201


@live_chat_bp.route("/session/language", methods=["POST"])
@jwt_required(optional=True)
def set_session_language():
    """Update the preferred language for an existing live-chat session.

    Body: { sessionId: str, language: str }
    """
    data = request.get_json(silent=True) or {}
    session_id = (data.get("sessionId") or "").strip()
    language = (data.get("language") or data.get("targetLanguage") or "").strip().lower()
    if not session_id or session_id not in sessions:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    if not language:
        return jsonify({"error": "language is required"}), 400
    payload = sessions[session_id]
    payload["language"] = language
    # Persist latest state for analytics/history; JWT is optional here
    _persist_session_to_db(session_id, payload, _get_current_user())
    return jsonify({"sessionId": session_id, "language": language}), 200


@live_chat_bp.route("/session/<session_id>/end", methods=["POST", "OPTIONS"])
@live_chat_bp.route("/session/end", methods=["POST", "OPTIONS"])
@jwt_required(optional=True)
def end_session(session_id: str | None = None):
    # Handle OPTIONS preflight
    if request.method == "OPTIONS":
        response = jsonify({})
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
        return response
    
    # Support both path parameter and body parameter for backward compatibility
    if not session_id:
        data = request.get_json(silent=True) or {}
        session_id = data.get("sessionId")
    
    if not session_id:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    
    # Try to get session from in-memory store first
    payload = sessions.get(session_id)
    
    # If not in memory, try to load from database (for chats opened from history)
    if not payload:
        user = _get_current_user()
        db_payload = _serialize_db_session(session_id, user)
        if not db_payload:
            return jsonify({"error": "Invalid or missing sessionId"}), 400
        
        # Convert database format to in-memory format
        payload = {
            "status": db_payload.get("status") or "active",
            "language": db_payload.get("language"),
            "messages": db_payload.get("messages", []),
            "summary": db_payload.get("summary"),
            "user_id": user.id if user else None,
            "userId": user.id if user else None,
        }
        # Load into memory for future operations
        sessions[session_id] = payload
    
    # Don't allow ending an already ended session
    if payload.get("status") == "ended":
        return jsonify({"error": "Chat session already ended."}), 409
    
    payload["status"] = "ended"
    payload.setdefault("messages", []).append(
        {
            "role": "system", 
            "text": "Customer ended the chat.", 
            "agentOnly": False,
            "language": payload.get("language") # Store language at creation time
        }
    )
    user = _get_current_user()
    _persist_session_to_db(session_id, payload, user)
    return jsonify({"sessionId": session_id, "status": payload["status"]}), 200


@live_chat_bp.route("/message", methods=["POST", "OPTIONS"])
@jwt_required(optional=True)
def post_session_message():
    # Handle OPTIONS preflight
    if request.method == "OPTIONS":
        response = jsonify({})
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
        return response
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    user_message = (data.get("message") or "").strip()
    target_language = (data.get("targetLanguage") or "").strip()

    if not session_id or session_id not in sessions:
        # Try to load from database if session_id is provided but not in memory
        if session_id:
            user = _get_current_user()
            db_payload = _serialize_db_session(session_id, user)
            if db_payload:
                # Session exists in database - load it into memory
                sessions[session_id] = {
                    "status": db_payload.get("status") or "active",
                    "language": db_payload.get("language"),
                    "messages": db_payload.get("messages", []),
                    "summary": db_payload.get("summary"),
                    "customerName": db_payload.get("customerName") or "Customer",
                    "topic": db_payload.get("topic"),
                    "createdAt": db_payload.get("createdAt"),
                    "user_id": user.id if user else None,
                    "userId": user.id if user else None,
                }
            else:
                # Session doesn't exist - create new one
                session_id = str(uuid.uuid4())
                sessions[session_id] = {
                    "customerName": "Customer",
                    "topic": user_message[:80],
                    "messages": [],
                    "status": "active",
                    "summary": None,
                    "createdAt": int(time.time() * 1000),
                    "user_id": None,
                }
        else:
            # No session_id provided - create new one
            session_id = str(uuid.uuid4())
            sessions[session_id] = {
                "customerName": "Customer",
                "topic": user_message[:80],
                "messages": [],
                "status": "active",
                "summary": None,
                "createdAt": int(time.time() * 1000),
                "user_id": None,
            }

    if not user_message:
        return jsonify({"error": "Message is required"}), 400

    session_payload = sessions[session_id]
    
    # Check if session is ended - reject new messages for ended sessions
    current_status = session_payload.get("status", "active")
    if current_status == "ended":
        return jsonify({"error": "This chat session has ended. Please start a new chat if you need more help.", "status": "ended"}), 403
    user = _get_current_user()
    if user and not session_payload.get("user_id"):
        session_payload["user_id"] = user.id
        session_payload["customerName"] = user.fullname or user.email or "Customer"
    # Store user message with English translation for agent view
    # Translate to English if needed and store it to prevent changes
    user_message_en = user_message
    try:
        detected_lang = _detect_language(user_message)
        if detected_lang and not detected_lang.startswith("en"):
            # Translate to English and cache it
            user_message_en = _translate_to_english(user_message)
    except Exception:
        pass
    
    session_payload.setdefault("messages", []).append({
        "role": "user", 
        "text": user_message,
        "text_en": user_message_en  # Store English translation for agent view
    })
    current_status = session_payload.get("status", "active")

    # Track language changes - store previous language to detect changes
    previous_language = session_payload.get("language")
    
    # ALWAYS prioritize targetLanguage from frontend (user's dropdown selection)
    # This ensures the selected language is always used, not detected from message
    if target_language:
        session_payload["language"] = target_language
    # Only set language if session doesn't have one yet (first message)
    elif not session_payload.get("language"):
        session_payload["language"] = _detect_language(user_message)
    
    # Track if language changed (for message language tracking)
    language_changed = previous_language and previous_language != session_payload.get("language")

    if current_status == "transferred":
        return jsonify({"queued": True, "sessionId": session_id, "status": current_status}), 200
    if current_status == "accepted":
        # Message is stored and will be visible to the agent via polling.
        return jsonify({"sessionId": session_id, "status": current_status}), 200
    service = _get_service() if user else None
    # Get full conversation history (excluding current message which will be added)
    history = _session_history(session_payload)
    # Include up to 20 messages for better context
    history = history[-20:] if len(history) > 20 else history
    assistant_reply = ""
    sources: List[str] = []
    escalate = False

    # Get response from service - trust AI to handle everything naturally
    try:
        result = service.answer(
            customer=user, 
            query=user_message, 
            conversation_history=history, 
            target_language=session_payload.get("language")
        )
        assistant_reply = (result.get("answer") or "").strip()
        sources = result.get("sources") or []
        # Check if service indicated transfer is needed
        if result.get("needs_transfer"):
            escalate = True
    except Exception as exc:
        current_app.logger.exception("Service failed: %s", exc)
        assistant_reply = "I encountered an error. Please try again."
        sources = []

    # Ensure we have a reply
    if not assistant_reply:
        assistant_reply = "I'm here to help. How can I assist you today?"
    
    # Store the assistant's reply
    current_lang = session_payload.get("language") or "en"
    session_payload["messages"].append({
        "role": "assistant", 
        "text": assistant_reply,
        "language": current_lang
    })

    summary_obj = None
    if escalate:
        session_payload["status"] = "transferred"
        # System message removed - no transfer notification message
        summary_obj = _generate_summary(session_payload)
        session_payload["summary"] = summary_obj
        # If assistant_reply doesn't already acknowledge transfer, ensure it does
        if assistant_reply and not any(word in assistant_reply.lower() for word in ["transfer", "agent", "representative", "human"]):
            # Generate natural transfer acknowledgment
            final_language = session_payload.get("language") or target_language or "en"
            lang_map = {
                "hi": "Hindi",
                "te": "Telugu", 
                "ta": "Tamil",
                "en": "English"
            }
            transfer_ack_prompt = f"""The customer wants to speak to a human agent. Generate a natural, empathetic acknowledgment in {lang_map.get(final_language.lower(), final_language) if final_language else 'English'}.

The acknowledgment should:
- Be empathetic and understanding
- Confirm you're transferring them to a human agent
- Be brief and professional
- Match the customer's language

Generate the acknowledgment:"""
            
            try:
                transfer_message, err = _call_genai(transfer_ack_prompt)
                if err or not transfer_message:
                    # Retry with a simpler prompt if first attempt fails
                    simple_prompt = f"Generate a brief, empathetic message in {lang_map.get(final_language.lower(), final_language)} acknowledging that you're transferring the customer to a human agent."
                    transfer_message, err = _call_genai(simple_prompt)
                    if err or not transfer_message:
                        # Last resort: use translation of a very generic message
                        generic_msg = "Transferring you to a human agent."
                        if final_language and not final_language.startswith("en"):
                            transfer_message = _translate_text(generic_msg, final_language)
                        else:
                            transfer_message = generic_msg
                assistant_reply = transfer_message.strip()
            except Exception:
                # If all AI attempts fail, use translation of minimal message
                generic_msg = "Transferring you to a human agent."
                if final_language and not final_language.startswith("en"):
                    assistant_reply = _translate_text(generic_msg, final_language)
                else:
                    assistant_reply = generic_msg

    _persist_session_to_db(session_id, session_payload, user)

    return jsonify({
        "reply": assistant_reply,
        "escalate": escalate,
        "sessionId": session_id,
        "summary": summary_obj,
        "language": session_payload.get("language"),
        "sources": sources,
    }), 200


@live_chat_bp.route("/transfer", methods=["POST"])
def manual_transfer():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    reason = (data.get("reason") or "manual transfer").strip()
    if not session_id or session_id not in sessions:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    payload = sessions[session_id]
    payload["status"] = "transferred"
    if not payload.get("summary"):
        payload["summary"] = _generate_summary(payload)
    _persist_session_to_db(session_id, payload, _get_current_user())
    return jsonify({"sessionId": session_id, "reason": reason, "summary": payload["summary"]}), 200


@live_chat_bp.route("/rating", methods=["POST"])
@jwt_required()
def submit_rating():
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401
    data = request.get_json(silent=True) or {}
    session_id = (data.get("sessionId") or "").strip()
    rating_value = data.get("rating")
    feedback = (data.get("feedback") or "").strip()

    if not session_id:
        return jsonify({"error": "sessionId is required"}), 400
    try:
        rating_int = int(rating_value)
    except (TypeError, ValueError):
        return jsonify({"error": "rating must be an integer between 1 and 5"}), 400
    if rating_int < 1 or rating_int > 5:
        return jsonify({"error": "rating must be between 1 and 5"}), 400

    payload = sessions.get(session_id)
    if payload and payload.get("user_id") not in (None, user.id):
        return jsonify({"error": "You are not authorized to rate this chat"}), 403

    record = ChatSessions.query.filter_by(session_uuid=session_id).first()
    if record and record.user_id != user.id:
        return jsonify({"error": "You are not authorized to rate this chat"}), 403

    if payload is None:
        existing_messages: List[Dict[str, Any]] = []
        if record and record.conv_chat:
            try:
                existing_messages = json.loads(record.conv_chat)
            except Exception:
                existing_messages = []
        payload = {
            "sessionId": session_id,
            "user_id": user.id,
            "messages": existing_messages,
            "status": record.status if record and record.status else "ended",
        }
        sessions[session_id] = payload

    payload["rating"] = rating_int
    payload["pendingRating"] = False
    payload["status"] = payload.get("status") or "ended"
    payload.setdefault("messages", []).append(
        {
            "role": "system",
            "text": f"Customer rated the chat {rating_int}/5. Thanks for your feedback!",
            "agentOnly": False,
        }
    )
    if feedback:
        payload["feedback"] = feedback

    _persist_session_to_db(session_id, payload, user)

    if record is None:
        record = ChatSessions(
            session_uuid=session_id,
            user_id=user.id,
            rating=rating_int,
            feedback=feedback,
            status="ended",
            end_time=ist_now(),
        )
        db.session.add(record)
        db.session.commit()
    else:
        previous_rating = record.rating
        record.rating = rating_int
        if feedback:
            record.feedback = feedback
        record.status = record.status or "ended"
        record.end_time = record.end_time or ist_now()
        db.session.add(record)
        if not previous_rating:
            _apply_agent_rating(record, rating_int)
        db.session.commit()

    return jsonify({"sessionId": session_id, "rating": rating_int}), 200


@live_chat_bp.route("/chat", methods=["POST"])
def lightweight_chat():
    try:
        data = request.get_json(silent=True) or {}
        user_message = (data.get("message") or "").strip()
        target_language = (data.get("targetLanguage") or "").strip()
        if not user_message:
            return jsonify({"error": "Message is required"}), 400

        instructions = (
            "You are a helpful support assistant. If targetLanguage is provided, respond only in that language. "
            "Otherwise detect the user's language from the message and respond in the same language. Be concise and clear."
        )
        parts = []
        if target_language:
            parts.append(f"Target language: {target_language}")
        parts.append(f"User message: {user_message}")
        prompt = f"{instructions}\n\n" + "\n".join(parts)
        text, gem_err = _call_genai(prompt)
        if gem_err or not text:
            # Let AI generate a response instead of hardcoded fallback
            lang_guess = _detect_language(user_message)
            lang_map = {
                "en": "English",
                "hi": "Hindi (हिन्दी)",
                "te": "Telugu (తెలుగు)",
                "ta": "Tamil (தமிழ்)",
                "mr": "Marathi (मराठी)"
            }
            lang_name = lang_map.get(lang_guess.lower(), lang_guess)
            
            fallback_prompt = f"""You are a helpful customer service assistant. The customer just sent: "{user_message}"

Respond in {lang_name} only. Be empathetic and ask how you can help. Keep it brief.

Your response:"""
            
            try:
                ai_text, ai_err = _call_genai(fallback_prompt)
                if not ai_err and ai_text:
                    text = ai_text.strip()
                else:
                    text = "I'm here to help. How can I assist you today?" if lang_guess == "en" else "నేను సహాయం చేయడానికి ఇక్కడ ఉన్నాను."
            except Exception:
                text = "I'm here to help. How can I assist you today?" if lang_guess == "en" else "నేను సహాయం చేయడానికి ఇక్కడ ఉన్నాను."

        temp_session = {
            "customerName": "Customer",
            "topic": user_message[:80],
            "messages": [{"role": "user", "text": user_message}, {"role": "assistant", "text": text}],
            "status": "active",
            "summary": None,
            "createdAt": int(time.time() * 1000),
            "language": _detect_language(user_message),
        }
        # Check if AI response indicates transfer is needed (natural detection)
        escalate = False
        transfer_indicator = "[TRANSFER_TO_AGENT]"
        
        # Check if AI response contains transfer indicator
        if text and transfer_indicator in text:
            escalate = True
            # Remove the indicator from the response
            text = text.replace(transfer_indicator, "").strip()
        
        # Use AI to intelligently understand if customer wants to speak to an agent
        if not escalate and user_message:
            # Intelligent AI detection with conversation understanding
            transfer_detection_prompt = f"""You are analyzing a customer service conversation to determine if the customer wants to speak to a human agent.

CUSTOMER MESSAGE: "{user_message}"

Your task: Understand the customer's intent and determine if they are requesting to speak to a human agent, representative, or person.

Consider:
- Does the customer explicitly or implicitly request human assistance?
- Are they asking to "speak to someone", "talk to a person", "get a human", "transfer to agent", etc.?
- Are they expressing frustration AND requesting human help?
- Is this a regular question that the bot should handle, or do they want human intervention?

Important: 
- Regular questions, order inquiries, or requests for information do NOT indicate a desire for human agent
- Simple confirmations (yes, no) do NOT indicate a desire for human agent
- Frustration alone does NOT indicate a desire for human agent - they must request human help
- If the bot cannot find information, that does NOT mean the customer wants a human agent

Respond with ONLY one word: "YES" if the customer wants to speak to a human agent/person, or "NO" if they are just asking a question or making a statement.

Your response:"""
            
            try:
                detection_result, err = _call_genai(transfer_detection_prompt)
                if not err and detection_result:
                    detection_lower = detection_result.strip().upper()
                    # Trust AI's intelligent understanding
                    if "YES" in detection_lower and len(detection_lower) <= 10:
                        escalate = True
            except Exception:
                # If detection fails, don't escalate (safer to not escalate than to escalate incorrectly)
                pass
        transfer_info = None
        if escalate:
            sid = str(uuid.uuid4())
            temp_session["status"] = "transferred"
            temp_session["summary"] = _generate_summary(temp_session)
            sessions[sid] = temp_session
            transfer_info = {"sessionId": sid, "summary": temp_session["summary"]}

        return jsonify({"response": text, "escalate": escalate, "transfer": transfer_info, "language": temp_session["language"]})
    except Exception as exc:  # pragma: no cover - defensive
        current_app.logger.exception("Chat endpoint failed: %s", exc)
        return jsonify({"error": str(exc)}), 500


@live_chat_bp.route("/agent/incoming", methods=["GET"])
def agent_incoming():
    """Legacy endpoint - kept for backward compatibility. Use /agent/chats/to-accept instead."""
    return agent_chats_to_accept()

@live_chat_bp.route("/agent/chats/to-accept", methods=["GET"])
@jwt_required(optional=True)
def agent_chats_to_accept():
    """Get all chats waiting to be accepted (status=transferred, no agent assigned)."""
    incoming = []
    # Check both in-memory sessions and database
    for sid, payload in sessions.items():
        if payload.get("status") == "transferred" and not payload.get("agentId") and not payload.get("agent_id"):
            summary_obj = payload.get("summary")
            if summary_obj is None:
                try:
                    summary_obj = build_summary(payload)
                    payload["summary"] = summary_obj
                except Exception:
                    summary_obj = None
            # For agent UI, show a brief incoming row; translate latest customer text to English
            latest_text = None
            try:
                msgs = payload.get("messages", []) or []
                # find most recent non-agent, non-system message
                for m in reversed(msgs):
                    role = (m.get("role") or "").lower()
                    if role not in ("agent", "system"):
                        latest_text = m.get("text") or m.get("content") or None
                        break
                if latest_text:
                    # Use stored English translation if available
                    latest_msg = next((m for m in reversed(payload.get("messages", [])) if m.get("role") == "user"), None)
                    if latest_msg and latest_msg.get("text_en"):
                        latest_text = latest_msg.get("text_en")
                    else:
                        # Translate and cache for future use
                        latest_text = _translate_to_english(latest_text)
                        # Store it in the message for future use
                        if latest_msg:
                            latest_msg["text_en"] = latest_text
            except Exception:
                latest_text = None

            incoming.append(
                {
                    "sessionId": sid,
                    "customerName": payload.get("customerName"),
                    "topic": payload.get("topic"),
                    "summary": summary_obj,
                    "summaryText": (summary_obj or {}).get("summaryText"),
                    "latest": latest_text,
                    "createdAt": payload.get("createdAt"),
                }
            )
    
    # Also check database for transferred chats without agent_id
    try:
        from models.support_management import ChatSessions
        db_chats = ChatSessions.query.filter(
            ChatSessions.status == "transferred",
            ChatSessions.agent_id.is_(None)
        ).all()
        for record in db_chats:
            # Skip if already in incoming list
            if any(item["sessionId"] == record.session_uuid for item in incoming):
                continue
            # Load from database if not in memory
            user = _get_current_user()
            db_payload = _serialize_db_session(record.session_uuid, user, allow_agent=True)
            if db_payload:
                # Load into memory
                sessions[record.session_uuid] = {
                    "status": db_payload.get("status") or "transferred",
                    "language": db_payload.get("language"),
                    "messages": db_payload.get("messages", []),
                    "summary": db_payload.get("summary"),
                    "customerName": db_payload.get("customerName"),
                    "topic": db_payload.get("topic"),
                    "createdAt": db_payload.get("createdAt"),
                }
                summary_obj = db_payload.get("summary")
                latest_text = None
                try:
                    msgs = db_payload.get("messages", []) or []
                    for m in reversed(msgs):
                        role = (m.get("role") or "").lower()
                        if role not in ("agent", "system"):
                            latest_text = m.get("text") or m.get("content") or None
                            break
                    if latest_text:
                        latest_msg = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
                        if latest_msg and latest_msg.get("text_en"):
                            latest_text = latest_msg.get("text_en")
                        else:
                            latest_text = _translate_to_english(latest_text)
                            if latest_msg:
                                latest_msg["text_en"] = latest_text
                except Exception:
                    latest_text = None
                incoming.append({
                    "sessionId": record.session_uuid,
                    "customerName": db_payload.get("customerName"),
                    "topic": db_payload.get("topic"),
                    "summary": summary_obj,
                    "summaryText": (summary_obj or {}).get("summaryText") if summary_obj else None,
                    "latest": latest_text,
                    "createdAt": db_payload.get("createdAt"),
                })
    except Exception as e:
        current_app.logger.warning(f"Error loading chats from database: {e}")
    
    return jsonify({"incoming": incoming}), 200


@live_chat_bp.route("/agent/chats/assigned", methods=["GET"])
@jwt_required(optional=True)
def agent_chats_assigned():
    """Get all chats assigned to the current agent (status=accepted or active, agent_id=current agent)."""
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401
    
    agent_id = user.id
    assigned = []
    
    # Check in-memory sessions
    for sid, payload in sessions.items():
        payload_agent_id = payload.get("agentId") or payload.get("agent_id")
        status = payload.get("status", "").lower()
        if payload_agent_id == agent_id and status in ("accepted", "active"):
            summary_obj = payload.get("summary")
            latest_text = None
            try:
                msgs = payload.get("messages", []) or []
                for m in reversed(msgs):
                    role = (m.get("role") or "").lower()
                    if role not in ("agent", "system"):
                        latest_text = m.get("text") or m.get("content") or None
                        break
                if latest_text:
                    latest_msg = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
                    if latest_msg and latest_msg.get("text_en"):
                        latest_text = latest_msg.get("text_en")
                    else:
                        latest_text = _translate_to_english(latest_text)
            except Exception:
                latest_text = None
            
            assigned.append({
                "sessionId": sid,
                "customerName": payload.get("customerName"),
                "topic": payload.get("topic"),
                "summary": summary_obj,
                "summaryText": (summary_obj or {}).get("summaryText") if summary_obj else None,
                "latest": latest_text,
                "createdAt": payload.get("createdAt"),
                "status": status,
            })
    
    # Also check database
    try:
        from models.support_management import ChatSessions
        db_chats = ChatSessions.query.filter(
            ChatSessions.agent_id == agent_id,
            ChatSessions.status.in_(["accepted", "active"])
        ).all()
        for record in db_chats:
            if any(item["sessionId"] == record.session_uuid for item in assigned):
                continue
            db_payload = _serialize_db_session(record.session_uuid, user, allow_agent=True)
            if db_payload:
                if record.session_uuid not in sessions:
                    sessions[record.session_uuid] = {
                        "status": db_payload.get("status") or "accepted",
                        "language": db_payload.get("language"),
                        "messages": db_payload.get("messages", []),
                        "summary": db_payload.get("summary"),
                        "customerName": db_payload.get("customerName"),
                        "topic": db_payload.get("topic"),
                        "createdAt": db_payload.get("createdAt"),
                        "agentId": agent_id,
                        "agent_id": agent_id,
                    }
                summary_obj = db_payload.get("summary")
                latest_text = None
                try:
                    msgs = db_payload.get("messages", []) or []
                    for m in reversed(msgs):
                        role = (m.get("role") or "").lower()
                        if role not in ("agent", "system"):
                            latest_text = m.get("text") or m.get("content") or None
                            break
                    if latest_text:
                        latest_msg = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
                        if latest_msg and latest_msg.get("text_en"):
                            latest_text = latest_msg.get("text_en")
                        else:
                            latest_text = _translate_to_english(latest_text)
                except Exception:
                    latest_text = None
                assigned.append({
                    "sessionId": record.session_uuid,
                    "customerName": db_payload.get("customerName"),
                    "topic": db_payload.get("topic"),
                    "summary": summary_obj,
                    "summaryText": (summary_obj or {}).get("summaryText") if summary_obj else None,
                    "latest": latest_text,
                    "createdAt": db_payload.get("createdAt"),
                    "status": db_payload.get("status") or "accepted",
                })
    except Exception as e:
        current_app.logger.warning(f"Error loading assigned chats from database: {e}")
    
    return jsonify({"assigned": assigned}), 200


@live_chat_bp.route("/agent/chats/completed", methods=["GET"])
@jwt_required(optional=True)
def agent_chats_completed():
    """Get all chats completed by the current agent (status=ended, agent_id=current agent)."""
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401
    
    agent_id = user.id
    completed = []
    seen_session_ids = set()  # Track session IDs to prevent duplicates
    
    # First check in-memory sessions for recently ended chats
    for sid, payload in sessions.items():
        payload_agent_id = payload.get("agentId") or payload.get("agent_id")
        status = (payload.get("status") or "").lower()
        if payload_agent_id == agent_id and status == "ended":
            # Skip if we've already seen this session ID
            if sid in seen_session_ids:
                continue
            seen_session_ids.add(sid)
            
            summary_obj = payload.get("summary")
            latest_text = None
            try:
                msgs = payload.get("messages", []) or []
                for m in reversed(msgs):
                    role = (m.get("role") or "").lower()
                    if role not in ("agent", "system"):
                        latest_text = m.get("text") or m.get("content") or None
                        break
                if latest_text:
                    latest_msg = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
                    if latest_msg and latest_msg.get("text_en"):
                        latest_text = latest_msg.get("text_en")
                    else:
                        latest_text = _translate_to_english(latest_text)
            except Exception:
                latest_text = None
            
            completed.append({
                "sessionId": sid,
                "customerName": payload.get("customerName"),
                "topic": payload.get("topic"),
                "summary": summary_obj,
                "summaryText": (summary_obj or {}).get("summaryText") if summary_obj else None,
                "latest": latest_text,
                "createdAt": payload.get("createdAt"),
                "endedAt": None,  # Will be set from DB if available
                "status": "ended",
                "rating": payload.get("rating"),
            })
    
    # Check database for completed chats (ended chats are persisted to DB)
    try:
        from models.support_management import ChatSessions
        db_chats = ChatSessions.query.filter(
            ChatSessions.agent_id == agent_id,
            ChatSessions.status == "ended"
        ).order_by(ChatSessions.end_time.desc()).limit(50).all()
        
        for record in db_chats:
            # Skip if we've already added this session from in-memory
            if record.session_uuid in seen_session_ids:
                continue
            seen_session_ids.add(record.session_uuid)
            
            db_payload = _serialize_db_session(record.session_uuid, user, allow_agent=True)
            if db_payload:
                summary_obj = db_payload.get("summary")
                latest_text = None
                try:
                    msgs = db_payload.get("messages", []) or []
                    for m in reversed(msgs):
                        role = (m.get("role") or "").lower()
                        if role not in ("agent", "system"):
                            latest_text = m.get("text") or m.get("content") or None
                            break
                    if latest_text:
                        latest_msg = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
                        if latest_msg and latest_msg.get("text_en"):
                            latest_text = latest_msg.get("text_en")
                        else:
                            latest_text = _translate_to_english(latest_text)
                except Exception:
                    latest_text = None
                
                completed.append({
                    "sessionId": record.session_uuid,
                    "customerName": db_payload.get("customerName"),
                    "topic": db_payload.get("topic"),
                    "summary": summary_obj,
                    "summaryText": (summary_obj or {}).get("summaryText") if summary_obj else None,
                    "latest": latest_text,
                    "createdAt": db_payload.get("createdAt"),
                    "endedAt": int(record.end_time.timestamp() * 1000) if record.end_time else None,
                    "status": "ended",
                    "rating": record.rating,
                })
    except Exception as e:
        current_app.logger.warning(f"Error loading completed chats from database: {e}")
    
    return jsonify({"completed": completed}), 200


@live_chat_bp.route("/agent/accept", methods=["POST"])
@jwt_required(optional=True)
def agent_accept():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    agent_id = data.get("agentId")
    
    # If agent_id not provided, try to get from authenticated user
    if not agent_id:
        user = _get_current_user()
        if user and user.role == "agent":
            agent_id = user.id
        else:
            return jsonify({"error": "agentId is required"}), 400
    
    if not session_id:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    
    # Try to load from database if not in memory
    if session_id not in sessions:
        user = _get_current_user()
        db_payload = _serialize_db_session(session_id, user)
        if db_payload:
            sessions[session_id] = {
                "status": db_payload.get("status") or "transferred",
                "language": db_payload.get("language"),
                "messages": db_payload.get("messages", []),
                "summary": db_payload.get("summary"),
                "customerName": db_payload.get("customerName"),
                "topic": db_payload.get("topic"),
                "createdAt": db_payload.get("createdAt"),
            }
        else:
            return jsonify({"error": "Invalid or missing sessionId"}), 400
    
    payload = sessions[session_id]
    if payload.get("status") != "transferred":
        return jsonify({"error": "Session not in transferred state"}), 409
    
    # Check if already assigned to another agent
    existing_agent_id = payload.get("agentId") or payload.get("agent_id")
    if existing_agent_id and existing_agent_id != agent_id:
        return jsonify({"error": "This chat has already been accepted by another agent"}), 409
    payload["status"] = "accepted"
    if not payload.get("summary"):
        payload["summary"] = _generate_summary(payload)
    if not payload.get("greeted"):
        # Store the language that was active when this agent message was created
        current_lang = payload.get("language") or "en"
        payload.setdefault("messages", []).append(
            {
                "role": "agent",
                "text": (
                    "Hi, I'm a human support agent. I've reviewed the summary above. "
                    "I can help resolve this now — could you confirm the key detail I should check first "
                    "(for example, your order number or account email)?"
                ),
                "language": current_lang  # Store language at creation time
            }
        )
        payload["greeted"] = True
    if not payload.get("summaryMessageAdded") and payload.get("summary"):
        try:
            text = format_summary_text(payload["summary"])
            payload["messages"].append({"role": "system", "text": text, "agentOnly": True})
            payload["summaryMessageAdded"] = True
        except Exception:
            pass
    if agent_id:
        payload["agentId"] = agent_id
        payload["agent_id"] = agent_id  # Store both formats for compatibility
    # Ensure agent_id is set before persisting
    if not payload.get("agentId") and not payload.get("agent_id"):
        return jsonify({"error": "agentId is required"}), 400
    _persist_session_to_db(session_id, payload, None)
    # For agent view, translate customer messages to English in the returned transcript
    out_transcript = []
    try:
        for m in payload.get("messages", []) or []:
            role = (m.get("role") or "").lower()
            if role not in ("agent", "system"):
                # Use stored English translation if available, otherwise translate and cache
                t = m.get("text_en")  # Pre-translated English version
                if not t:
                    # Fallback: translate if not stored (for old messages)
                    t = m.get("text") or m.get("content") or ""
                    try:
                        t = _translate_to_english(t)
                        # Store the translation for future use
                        m["text_en"] = t
                    except Exception:
                        pass
                else:
                    t = t  # Use stored translation
                newm = dict(m)
                newm["text"] = t  # Use English translation for agent view
                out_transcript.append(newm)
            else:
                out_transcript.append(m)
    except Exception:
        out_transcript = payload.get("messages") or []

    return (
        jsonify(
            {
                "sessionId": session_id,
                "summary": payload.get("summary"),
                "summaryText": (payload.get("summary") or {}).get("summaryText"),
                "transcript": out_transcript,
                "customerName": payload.get("customerName"),
                "topic": payload.get("topic"),
            }
        ),
        200,
    )


@live_chat_bp.route("/agent/message", methods=["POST"])
def agent_message():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId") or request.args.get("sessionId")
    text = (data.get("message") or "").strip()
    if not session_id or session_id not in sessions:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    if not text:
        return jsonify({"error": "Message is required"}), 400
    payload = sessions[session_id]
    if payload.get("status") not in ("transferred", "accepted"):
        return jsonify({"error": "Session not ready for agent messaging"}), 409
    payload["status"] = "accepted"
    # Store the language that was active when this agent message was created
    current_lang = payload.get("language") or "en"
    payload.setdefault("messages", []).append({
        "role": "agent", 
        "text": text,
        "language": current_lang  # Store language at creation time
    })
    _persist_session_to_db(session_id, payload, None)
    return jsonify({"sessionId": session_id, "status": payload["status"], "transcript": payload.get("messages")}), 200


@live_chat_bp.route("/agent/end", methods=["POST"])
@jwt_required(optional=True)
def agent_end_chat():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    user = _get_current_user()
    
    if not session_id:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    
    # Try to load from database if not in memory
    if session_id not in sessions:
        if user:
            from models.support_management import ChatSessions
            record = ChatSessions.query.filter_by(session_uuid=session_id).first()
            if record:
                # Load agent_id from database record
                db_agent_id = record.agent_id
                # If record has an agent_id and it doesn't match current user, deny access
                if db_agent_id and db_agent_id != user.id:
                    return jsonify({"error": "You can only end chats assigned to you"}), 403
                db_payload = _serialize_db_session(session_id, user, allow_agent=True)
                if db_payload:
                    # Use agent_id from database record if available, otherwise use current user's id
                    final_agent_id = db_agent_id if db_agent_id else user.id
                    sessions[session_id] = {
                        "status": db_payload.get("status") or record.status or "accepted",
                        "language": db_payload.get("language"),
                        "messages": db_payload.get("messages", []),
                        "summary": db_payload.get("summary"),
                        "customerName": db_payload.get("customerName"),
                        "topic": db_payload.get("topic"),
                        "createdAt": db_payload.get("createdAt"),
                        "agentId": final_agent_id,
                        "agent_id": final_agent_id,
                        "user_id": record.user_id,  # CRITICAL: Store customer's user_id for persistence
                        "userId": record.user_id,
                    }
                else:
                    return jsonify({"error": "Invalid or missing sessionId"}), 400
            else:
                return jsonify({"error": "Invalid or missing sessionId"}), 400
        else:
            return jsonify({"error": "Authentication required"}), 401
    
    payload = sessions[session_id]
    
    # Verify that the current agent owns this chat
    if user:
        payload_agent_id = payload.get("agentId") or payload.get("agent_id")
        # Also check database if agent_id not in payload
        if not payload_agent_id:
            from models.support_management import ChatSessions
            record = ChatSessions.query.filter_by(session_uuid=session_id).first()
            if record and record.agent_id:
                payload_agent_id = record.agent_id
                payload["agentId"] = record.agent_id
                payload["agent_id"] = record.agent_id
        if payload_agent_id and payload_agent_id != user.id:
            return jsonify({"error": "You can only end chats assigned to you"}), 403
    
    closing_text = (data.get("message") or "Thanks for chatting with us today!").strip()
    rating_prompt = (data.get("ratingPrompt") or "Please rate our support from 1 (poor) to 5 (excellent).").strip()
    payload.setdefault("messages", [])
    current_lang = payload.get("language") or "en"
    if closing_text:
        payload["messages"].append({
            "role": "agent", 
            "text": closing_text,
            "language": current_lang  # Store language at creation time
        })
    payload["messages"].append({
        "role": "system", 
        "text": rating_prompt, 
        "agentOnly": False,
        "language": current_lang  # Store language at creation time
    })
    payload["status"] = "ended"
    payload["ratingPrompt"] = rating_prompt
    payload["pendingRating"] = True
    # CRITICAL: Ensure agent_id is set before persisting
    if user:
        payload["agentId"] = user.id
        payload["agent_id"] = user.id
    else:
        # If no user, try to get from existing payload or database
        existing_agent_id = payload.get("agentId") or payload.get("agent_id")
        if not existing_agent_id:
            from models.support_management import ChatSessions
            record = ChatSessions.query.filter_by(session_uuid=session_id).first()
            if record and record.agent_id:
                payload["agentId"] = record.agent_id
                payload["agent_id"] = record.agent_id
    
    # Persist to database - this is critical for completed chats to show up
    # Ensure payload has customer's user_id (not agent's ID) for persistence
    if not payload.get("user_id") and not payload.get("userId"):
        from models.support_management import ChatSessions
        record = ChatSessions.query.filter_by(session_uuid=session_id).first()
        if record:
            payload["user_id"] = record.user_id
            payload["userId"] = record.user_id
    # Pass None as user so it uses user_id from payload (customer's ID), not agent's ID
    # The agent_id is already set in the payload above
    _persist_session_to_db(session_id, payload, None)
    
    # CRITICAL: Also ensure the database record has the correct agent_id and status
    # This is essential for the completed chats to show up
    try:
        from models.support_management import ChatSessions
        record = ChatSessions.query.filter_by(session_uuid=session_id).first()
        if record:
            # Set agent_id - prioritize current user, then payload, then existing record
            if user:
                record.agent_id = user.id
            elif payload.get("agentId"):
                record.agent_id = payload.get("agentId")
            elif payload.get("agent_id"):
                record.agent_id = payload.get("agent_id")
            # If still no agent_id, this is an error - log it
            if not record.agent_id:
                current_app.logger.error(f"Warning: Ending chat {session_id} but no agent_id found!")
            
            record.status = "ended"
            if record.end_time is None:
                record.end_time = ist_now()
            db.session.add(record)
            db.session.commit()
            current_app.logger.info(f"Chat {session_id} ended by agent {record.agent_id}")
    except Exception as e:
        current_app.logger.error(f"Error updating agent_id in database for ended chat {session_id}: {e}")
        db.session.rollback()
    
    return jsonify({"sessionId": session_id, "status": payload["status"], "transcript": payload.get("messages")}), 200


@live_chat_bp.route("/agent/transcript", methods=["GET"])
def agent_transcript():
    session_id = request.args.get("sessionId")
    if not session_id or session_id not in sessions:
        return jsonify({"error": "Invalid or missing sessionId"}), 400
    payload = sessions[session_id]
    if payload.get("status") == "transferred" and not payload.get("summary"):
        try:
            payload["summary"] = _generate_summary(payload)
        except Exception:
            pass
    # For agent view, ALL messages must be in English
    # Translate customer messages and assistant/bot messages to English
    out_transcript = []
    try:
        for m in payload.get("messages", []) or []:
            role = (m.get("role") or "").lower()
            original_text = m.get("text") or m.get("content") or ""
            
            # For customer messages (user role), use stored English translation
            if role == "user":
                t = m.get("text_en")  # Pre-translated English version
                if not t:
                    # Fallback: translate if not stored (for old messages)
                    t = original_text
                    try:
                        t = _translate_to_english(t)
                        # Store the translation for future use
                        m["text_en"] = t
                    except Exception:
                        pass
                newm = dict(m)
                newm["text"] = t  # Use English translation for agent view
                out_transcript.append(newm)
            # For assistant/bot messages, translate to English if not already in English
            elif role in ("assistant", "bot"):
                # Check if message is already in English
                try:
                    detected_lang = _detect_language(original_text)
                    if detected_lang and not detected_lang.startswith("en"):
                        # Message is not in English, translate it
                        t = _translate_to_english(original_text)
                        newm = dict(m)
                        newm["text"] = t  # Use English translation for agent view
                        out_transcript.append(newm)
                    else:
                        # Already in English, use as-is
                        out_transcript.append(m)
                except Exception:
                    # If detection fails, try to translate anyway
                    try:
                        t = _translate_to_english(original_text)
                        newm = dict(m)
                        newm["text"] = t
                        out_transcript.append(newm)
                    except Exception:
                        # If translation fails, use original
                        out_transcript.append(m)
            # For agent and system messages, use as-is (they should already be in English)
            else:
                out_transcript.append(m)
    except Exception:
        out_transcript = payload.get("messages", [])

    sentiment = _compute_sentiment(payload.get("messages", []))
    return (
        jsonify(
            {
                "sessionId": session_id,
                "status": payload.get("status"),
                "summary": payload.get("summary"),
                "summaryText": (payload.get("summary") or {}).get("summaryText"),
                "transcript": out_transcript,
                "customerName": payload.get("customerName"),
                "topic": payload.get("topic"),
                "sentiment": sentiment,
            }
        ),
        200,
    )

