"""Conversation memory management using LangChain for policy chat."""

from __future__ import annotations

from typing import Dict, Optional
import logging

try:
    from langchain.memory import ConversationBufferMemory
    from langchain.schema import HumanMessage, AIMessage
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    logging.getLogger(__name__).warning('langchain not available, falling back to simple memory')


class ConversationMemoryManager:
    """Manages conversation memory per session using LangChain."""
    
    def __init__(self):
        self._memories: Dict[str, ConversationBufferMemory] = {}
    
    def get_memory(self, session_id: str) -> Optional[ConversationBufferMemory]:
        """Get or create conversation memory for a session."""
        if not LANGCHAIN_AVAILABLE:
            return None
        
        session_id = session_id.strip() if session_id else ""
        if not session_id:
            return None
        
        if session_id not in self._memories:
            self._memories[session_id] = ConversationBufferMemory(
                return_messages=True,
                memory_key="chat_history",
                output_key="answer"
            )
        
        return self._memories[session_id]
    
    def add_message(self, session_id: str, role: str, content: str) -> None:
        """Add a message to the conversation memory."""
        if not LANGCHAIN_AVAILABLE:
            return
        
        memory = self.get_memory(session_id)
        if memory:
            if role.lower() in ["user", "agent", "human"]:
                memory.chat_memory.add_user_message(content)
            elif role.lower() in ["assistant", "ai", "bot"]:
                memory.chat_memory.add_ai_message(content)
    
    def load_history(self, session_id: str, history: list) -> None:
        """Load conversation history into memory, avoiding duplicates."""
        if not LANGCHAIN_AVAILABLE:
            return
        
        memory = self.get_memory(session_id)
        if not memory or not history:
            return
        
        # Get existing messages to avoid duplicates
        existing_messages = memory.chat_memory.messages if memory.chat_memory.messages else []
        existing_contents = set()
        for msg in existing_messages:
            if hasattr(msg, 'content'):
                existing_contents.add(msg.content.strip().lower())
        
        # Add new messages
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", msg.get("text", "")).strip()
            if content and content.lower() not in existing_contents:
                self.add_message(session_id, role, content)
                existing_contents.add(content.lower())
    
    def get_conversation_context(self, session_id: str) -> str:
        """Get formatted conversation context from memory."""
        if not LANGCHAIN_AVAILABLE:
            return ""
        
        memory = self.get_memory(session_id)
        if not memory:
            return ""
        
        try:
            messages = memory.chat_memory.messages
            if not messages:
                return ""
            
            # Use last 25 messages for context
            messages_to_use = messages[-25:] if len(messages) > 25 else messages
            
            # Build context
            context_lines = []
            for msg in messages_to_use:
                if isinstance(msg, HumanMessage):
                    context_lines.append(f"AGENT: {msg.content}")
                elif isinstance(msg, AIMessage):
                    context_lines.append(f"ASSISTANT: {msg.content}")
                elif hasattr(msg, 'content'):
                    role = "AGENT" if hasattr(msg, 'type') and msg.type == "human" else "ASSISTANT"
                    context_lines.append(f"{role}: {msg.content}")
            
            if context_lines:
                context_text = "\n\n" + "="*80 + "\n"
                context_text += "PREVIOUS CONVERSATION HISTORY:\n"
                context_text += "="*80 + "\n"
                context_text += "\n".join(context_lines)
                context_text += "\n" + "="*80 + "\n"
                return context_text
        except Exception as e:
            logging.getLogger(__name__).warning(f"Error getting conversation context: {e}")
        
        return ""
    
    def clear_memory(self, session_id: str) -> None:
        """Clear conversation memory for a session."""
        if session_id in self._memories:
            del self._memories[session_id]


# Global memory manager instance
_memory_manager = ConversationMemoryManager()


def get_memory_manager() -> ConversationMemoryManager:
    """Get the global memory manager instance."""
    return _memory_manager

