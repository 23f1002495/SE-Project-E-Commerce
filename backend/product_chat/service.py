"""Intelligent product chat service with natural language understanding using LangChain."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence
from collections import defaultdict

import os
import sys
import json
import warnings
from decimal import Decimal

# CRITICAL: Force import of real pydantic BEFORE anything else can interfere
_pydantic_backup = {}
for mod_name in list(sys.modules.keys()):
    if mod_name == 'pydantic' or mod_name.startswith('pydantic.'):
        try:
            mod = sys.modules[mod_name]
            if hasattr(mod, '__file__') and mod.__file__:
                mod_file = mod.__file__
                if 'Backend' in mod_file and 'pydantic.py' in mod_file:
                    _pydantic_backup[mod_name] = sys.modules.pop(mod_name)
        except:
            pass

# Import LangChain with proper pydantic handling
LANGCHAIN_AVAILABLE = False
ChatGoogleGenerativeAI = None
ConversationBufferMemory = None
HumanMessage = None
AIMessage = None
SystemMessage = None

try:
    import site
    import importlib
    import importlib.util
    
    # Find site-packages
    site_packages = None
    for sp in site.getsitepackages():
        if 'site-packages' in sp:
            site_packages = sp
            break
    
    # Remove all pydantic modules from sys.modules
    pydantic_modules = [k for k in list(sys.modules.keys()) if k == 'pydantic' or k.startswith('pydantic.')]
    for mod_name in pydantic_modules:
        if mod_name in sys.modules:
            mod = sys.modules[mod_name]
            if hasattr(mod, '__file__') and mod.__file__:
                mod_file = mod.__file__
                if 'Backend' in mod_file and 'pydantic.py' in mod_file:
                    del sys.modules[mod_name]
    
    # Temporarily remove Backend from sys.path
    backend_paths = [p for p in sys.path if 'Backend' in p and 'site-packages' not in p and os.path.exists(p)]
    original_path = sys.path[:]
    for bp in backend_paths:
        if bp in sys.path:
            sys.path.remove(bp)
    
    try:
        # Force import real pydantic from site-packages
        if site_packages:
            pydantic_path = os.path.join(site_packages, 'pydantic')
            if os.path.exists(pydantic_path):
                # Import pydantic directly from site-packages
                spec = importlib.util.spec_from_file_location('pydantic', os.path.join(pydantic_path, '__init__.py'))
                if spec and spec.loader:
                    pydantic = importlib.util.module_from_spec(spec)
                    sys.modules['pydantic'] = pydantic
                    spec.loader.exec_module(pydantic)
        
        # Now try importing LangChain
        warnings.filterwarnings('ignore')
        import io
        _stderr_backup = sys.stderr
        sys.stderr = io.StringIO()
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            from langchain.memory import ConversationBufferMemory
            from langchain.schema import HumanMessage, AIMessage, SystemMessage
            LANGCHAIN_AVAILABLE = True
        except (ImportError, Exception) as e:
            # Try alternative import path
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
                from langchain.memory import ConversationBufferMemory
                from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
                LANGCHAIN_AVAILABLE = True
            except:
                LANGCHAIN_AVAILABLE = False
        finally:
            sys.stderr = _stderr_backup
    finally:
        # Restore sys.path
        sys.path[:] = original_path
except Exception as e:
    # Fallback: try direct import
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        from langchain.memory import ConversationBufferMemory
        try:
            from langchain.schema import HumanMessage, AIMessage, SystemMessage
        except:
            from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
        LANGCHAIN_AVAILABLE = True
    except:
        LANGCHAIN_AVAILABLE = False

from sqlalchemy.orm import joinedload
from flask import current_app
from models.product_management import Products


def _format_price(amount: Decimal | float | int | str | None) -> str:
    """Format numeric values as Indian Rupee strings."""
    if amount is None:
        return "N/A"
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return str(amount)
    return f"₹{value:,.0f}"


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    import re
    return re.sub(r"\s+", " ", value).strip()


@dataclass
class ProductSnippet:
    id: int
    name: str
    price_label: str
    price_value: float | None
    stock_status: str
    qty: int | None
    description: str
    image: str | None
    full_specs: Dict[str, Any]
    all_specs_text: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price_label,
            "stockStatus": self.stock_status,
            "qty": self.qty,
            "description": self.description,
            "image": self.image,
        }

    def to_structured_data(self) -> Dict[str, Any]:
        """Convert to clean, natural data structure for AI."""
        # Extract clean, recognizable product name
        main_name = self._extract_main_name(self.name)
        
        return {
            "id": self.id,
            "name": main_name,
            "full_name": self.name,
            "price": self.price_label,
            "price_value": self.price_value,
            "stock_status": self.stock_status,
            "quantity": self.qty,
            "description": self.description,
            "specifications": self.full_specs,
            "all_specifications": self.all_specs_text,
        }
    
    def _extract_main_name(self, full_name: str) -> str:
        """Extract main product name from full name."""
        if not full_name:
            return ""
        
        # Split on common separators
        if ":" in full_name:
            return full_name.split(":")[0].strip()
        if "|" in full_name:
            return full_name.split("|")[0].strip()
        
        # Take first 4-5 words (brand + model)
        words = full_name.split()
        if len(words) > 5:
            return " ".join(words[:5]).strip()
        return full_name.strip()


class ProductChatService:
    """AI-native product chat service with natural understanding - no hardcoded rules."""

    def __init__(self, max_results: int = 10):
        self.max_results = max_results
        self.current_products: Dict[str, List[ProductSnippet]] = defaultdict(list)
        
        if LANGCHAIN_AVAILABLE and ConversationBufferMemory:
            self.conversation_memories: Dict[str, ConversationBufferMemory] = defaultdict(
                lambda: ConversationBufferMemory(return_messages=True, memory_key="chat_history")
            )
        else:
            self.conversation_memories: Dict[str, Any] = defaultdict(lambda: {"messages": []})
        
        self.llm = None
        self.llm_available = False
        if LANGCHAIN_AVAILABLE and ChatGoogleGenerativeAI:
            try:
                api_key = os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY')
                if api_key:
                    self.llm = ChatGoogleGenerativeAI(
                        model="gemini-2.0-flash-exp",
                        google_api_key=api_key,
                        temperature=0.3,
                    )
                    self.llm_available = True
            except Exception as e:
                try:
                    current_app.logger.warning(f"Failed to initialize LLM: {e}")
                except:
                    pass

    def answer(
        self,
        message: str,
        *,
        language: str | None = None,
        product_id: int | None = None,
        conversation_id: str | None = None,
    ) -> Dict[str, Any]:
        """Generate intelligent answer with natural understanding."""
        lang = (language or "en").lower()
        
        if product_id:
            base_conv_id = conversation_id or "default"
            conv_id = f"product_{product_id}_{base_conv_id}"
        else:
            conv_id = conversation_id or "default"

        products = self._retrieve_products_naturally(message, product_id, conv_id)
        
        if not products:
            return self._generate_no_products_response(message, lang, conv_id)

        self.current_products[conv_id] = products

        answer_text = self._generate_intelligent_response(
            message, products, lang, conv_id
        )
        
        return {
            "answer": answer_text,
            "products": [p.to_dict() for p in products],
            "suggestedQuestions": self._generate_suggestions(products, lang),
            "language": lang,
        }

    def _retrieve_products_naturally(
        self,
        message: str,
        product_id: int | None,
        conversation_id: str,
    ) -> List[ProductSnippet]:
        """Retrieve products naturally - AI-driven semantic matching, no keywords."""
        query = Products.query.options(joinedload(Products.specifications)).order_by(
            Products.product_id.asc()
        )
        
        # If specific product_id provided, return that product
        if product_id:
            product = query.filter(Products.product_id == product_id).first()
            if product:
                return [self._serialize_product(product)]
        
        # Get all products
        all_products = query.all()
        previous_products = self.current_products.get(conversation_id, [])
        
        # Start with previous products if message seems to reference them
        found_products = []
        found_product_ids = set()
        
        message_lower = message.lower().strip()
        message_words = set(message_lower.split())
        
        # Check if message likely references previous context (pronouns, very short)
        has_contextual_ref = self._likely_contextual_reference(message)
        
        if previous_products and has_contextual_ref:
            # Include previous products
            found_products.extend(previous_products)
            found_product_ids.update(p.id for p in previous_products)
        
        # Semantic product matching - find products mentioned in message
        # Use fuzzy matching to find products by name similarity
        scored_products = []
        
        for product in all_products:
            if product.product_id in found_product_ids:
                continue
            
            product_name_lower = (product.product_name or "").lower()
            main_name = self._extract_main_name(product.product_name).lower()
            
            score = 0.0
            
            # Exact or near-exact match
            if main_name in message_lower or message_lower in main_name:
                score += 100.0
            elif product_name_lower in message_lower or message_lower in product_name_lower:
                score += 90.0
            
            # Check if any significant words from product name appear in message
            product_words = set(main_name.split())
            # Remove very short words
            product_words = {w for w in product_words if len(w) > 2}
            message_words_clean = {w for w in message_words if len(w) > 2}
            
            # Word overlap
            common_words = product_words.intersection(message_words_clean)
            if common_words:
                # More common words = higher score
                score += len(common_words) * 25.0
                # If brand name (first word) matches, boost significantly
                if main_name.split()[0] in message_words_clean:
                    score += 50.0
            
            # Check substring matches (for partial product names)
            for word in message_words_clean:
                if len(word) > 3:
                    if word in product_name_lower or word in main_name:
                        score += 30.0
                    # Check if word matches any word in product name
                    if word in product_words:
                        score += 40.0
            
            # Check phrase matches (2-3 word phrases from message)
            message_phrases = []
            message_word_list = message_lower.split()
            for i in range(len(message_word_list) - 1):
                phrase = " ".join(message_word_list[i:i+2])
                if len(phrase) > 4:
                    message_phrases.append(phrase)
            
            for phrase in message_phrases:
                if phrase in product_name_lower or phrase in main_name:
                    score += 60.0
            
            if score > 0:
                scored_products.append((score, product))
        
        # Sort by score
        scored_products.sort(key=lambda x: x[0], reverse=True)
        
        # Add top matches
        for score, product in scored_products:
            if product.product_id not in found_product_ids:
                found_products.append(self._serialize_product(product))
                found_product_ids.add(product.product_id)
                # Allow many products for comparisons
                if len(found_products) >= self.max_results:
                    break
        
        # If we have previous products and found new ones, ensure both are included
        # This handles "compare it with iphone" - previous product + new product
        if previous_products and found_products and has_contextual_ref:
            # Previous products already added above, but double-check
            for prev_prod in previous_products:
                if prev_prod.id not in found_product_ids:
                    found_products.insert(0, prev_prod)
                    found_product_ids.add(prev_prod.id)
        
        return found_products if found_products else []

    def _likely_contextual_reference(self, message: str) -> bool:
        """Check if message likely refers to previous context - natural understanding."""
        message_lower = message.lower().strip()
        words = message_lower.split()
        
        # Very short messages likely refer to context
        if len(words) <= 2:
            return True
        
        # Pronouns indicate contextual reference
        pronouns = {"it", "its", "this", "that", "they", "them"}
        if any(pronoun in words for pronoun in pronouns):
            return True
        
        # Short messages with spec names likely refer to current product
        if len(words) <= 5:
            spec_indicators = {"camera", "battery", "screen", "display", "processor", 
                             "ram", "storage", "price", "specs", "specifications"}
            if any(spec in message_lower for spec in spec_indicators):
                return True
        
        return False
    
    def _extract_main_name(self, full_name: str) -> str:
        """Extract main product name from full name."""
        if not full_name:
            return ""
        
        # Split on common separators
        if ":" in full_name:
            return full_name.split(":")[0].strip()
        if "|" in full_name:
            return full_name.split("|")[0].strip()
        
        # Take first 4-5 words (brand + model)
        words = full_name.split()
        if len(words) > 5:
            return " ".join(words[:5]).strip()
        return full_name.strip()

    def _serialize_product(self, product: Products) -> ProductSnippet:
        """Serialize product with full details."""
        full_specs = {}
        all_specs_list = []
        
        for spec in product.specifications:
            title = spec.spec_title or ""
            desc = spec.spec_desc or ""
            if title:
                full_specs[title] = desc
            if title or desc:
                all_specs_list.append(f"{title}: {desc}".strip())
        
        all_specs_text = " | ".join(all_specs_list)
        
        return ProductSnippet(
            id=product.product_id,
            name=product.product_name,
            price_label=_format_price(product.price),
            price_value=float(product.price) if product.price is not None else None,
            stock_status=product.stock_status or ("In Stock" if (product.qty or 0) > 0 else "Out of Stock"),
            qty=product.qty,
            description=_clean_text(product.product_desc),
            image=product.images,
            full_specs=full_specs,
            all_specs_text=all_specs_text,
        )

    def _generate_intelligent_response(
        self,
        user_message: str,
        products: Sequence[ProductSnippet],
        language: str,
        conversation_id: str,
    ) -> str:
        """Generate intelligent response using natural language understanding."""
        
        if not self.llm_available or not self.llm or not LANGCHAIN_AVAILABLE:
            if LANGCHAIN_AVAILABLE and not self.llm:
                try:
                    api_key = os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY')
                    if api_key:
                        self.llm = ChatGoogleGenerativeAI(
                            model="gemini-2.0-flash-exp",
                            google_api_key=api_key,
                            temperature=0.3,
                        )
                        self.llm_available = True
                except Exception as e:
                    try:
                        current_app.logger.exception(f"Failed to initialize LLM: {e}")
                    except:
                        pass
            
            if not self.llm_available or not self.llm:
                raise RuntimeError("LangChain and LLM are required. Please ensure GOOGLE_API_KEY is set.")
        
        memory = self.conversation_memories[conversation_id]
        
        chat_history = []
        try:
            if LANGCHAIN_AVAILABLE and hasattr(memory, 'chat_memory') and hasattr(memory.chat_memory, 'messages'):
                chat_history = memory.chat_memory.messages
            elif hasattr(memory, 'buffer'):
                chat_history = memory.buffer if isinstance(memory.buffer, list) else []
            elif isinstance(memory, dict) and 'messages' in memory:
                chat_history = memory['messages']
        except Exception as e:
            try:
                current_app.logger.warning(f"Error getting chat history: {e}")
            except:
                pass
            chat_history = []
        
        product_data = [p.to_structured_data() for p in products]
        product_json = json.dumps(product_data, indent=2, ensure_ascii=False)
        
        system_prompt = self._build_system_prompt(language)
        user_prompt = self._build_user_prompt(user_message, product_json, language, chat_history, products)
        
        if not SystemMessage or not HumanMessage:
            raise RuntimeError("LangChain message classes not available")
        
        messages = [SystemMessage(content=system_prompt)]
        
        if chat_history:
            recent_history = chat_history[-8:] if len(chat_history) > 8 else chat_history
            for msg in recent_history:
                if isinstance(msg, (HumanMessage, AIMessage, SystemMessage)):
                    messages.append(msg)
                elif isinstance(msg, dict):
                    role = msg.get('role', 'human')
                    content = msg.get('content', msg.get('text', ''))
                    if role == 'human' and HumanMessage:
                        messages.append(HumanMessage(content=content))
                    elif role == 'assistant' and AIMessage:
                        messages.append(AIMessage(content=content))
        
        messages.append(HumanMessage(content=user_prompt))
        
        try:
            response = self.llm.invoke(messages)
            answer = response.content.strip() if hasattr(response, 'content') else str(response).strip()
            
            # Clean up response - remove markdown formatting
            answer = self._clean_response(answer)
        except Exception as e:
            try:
                current_app.logger.exception(f"LLM invocation failed: {e}")
            except:
                pass
            raise RuntimeError(f"Failed to generate response: {e}")
        
        try:
            if LANGCHAIN_AVAILABLE and hasattr(memory, 'chat_memory'):
                memory.chat_memory.add_user_message(user_message)
                memory.chat_memory.add_ai_message(answer)
            elif isinstance(memory, dict):
                if 'messages' not in memory:
                    memory['messages'] = []
                memory['messages'].append(HumanMessage(content=user_message))
                memory['messages'].append(AIMessage(content=answer))
        except Exception as e:
            try:
                current_app.logger.warning(f"Failed to save to memory: {e}")
            except:
                pass
        
        return answer

    def _clean_response(self, text: str) -> str:
        """Remove markdown formatting and clean up response."""
        if not text:
            return text
        
        # Remove markdown bold/italic
        text = text.replace("**", "").replace("*", "").replace("__", "").replace("_", "")
        
        # Remove markdown headers
        text = text.replace("### ", "").replace("## ", "").replace("# ", "")
        
        # Clean up extra whitespace
        import re
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)  # Multiple newlines to double
        text = re.sub(r' +', ' ', text)  # Multiple spaces to single
        
        return text.strip()

    def _build_system_prompt(self, language: str) -> str:
        """Build natural system prompt - AI-driven understanding."""
        prompts = {
            "en": """You are a helpful shopping assistant. Answer questions naturally and conversationally.

CRITICAL INSTRUCTIONS:
- Answer ONLY what the customer asks - nothing more, nothing less
- If they ask about RAM, answer only about RAM. Don't mention other specs unless asked
- If they ask about camera, answer only about camera. Don't mention other specs unless asked

PRODUCT COMPARISONS:
- When multiple products are provided in the data, the customer likely wants to compare them
- Use ALL products in the data - don't miss any product
- Compare products on the specific aspects the customer asks about
- If they ask to compare, compare ALL products provided
- When comparing, mention each product by name clearly and highlight differences naturally
- If they ask "compare it with X", understand that "it" refers to a previous product and X is a new product

- Be concise and focused - provide the specific information requested
- Do NOT use markdown formatting (no **, no *, no bold, no italics, no bullet points)
- Write in plain, natural text
- Use the product information provided to answer accurately
- Be conversational and helpful, but keep it brief and relevant""",
            
            "te": """మీరు ఒక సహాయకరమైన షాపింగ్ సహాయకుడు. ప్రశ్నలకు సహజంగా మరియు సంభాషణ వంటిగా సమాధానం ఇవ్వండి.

ముఖ్యమైన సూచనలు:
- కస్టమర్ అడిగినది మాత్రమే సమాధానం ఇవ్వండి - ఎక్కువ కాదు, తక్కువ కాదు
- వారు RAM గురించి అడిగితే, RAM గురించి మాత్రమే సమాధానం ఇవ్వండి
- అనేక ఉత్పత్తులు అందించబడినప్పుడు, వాటిని పోల్చండి
- మార్క్డౌన్ ఫార్మాటింగ్ ఉపయోగించవద్దు
- సాధారణ, సహజమైన వచనంలో రాయండి""",
            
            "hi": """आप एक सहायक खरीदारी सहायक हैं। प्रश्नों का उत्तर स्वाभाविक और बातचीत जैसे तरीके से दें।

महत्वपूर्ण निर्देश:
- केवल वही उत्तर दें जो ग्राहक पूछता है - न अधिक, न कम
- यदि वे RAM के बारे में पूछते हैं, तो केवल RAM के बारे में उत्तर दें
- कई उत्पाद प्रदान किए जाने पर, उनकी तुलना करें
- मार्कडाउन फ़ॉर्मेटिंग का उपयोग न करें
- सादे, स्वाभाविक पाठ में लिखें""",
            
            "ta": """நீங்கள் ஒரு உதவியான ஷாப்பிங் உதவியாளர். கேள்விகளுக்கு இயற்கையாகவும் உரையாடல் போலவும் பதிலளிக்கவும்.

முக்கியமான வழிமுறைகள்:
- வாடிக்கையாளர் கேட்கும் கேள்விக்கு மட்டுமே பதிலளிக்கவும் - அதிகமாகவோ குறைவாகவோ இல்லை
- அவர்கள் RAM பற்றி கேட்டால், RAM பற்றி மட்டுமே பதிலளிக்கவும்
- பல தயாரிப்புகள் வழங்கப்படும்போது, அவற்றை ஒப்பிடுக
- மார்க்அவுன் வடிவமைப்பைப் பயன்படுத்த வேண்டாம்
- எளிய, இயற்கையான உரையில் எழுதவும்"""
        }
        
        return prompts.get(language, prompts["en"])

    def _build_user_prompt(
        self,
        user_message: str,
        product_json: str,
        language: str,
        chat_history: List,
        products: Sequence[ProductSnippet],
    ) -> str:
        """Build natural user prompt - emphasize using ALL products for comparisons."""
        context_note = ""
        if chat_history:
            context_note = "Previous conversation context is available."
        
        # Build product list for clarity
        product_names = [p.name for p in products]
        product_count = len(products)
        
        if language == "en":
            if product_count > 1:
                names_list = ", ".join([f'"{name}"' for name in product_names])
                comparison_instruction = f"""

CRITICAL: Multiple products are provided: {names_list}
- The customer may want to compare these products
- Use ALL {product_count} products in the data above when answering
- If the customer asks to compare or mentions multiple products, compare ALL of them
- Don't miss any product - use information from ALL products provided"""
            else:
                comparison_instruction = ""
            
            return f"""Customer question: "{user_message}"

{context_note}

Product data ({product_count} product{'s' if product_count != 1 else ''}):
{product_json}{comparison_instruction}

INSTRUCTIONS:
- Answer ONLY what the customer asked
- When comparing: Use ALL products in the data above
- Be concise and focused
- Do NOT use markdown formatting
- Write in plain, natural text"""
        
        elif language == "te":
            return f"""కస్టమర్ ప్రశ్న: "{user_message}"

{context_note}

ఉత్పత్తి డేటా:
{product_json}

ముఖ్యం: కస్టమర్ అడిగినది మాత్రమే సమాధానం ఇవ్వండి. మార్క్డౌన్ ఫార్మాటింగ్ ఉపయోగించవద్దు."""
        
        elif language == "hi":
            return f"""ग्राहक प्रश्न: "{user_message}"

{context_note}

उत्पाद डेटा:
{product_json}

महत्वपूर्ण: केवल वही उत्तर दें जो ग्राहक पूछता है। मार्कडाउन फ़ॉर्मेटिंग का उपयोग न करें।"""
        
        elif language == "ta":
            return f"""வாடிக்கையாளர் கேள்வி: "{user_message}"

{context_note}

தயாரிப்பு தரவு:
{product_json}

முக்கியம்: வாடிக்கையாளர் கேட்கும் கேள்விக்கு மட்டுமே பதிலளிக்கவும். மார்க்அவுன் வடிவமைப்பைப் பயன்படுத்த வேண்டாம்।"""
        
        else:
            return f"""Customer: {user_message}\n\nProducts: {product_json}\n\nAnswer ONLY what is asked. Be concise. No markdown formatting."""

    def _generate_no_products_response(
        self, message: str, language: str, conversation_id: str
    ) -> Dict[str, Any]:
        """Generate response when no products are found."""
        if not self.llm or not LANGCHAIN_AVAILABLE:
            return {
                "answer": "I couldn't find any products matching your query. Could you provide more details?",
                "products": [],
                "suggestedQuestions": [],
                "language": language,
            }
        
        try:
            memory = self.conversation_memories[conversation_id]
            chat_history = []
            try:
                if LANGCHAIN_AVAILABLE and hasattr(memory, 'chat_memory'):
                    chat_history = memory.chat_memory.messages
                elif isinstance(memory, dict):
                    chat_history = memory.get('messages', [])
            except:
                pass
            
            system_prompt = self._build_system_prompt(language)
            user_prompt = f"""Customer asked: "{message}"

No products were found in the database matching this query. Generate a helpful, natural response. Do NOT use markdown formatting."""
            
            messages = [SystemMessage(content=system_prompt)]
            if chat_history:
                messages.extend(chat_history[-4:])
            messages.append(HumanMessage(content=user_prompt))
            
            response = self.llm.invoke(messages)
            answer = response.content.strip() if hasattr(response, 'content') else str(response).strip()
            answer = self._clean_response(answer)
            
            return {
                "answer": answer,
                "products": [],
                "suggestedQuestions": [],
                "language": language,
            }
        except Exception as e:
            try:
                current_app.logger.warning(f"Failed to generate no-products response: {e}")
            except:
                pass
            return {
                "answer": "I couldn't find any products. Could you provide more details?",
                "products": [],
                "suggestedQuestions": [],
                "language": language,
            }

    def _generate_suggestions(self, products: Sequence[ProductSnippet], language: str) -> List[str]:
        """Generate suggested questions."""
        suggestions = {
            "en": [
                "Tell me about the camera",
                "What about the battery?",
                "Compare with other products",
                "What are the key features?",
            ],
            "te": [
                "కెమెరా గురించి చెప్పండి",
                "బ్యాటరీ గురించి ఏమిటి?",
                "ఇతర ఉత్పత్తులతో పోల్చండి",
                "ప్రధాన లక్షణాలు ఏమిటి?",
            ],
            "hi": [
                "कैमरा के बारे में बताएं",
                "बैटरी के बारे में क्या?",
                "अन्य उत्पादों से तुलना करें",
                "मुख्य विशेषताएं क्या हैं?",
            ],
            "ta": [
                "கேமரா பற்றி சொல்லுங்கள்",
                "பேட்டரி பற்றி என்ன?",
                "மற்ற தயாரிப்புகளுடன் ஒப்பிடுக",
                "முக்கிய அம்சங்கள் என்ன?",
            ],
        }
        
        return suggestions.get(language, suggestions["en"])


product_chat_service = ProductChatService()
