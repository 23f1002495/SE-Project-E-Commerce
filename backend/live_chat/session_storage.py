"""Ephemeral in-memory conversation storage for live chat sessions."""

from __future__ import annotations

import uuid
from typing import Any, Dict


_CONVERSATIONS: Dict[str, Dict[str, Any]] = {}


def _ensure_conversation(conversation_id: str, user_id: int | None = None) -> Dict[str, Any]:
    convo = _CONVERSATIONS.get(conversation_id)
    if convo is None:
        convo = {"user_id": user_id, "messages": [], "state": {}}
        _CONVERSATIONS[conversation_id] = convo
    else:
        if convo.get("user_id") is None and user_id is not None:
            convo["user_id"] = user_id
    convo.setdefault("messages", [])
    convo.setdefault("state", {})
    return convo


def get_conversation(conversation_id: str, user_id: int) -> Dict[str, Any] | None:
    convo = _CONVERSATIONS.get(conversation_id)
    if convo is None:
        return None
    if convo.get("user_id") not in (None, user_id):
        return None
    return convo


def append_message(conversation_id: str, message: Dict[str, Any], *, user_id: int) -> Dict[str, Any]:
    convo = _ensure_conversation(conversation_id, user_id)
    entry = dict(message)
    entry.setdefault("role", message.get("role", "user"))
    entry["id"] = entry.get("id") or str(uuid.uuid4())
    convo["messages"].append(entry)
    return entry


def get_conversation_state(conversation_id: str, user_id: int) -> Dict[str, Any]:
    convo = get_conversation(conversation_id, user_id)
    if convo is None:
        return {}
    return convo.get("state", {})


def update_conversation_state(conversation_id: str, user_id: int, state_update: Dict[str, Any] | None) -> None:
    if not state_update:
        return
    convo = _ensure_conversation(conversation_id, user_id)
    convo.setdefault("state", {}).update(state_update)


def reset_conversations() -> None:
    """Testing helper to clear all in-memory conversations."""
    _CONVERSATIONS.clear()


__all__ = [
    "append_message",
    "get_conversation",
    "get_conversation_state",
    "update_conversation_state",
    "reset_conversations",
]


