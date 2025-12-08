"""RAG service for policy chat using FAISS and Gemini."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np
from dotenv import load_dotenv
from PyPDF2 import PdfReader  # type: ignore
from sentence_transformers import SentenceTransformer

# Python 3.9 compatibility for google.generativeai
import importlib.metadata as std_metadata
if not hasattr(std_metadata, "packages_distributions"):
    try:
        import importlib_metadata as backport  # type: ignore
        std_metadata.packages_distributions = backport.packages_distributions  # type: ignore[attr-defined]
    except Exception:
        def _noop_packages_distributions(*_args, **_kwargs):
            return {}
        std_metadata.packages_distributions = _noop_packages_distributions  # type: ignore[attr-defined]

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

# Configuration
DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 200
DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
DEFAULT_LLM_MODEL = "gemini-2.0-flash-exp"


@dataclass
class ChunkMetadata:
    """Metadata for a text chunk from the PDF."""
    text: str
    page: int


class PolicyRAGService:
    """RAG service for policy document using FAISS and Gemini."""
    
    def __init__(self, pdf_path: Path):
        """Initialize the RAG service with a PDF path."""
        self.pdf_path = pdf_path
        self.base_dir = Path(__file__).resolve().parent
        self.index_dir = self.base_dir / ".vector_store"
        self.index_dir.mkdir(parents=True, exist_ok=True)
        
        self.index_path = self.index_dir / "index.faiss"
        self.chunks_path = self.index_dir / "chunks.json"
        self.config_path = self.index_dir / "config.json"
        
        # Configuration
        self.chunk_size = DEFAULT_CHUNK_SIZE
        self.chunk_overlap = DEFAULT_CHUNK_OVERLAP
        self.embedding_model_name = DEFAULT_EMBEDDING_MODEL
        self.llm_model = DEFAULT_LLM_MODEL
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer(self.embedding_model_name)
        
        # Build or load index - CRITICAL: This creates vector DB if it doesn't exist
        self._ensure_index()
        
        # Load chunks
        with open(self.chunks_path, "r", encoding="utf-8") as fh:
            self.chunks: List[ChunkMetadata] = [
                ChunkMetadata(**chunk) for chunk in json.load(fh)
            ]
        
        # Load FAISS index
        self.index = faiss.read_index(str(self.index_path))
    
    def _ensure_index(self) -> None:
        """Ensure the FAISS index exists and is up to date - creates if doesn't exist."""
        pdf_mtime = os.path.getmtime(self.pdf_path) if self.pdf_path.exists() else 0
        
        needs_rebuild = (
            not self.index_path.exists() or
            not self.chunks_path.exists() or
            not self.config_path.exists()
        )
        
        if not needs_rebuild:
            config = self._read_config()
            stored_mtime = config.get("pdf_mtime", 0)
            if stored_mtime != pdf_mtime:
                needs_rebuild = True
        
        if needs_rebuild:
            import logging
            logging.getLogger(__name__).info("Building FAISS vector database from PDF...")
            self._build_index(pdf_mtime)
            logging.getLogger(__name__).info(f"FAISS vector database created with {len(self.chunks) if hasattr(self, 'chunks') else 'N/A'} chunks")
    
    def _read_config(self) -> Dict[str, Any]:
        """Read configuration from file."""
        if not self.config_path.exists():
            return {}
        with open(self.config_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    
    def _write_config(self, config: Dict[str, Any]) -> None:
        """Write configuration to file."""
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(config, fh, indent=2)
    
    def _extract_chunks(self) -> List[ChunkMetadata]:
        """Extract text chunks from PDF."""
        reader = PdfReader(str(self.pdf_path))
        chunks: List[ChunkMetadata] = []
        
        for page_num, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            
            # Split into sentences
            sentences = re.split(r'[.!?]+\s+', text)
            current_chunk = []
            current_length = 0
            
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue
                
                words = sentence.split()
                sentence_length = len(words)
                
                # If adding this sentence exceeds chunk size, save current chunk
                if current_length + sentence_length > self.chunk_size and current_chunk:
                    chunk_text = " ".join(current_chunk).strip()
                    if chunk_text:
                        chunks.append(ChunkMetadata(text=chunk_text, page=page_num))
                    
                    # Start new chunk with overlap
                    overlap_words = int(self.chunk_overlap * 0.5)
                    current_chunk = current_chunk[-overlap_words:] if len(current_chunk) > overlap_words else current_chunk
                    current_length = sum(len(s.split()) for s in current_chunk)
                
                current_chunk.append(sentence)
                current_length += sentence_length
            
            # Add remaining chunk
            if current_chunk:
                chunk_text = " ".join(current_chunk).strip()
                if chunk_text:
                    chunks.append(ChunkMetadata(text=chunk_text, page=page_num))
        
        if not chunks:
            raise ValueError("No text chunks extracted from PDF")
        
        return chunks
    
    def _build_index(self, pdf_mtime: float) -> None:
        """Build FAISS index from PDF chunks."""
        # Extract chunks
        chunks = self._extract_chunks()
        
        # Generate embeddings
        texts = [chunk.text for chunk in chunks]
        embeddings = self.embedding_model.encode(texts, show_progress_bar=True)
        
        # Create FAISS index
        dimension = embeddings.shape[1]
        index = faiss.IndexFlatL2(dimension)
        index.add(embeddings.astype('float32'))
        
        # Save index
        faiss.write_index(index, str(self.index_path))
        
        # Save chunks
        chunks_data = [{"text": chunk.text, "page": chunk.page} for chunk in chunks]
        with open(self.chunks_path, "w", encoding="utf-8") as fh:
            json.dump(chunks_data, fh, indent=2, ensure_ascii=False)
        
        # Save config
        self._write_config({
            "pdf_mtime": pdf_mtime,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "embedding_model": self.embedding_model_name,
            "num_chunks": len(chunks)
        })
    
    def _search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """Search for relevant chunks using FAISS."""
        # Generate query embedding
        query_embedding = self.embedding_model.encode([query], show_progress_bar=False)
        
        # Search in FAISS
        distances, indices = self.index.search(query_embedding.astype('float32'), min(top_k, len(self.chunks)))
        
        # Build results
        results = []
        for idx, distance in zip(indices[0], distances[0]):
            if idx < len(self.chunks):
                chunk = self.chunks[idx]
                results.append({
                    "text": chunk.text,
                    "page": chunk.page,
                    "score": float(1.0 / (1.0 + distance))  # Convert distance to similarity score
                })
        
        return results
    
    def answer(
        self,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        conversation_context: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Answer a question using RAG with conversation context."""
        if not question or not question.strip():
            # If no question provided, use conversation context to understand what's needed
            if conversation_history:
                # Use the last assistant message or a general query based on context
                last_messages = [msg.get("content", "") for msg in conversation_history[-3:] if msg.get("content", "").strip()]
                if last_messages:
                    # Create a contextual query from recent conversation
                    contextual_query = "Continue the conversation based on the previous discussion."
                else:
                    contextual_query = "What information would be helpful about the policy?"
            else:
                contextual_query = "What information would be helpful about the policy?"
            
            # Get diverse policy chunks for general context
            diverse_chunks = [self.chunks[i].text for i in range(0, min(15, len(self.chunks)), max(1, len(self.chunks) // 15))] if self.chunks else []
            answer = self._generate_answer_with_ai(
                question=contextual_query,
                policy_contexts=diverse_chunks,
                conversation_history=conversation_history or [],
                conversation_context=conversation_context or ""
            )
            return {
                "answer": answer,
                "sources": []
            }
        
        question = question.strip()
        conversation_history = conversation_history or []
        
        # Intelligent semantic search strategy
        all_results = []
        seen_texts = set()
        
        # Primary strategy: Direct semantic search with the full question
        # This uses embedding similarity, not keywords - focus on most relevant results
        results = self._search(question, top_k=12)
        for result in results:
            text_key = result["text"][:200]
            if text_key not in seen_texts:
                all_results.append(result)
                seen_texts.add(text_key)
        
        # Secondary strategy: If conversation history exists, use it to enhance search
        # This helps find contextually relevant information
        if conversation_history:
            # Extract meaningful context from recent conversation
            recent_context = []
            for msg in conversation_history[-3:]:  # Use fewer messages
                content = msg.get("content", "").strip()
                if content and len(content) > 10:  # Only meaningful messages
                    recent_context.append(content)
            
            if recent_context:
                # Search with conversation context to find related policy sections
                context_query = " ".join(recent_context[-1:])  # Use only the most recent message
                context_results = self._search(context_query, top_k=8)
                for result in context_results:
                    text_key = result["text"][:200]
                    if text_key not in seen_texts:
                        all_results.append(result)
                        seen_texts.add(text_key)
        
        # Tertiary strategy: Add diverse chunks only if we have very few results
        if len(all_results) < 5:
            step = max(1, len(self.chunks) // 15)
            for i in range(0, min(15, len(self.chunks)), step):
                chunk = self.chunks[i]
                text_key = chunk.text[:200]
                if text_key not in seen_texts:
                    all_results.append({
                        "text": chunk.text,
                        "page": chunk.page,
                        "score": 0.02  # Lower score for diverse chunks
                    })
                    seen_texts.add(text_key)
        
        # Sort by relevance score (semantic similarity)
        all_results.sort(key=lambda x: x.get("score", 0), reverse=True)
        
        # Build context from most relevant results only - focus on quality over quantity
        # Use top 8-10 most relevant chunks to avoid information overload
        policy_contexts = [result["text"] for result in all_results[:10]]
        
        # ALWAYS generate answer using AI - no fallbacks
        try:
            answer = self._generate_answer_with_ai(
                question=question,
                policy_contexts=policy_contexts,
                conversation_history=conversation_history,
                conversation_context=conversation_context
            )
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Error generating answer: {e}", exc_info=True)
            # Last resort - try once more with diverse chunks
            if not policy_contexts:
                diverse_chunks = [self.chunks[i].text for i in range(0, min(20, len(self.chunks)), max(1, len(self.chunks) // 20))]
                answer = self._generate_answer_with_ai(
                    question=question,
                    policy_contexts=diverse_chunks,
                    conversation_history=conversation_history,
                    conversation_context=conversation_context
                )
            else:
                raise
        
        # Build sources
        sources = [
            {"page": result["page"], "text": result["text"][:300]}
            for result in all_results[:5]
        ]
        
        return {
            "answer": answer,
            "sources": sources
        }
    
    def _generate_answer_with_ai(
        self,
        question: str,
        policy_contexts: List[str],
        conversation_history: Optional[List[Dict[str, str]]] = None,
        conversation_context: Optional[str] = None
    ) -> str:
        """Generate answer using Gemini with policy context - intelligent and natural responses."""
        if not GEMINI_AVAILABLE:
            raise RuntimeError("Gemini AI is not available. Please install google-generativeai.")
        
        load_dotenv()
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY is not configured. Please set it in environment.")
        
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(self.llm_model)
        
        # Build policy context block - ALWAYS include policy information
        if policy_contexts:
            context_block = "\n\n".join([
                f"[Policy Information - Section {i+1}]:\n{ctx}"
                for i, ctx in enumerate(policy_contexts)
            ])
        else:
            # If no specific contexts, use diverse chunks from entire document
            step = max(1, len(self.chunks) // 20)
            diverse_chunks = [self.chunks[i].text for i in range(0, min(20, len(self.chunks)), step)]
            context_block = "\n\n".join([
                f"[Policy Information - Section {i+1}]:\n{ctx}"
                for i, ctx in enumerate(diverse_chunks)
            ])
        
        # Build conversation context intelligently - use recent context only
        conv_context = ""
        if conversation_context:
            # Use only the most recent part of the context
            conv_lines = conversation_context.split('\n')
            # Take last 15-20 lines for context
            conv_context = '\n'.join(conv_lines[-20:]) if len(conv_lines) > 20 else conversation_context
        elif conversation_history:
            history_lines = []
            # Use only recent conversation (last 8-10 exchanges) for context
            for msg in conversation_history[-10:]:
                role = msg.get("role", "user")
                content = msg.get("content", "").strip()
                if content:
                    if role in ["user", "agent", "human"]:
                        history_lines.append(f"AGENT: {content}")
                    elif role in ["assistant", "ai", "bot"]:
                        history_lines.append(f"ASSISTANT: {content}")
            if history_lines:
                conv_context = "\n\nPREVIOUS CONVERSATION:\n" + "\n".join(history_lines) + "\n"
        
        # Build intelligent, natural prompt that emphasizes concise, focused responses
        prompt = f"""You are an expert policy assistant helping a human agent understand policy information to assist their customer. Your role is to analyze policy documents and provide clear, concise, and directly relevant guidance.

{conv_context}

Current question from the agent: "{question}"

POLICY INFORMATION FROM DOCUMENT:
{context_block}

Your task:
1. Analyze the policy information above to find what directly addresses the agent's question
2. Synthesize and summarize the relevant information - do not list everything, only what's needed
3. Provide a concise, focused response that directly answers the question
4. If the policy mentions specific procedures or steps relevant to the question, include them briefly
5. Use conversation history to understand context and references (like "it", "this", "that")
6. Be conversational and natural, but keep responses brief and to the point
7. If the policy doesn't have specific information, say so briefly and mention what general guidance exists
8. Format as plain text (no markdown like **, *, #, or code blocks)
9. CRITICAL: Keep your response concise - typically 2-4 sentences, or 3-5 sentences for complex topics. Do not dump all policy content - synthesize and respond intelligently.

Think about what the agent actually needs to know, then provide a brief, focused answer.

Your response:"""
        
        # Generate response with optimal settings for concise, intelligent output
        try:
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.2,  # Lower temperature for more focused, consistent responses
                    top_p=0.9,
                    top_k=30,
                    max_output_tokens=500  # Limit tokens to encourage concise responses
                )
            )
            
            if response.candidates and response.text:
                answer = response.text.strip()
                
                # Clean up markdown formatting while preserving readability
                answer = re.sub(r'\*\*([^*]+)\*\*', r'\1', answer)
                answer = re.sub(r'\*([^*]+)\*', r'\1', answer)
                answer = re.sub(r'#+\s*', '', answer)
                answer = re.sub(r'```[\s\S]*?```', '', answer)
                answer = re.sub(r'`([^`]+)`', r'\1', answer)
                answer = re.sub(r'\n{3,}', '\n\n', answer)  # Normalize excessive line breaks
                
                return answer
            else:
                raise ValueError("Empty response from AI")
                    
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Error generating answer: {e}", exc_info=True)
            raise RuntimeError(f"Failed to generate answer: {str(e)}")


# Global service instance
_policy_service: Optional[PolicyRAGService] = None


def get_policy_service() -> PolicyRAGService:
    """Get or create the global policy service instance. Creates vector DB if it doesn't exist."""
    global _policy_service
    
    if _policy_service is None:
        # Find PDF file
        pdf_file = next(Path(__file__).resolve().parent.glob("*.pdf"), None)
        if pdf_file is None:
            raise FileNotFoundError("Policy PDF not found in policy_chat directory.")
        
        # This will automatically create vector DB if it doesn't exist
        _policy_service = PolicyRAGService(pdf_file)
    
    return _policy_service

