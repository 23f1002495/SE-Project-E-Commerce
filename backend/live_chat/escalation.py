"""Natural escalation and summarization helpers for live chat."""

from __future__ import annotations
from typing import Any, Dict, List


def looks_like_escalation_text(text: str) -> bool:
    """Check if text appears to be an escalation request.
    
    This is used only for filtering messages in summaries, not for escalation decisions.
    The AI handles actual escalation detection naturally.
    """
    return False


def build_summary(session_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Build a structured summary from session data.
    
    This is a fallback when AI summarization is unavailable.
    """
    messages = session_payload.get("messages", [])
    user_msgs = [m.get("text", "") for m in messages if m.get("role") == "user"]
    
    if not user_msgs:
        return {
            "issue": "Customer inquiry",
            "recentMessages": [],
            "nextActions": ["Review conversation and respond appropriately"],
            "summaryText": "Customer inquiry pending review",
        }
    
    # Simple fallback summary
    issue = user_msgs[0][:120] if user_msgs else "Customer inquiry"
    recent = [m[:100] for m in user_msgs[-3:] if m]
    
    return {
        "issue": issue,
        "recentMessages": recent,
        "nextActions": ["Review conversation and respond appropriately"],
        "summaryText": f"Customer inquiry: {issue}",
    }


def format_summary_text(summary: Dict[str, Any]) -> str:
    """Format summary as natural text for agent display."""
    if not summary or not isinstance(summary, dict):
        return "Summary: Customer inquiry pending review."
    
    # Use summary_text if available (comprehensive summary from AI)
    summary_text = summary.get("summaryText") or summary.get("summary_text")
    if summary_text and summary_text.strip():
        # If we have a good AI-generated summary, use it
        return str(summary_text).strip()
    
    # Fallback to structured format if summary_text is not available
    issue = summary.get("issue", "Customer inquiry")
    recent = summary.get("recentMessages", [])
    actions = summary.get("nextActions", [])
    
    parts = [f"Summary: {issue}"]
    
    if recent:
        recent_text = " / ".join([str(r)[:100] for r in recent[:3]])
        parts.append(f"Customer mentioned: {recent_text}")
    
    if actions:
        actions_text = "; ".join([str(a)[:100] for a in actions[:3]])
        parts.append(f"Next steps: {actions_text}")
    
    return ". ".join(parts) + "."


__all__ = ["build_summary", "format_summary_text", "looks_like_escalation_text"]
