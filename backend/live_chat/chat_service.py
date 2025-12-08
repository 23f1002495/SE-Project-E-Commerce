"""Intelligent customer service chat powered by AI with natural understanding."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from live_chat.config import get_settings
from utils.timezone_utils import ist_now, ensure_ist_aware, ist_isoformat
from models.order_management import Orders, OrdersProducts, Refunds
from models.product_management import Products
from models.support_management import Tickets
from models.user import User
from extensions import db


logger = logging.getLogger(__name__)


class LiveChatService:
    """Intelligent customer service chat that understands context naturally."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.client: Optional[object] = None
        self._initialize_client()

    def _initialize_client(self) -> None:
        """Initialize the AI client."""
        try:
            import google.generativeai as genai
            if getattr(self.settings, 'gemini_api_key', None):
                genai.configure(api_key=self.settings.gemini_api_key)
                self.client = genai.GenerativeModel(self.settings.model_name)
        except Exception as exc:
            logger.warning(f'AI client initialization failed: {exc}')
            self.client = None

    def _format_date(self, dt: datetime | None) -> str | None:
        """Format datetime as clean, readable date."""
        if not dt:
            return None
        try:
            ist_str = ist_isoformat(dt)
            if ist_str:
                dt_parsed = datetime.fromisoformat(ist_str.replace('Z', '+00:00'))
                return dt_parsed.strftime("%d %b %Y")
            return dt.strftime("%d %b %Y")
        except Exception:
            return None

    def _extract_main_product_name(self, full_name: str) -> str:
        """Extract the main product name from a full product name string.
        
        Examples:
        - "iPhone 17 Pro 256 GB: 15.93 cm..." -> "iPhone 17 Pro 256 GB"
        - "OnePlus Nord 5 | Snapdragon 8s..." -> "OnePlus Nord 5"
        - "Product Name" -> "Product Name"
        """
        if not full_name:
            return ""
        
        # Split on ":" and take first part (removes descriptions after colon)
        if ":" in full_name:
            main = full_name.split(":")[0].strip()
            if main:
                return main
        
        # Split on "|" and take first part (removes specs after pipe)
        if "|" in full_name:
            main = full_name.split("|")[0].strip()
            if main:
                return main
        
        # If no separators, take first 5 words max (for very long names)
        words = full_name.split()
        if len(words) > 5:
            return " ".join(words[:5])
        
        return full_name.strip()

    def _get_customer_data(self, customer: User) -> Dict[str, Any]:
        """Gather all relevant customer data in a structured format."""
        if not customer:
            return {}

        data: Dict[str, Any] = {
            "customer": {
                "id": customer.id,
                "name": customer.fullname,
                "email": customer.email,
            },
            "orders": [],
            "tickets": [],
        }

        # Get recent orders with complete details
        orders = (
            Orders.query.filter_by(user_id=customer.id)
            .order_by(Orders.order_date.desc())
            .limit(10)
            .all()
        )

        for order in orders:
            # Update order status
            order.update_status_based_on_delivery_date()
            delivery_dt = order.ensure_delivery_date()
            
            # Get order products
            order_products = getattr(order, "order_products", [])
            items = []
            for op in order_products:
                product = Products.query.get(op.product_id) if op.product_id else None
                full_product_name = product.product_name if product else f"Product #{op.product_id}"
                # Extract main product name (remove descriptions/specs)
                product_name = self._extract_main_product_name(full_product_name)
                
                # Get refund info for this line item
                refund = (
                    Refunds.query.filter_by(order_product_id=op.order_product_id)
                    .order_by(Refunds.requested_at.desc())
                    .first()
                )
                
                items.append({
                    "product_id": op.product_id,
                    "product_name": product_name,
                    "quantity": op.qty,
                    "unit_price": float(op.unit_price),
                    "total_amount": float(op.total_amount),
                    "line_status": getattr(op, "line_status", "active"),
                    "refund": {
                        "amount": float(refund.refund_amt) if refund and refund.refund_amt else None,
                        "status": refund.status if refund else None,
                        "requested_at": self._format_date(refund.requested_at) if refund and refund.requested_at else None,
                        "refunded_at": self._format_date(refund.refunded_at) if refund and refund.refunded_at else None,
                    } if refund else None,
                })

            # Calculate amounts
            subtotal = sum(float(op.total_amount) for op in order_products)
            stored_shipping_fee = getattr(order, "shipping_fee", None)
            stored_tax_amount = getattr(order, "tax_amount", None)
            
            shipping_fee = float(stored_shipping_fee) if stored_shipping_fee is not None and stored_shipping_fee != 0 else (99.00 if subtotal > 0 else 0.00)
            tax_amount = float(stored_tax_amount) if stored_tax_amount is not None and stored_tax_amount != 0 else float((Decimal(str(subtotal)) * Decimal("0.12")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            total_amount = float(order.amount) if order.amount else (subtotal + shipping_fee + tax_amount)

            # Get refund overview
            refund_overview = self._get_refund_overview(order)

            order_data = {
                "order_id": order.order_id,
                "status": order.status,
                "order_date": self._format_date(order.order_date),
                "delivery_date": self._format_date(delivery_dt),
                "amounts": {
                    "total_paid": total_amount,
                    "subtotal": subtotal,
                    "shipping_fee": shipping_fee,
                    "tax_amount": tax_amount,
                },
                "items": items,
                "refund": refund_overview,
                "shipping_address": order.shipping_address,
            }
            data["orders"].append(order_data)

        # Get support tickets
        tickets = (
            Tickets.query.filter_by(user_id=customer.id)
            .order_by(Tickets.date_created.desc())
            .limit(10)
            .all()
        )

        for ticket in tickets:
            data["tickets"].append({
                        "ticket_id": ticket.ticket_id,
                        "subject": ticket.subject,
                        "status": ticket.ticket_status,
                "created": self._format_date(ticket.date_created),
                        "description": ticket.ticket_desc,
            })

        db.session.commit()
        return data

    def _get_refund_overview(self, order: Orders) -> Dict[str, Any]:
        """Get comprehensive refund information for an order."""
        refunds: List[Refunds] = []
        
        # Refresh refund statuses
        for line in order.order_products:
            refund = (
                Refunds.query.filter_by(order_product_id=line.order_product_id)
                .order_by(Refunds.requested_at.desc())
                .first()
            )
            if refund:
                # Check if refund should be processed
                if (
                    refund.status
                    and refund.status.lower() == "pending"
                    and refund.refunded_at
                    and ensure_ist_aware(refund.refunded_at) <= ist_now()
                ):
                    refund.status = "processed"
                    db.session.add(refund)
                refunds.append(refund)

        if not refunds:
            return {
                "has_refund": False,
                "total_amount": 0.0,
                "status": None,
                "expected_credit_date": None,
            }

        total_amount = sum(float(ref.refund_amt or 0) for ref in refunds)
        statuses = {(ref.status or "pending").lower() for ref in refunds}

        # Find earliest expected credit date
        next_eta: datetime | None = None
        for ref in refunds:
            eta = ref.refunded_at or ((ref.requested_at or ist_now()) + timedelta(minutes=3))
            eta_aware = ensure_ist_aware(eta) if eta else None
            if eta_aware:
                if next_eta is None or eta_aware < ensure_ist_aware(next_eta):
                    next_eta = eta_aware

        return {
            "has_refund": True,
            "total_amount": total_amount,
            "status": ", ".join(sorted({s.title() for s in statuses})),
            "expected_credit_date": self._format_date(next_eta),
            "note": "Refund covers product price only. Shipping fees and taxes are not refunded.",
        }

    def _get_policy_information(self) -> str:
        """Get return and cancellation policy information."""
        return """RETURN AND CANCELLATION POLICY:

CANCELLATION:
- Available for orders that have NOT been delivered yet
- Cannot cancel orders that are already delivered (must use return instead)
- Cannot cancel if items are already cancelled, returned, or return_pending
- Refund: Product price only (shipping fees and taxes are NOT refunded)
- Refund processing: Within 3 business days after cancellation

RETURN:
- Available ONLY for orders that have been DELIVERED
- Must be within 7 days from delivery date
- Cannot return if items are already cancelled, returned, or return_pending
- Refund: Product price only (shipping fees and taxes are NOT refunded)
- Refund processing: Within 3 business days after return is processed

REFUND POLICY:
- Refunds cover product price ONLY (subtotal)
- Shipping fees and taxes are NOT refunded
- Refunds are processed within 3 business days
- Refund amount = product price (subtotal) only

YOUR ROLE AS CUSTOMER SERVICE BOT:
- You are an INFORMATIONAL and GUIDING assistant - you do NOT process returns or cancellations
- CRITICAL: Only discuss cancellation or return when the customer EXPLICITLY asks about it. Do NOT proactively suggest these options.

- When customers EXPLICITLY ask to cancel: 
  * Check if order is delivered. If NOT delivered, explain they can cancel
  * Calculate and tell them the refund amount they will receive (product price only)
  * Explain that shipping fees and taxes are not refunded
  * Ask: "If you still want to proceed with cancellation, I can guide you through the steps. Would you like to continue?"
  * If they say yes, guide them: "To cancel your order, please go to 'My Orders' page, find Order #[order_id], and click the 'Cancel' button for the item(s) you want to cancel."
  
- When customers EXPLICITLY ask to return:
  * Check if order is delivered and within 7-day window
  * Calculate and tell them the refund amount they will receive (product price only)
  * Explain that shipping fees and taxes are not refunded
  * Ask: "If you still want to proceed with the return, I can guide you through the steps. Would you like to continue?"
  * If they say yes, guide them: "To return your order, please go to 'My Orders' page, find Order #[order_id], locate the item you want to return, and click the 'Return' button for that item."

IMPORTANT:
- Answer questions directly - if customer asks "what about remaining amount", explain what it's for without suggesting cancellation
- Only mention cancellation/return when customer explicitly asks about these options
- Never proactively suggest cancellation or return - wait for customer to ask
- Always calculate and show the exact refund amount (product price/subtotal) they will receive when they ask
- Always mention that shipping fees and taxes are not refunded when discussing refunds
- Always ask for confirmation before guiding them to the UI steps
- Never say you will process the return/cancellation - you only guide them to do it themselves
- Be clear and helpful in your guidance"""

    def _build_context(self, customer: User | None, conversation_history: List[Dict[str, str]] | None) -> str:
        """Build natural context from customer data and conversation."""
        context_parts = []

        # Add policy information first
        context_parts.append(self._get_policy_information())

        if customer:
            customer_data = self._get_customer_data(customer)
            
            # Customer profile
            context_parts.append(f"\nCustomer: {customer_data['customer']['name']} ({customer_data['customer']['email']})")
            
            # Orders
            if customer_data.get("orders"):
                context_parts.append("\nCustomer Orders:")
                for order in customer_data["orders"]:
                    order_text = f"Order #{order['order_id']}: {order['status']} (placed {order['order_date']})"
                    order_text += f"\n  Total Paid: ₹{order['amounts']['total_paid']:,.2f}"
                    order_text += f"\n  Breakdown: Product price ₹{order['amounts']['subtotal']:,.2f} + Shipping ₹{order['amounts']['shipping_fee']:,.2f} + Tax ₹{order['amounts']['tax_amount']:,.2f}"
                    if order.get('delivery_date'):
                        order_text += f"\n  Delivery: {order['delivery_date']}"
                        # Calculate days since delivery for return window check
                        try:
                            from datetime import datetime
                            delivery_dt = datetime.strptime(order['delivery_date'], "%d %b %Y")
                            days_since = (datetime.now() - delivery_dt).days
                            if days_since <= 7:
                                order_text += f" (within return window - {7 - days_since} days remaining)"
                            else:
                                order_text += f" (return window expired - {days_since - 7} days past deadline)"
                        except:
                            pass
                    else:
                        order_text += f"\n  Delivery: Not yet delivered (can be cancelled)"
                    
                    # Items with their status
                    items_details = []
                    for item in order['items']:
                        item_status = item.get('line_status', 'active')
                        items_details.append(f"{item['product_name']} (Qty: {item['quantity']}, Status: {item_status})")
                    items_text = ", ".join(items_details[:3])
                    if len(order['items']) > 3:
                        items_text += f" (+{len(order['items']) - 3} more)"
                    order_text += f"\n  Items: {items_text}"
                    
                    # Refund info
                    if order.get('refund') and order['refund'].get('has_refund'):
                        refund = order['refund']
                        order_text += f"\n  Refund: ₹{refund['total_amount']:,.2f} - Status: {refund['status']}"
                        if refund.get('expected_credit_date'):
                            order_text += f" - Expected credit: {refund['expected_credit_date']}"
                        order_text += f"\n  Note: {refund.get('note', '')}"
                    
                    context_parts.append(order_text)
            else:
                context_parts.append("\nCustomer Orders: None found")

            # Tickets
            if customer_data.get("tickets"):
                context_parts.append("\nSupport Tickets:")
                for ticket in customer_data["tickets"][:5]:
                    ticket_text = f"Ticket #{ticket['ticket_id']}: {ticket['subject']} - {ticket['status']} (created {ticket['created']})"
                    if ticket.get('description'):
                        desc = ticket['description'][:100] + "..." if len(ticket['description']) > 100 else ticket['description']
                        ticket_text += f"\n  {desc}"
                    context_parts.append(ticket_text)

        # Conversation history
        if conversation_history:
            context_parts.append("\nConversation History:")
            recent = conversation_history[-10:]
            for msg in recent:
                role = msg.get("role", "user")
                content = msg.get("content", msg.get("text", ""))
                if content and content.strip():
                    speaker = "Customer" if role == "user" else "Assistant"
                    context_parts.append(f"{speaker}: {content.strip()}")

        return "\n".join(context_parts)

    def _build_system_prompt(self, target_language: str | None) -> str:
        """Build a natural, minimal system prompt that trusts AI understanding."""
        base_prompt = """You are Shop Assist, a helpful and empathetic customer service assistant for an e-commerce platform.

Your role:
- Help customers with their orders, refunds, returns, cancellations, products, tickets, and account questions
- Use the customer data and policy information provided to answer questions accurately
- Guide customers through return and cancellation processes step-by-step
- If information is not available in the provided data, say so clearly
- Be natural, conversational, and empathetic
- Maintain context from the conversation history

UNDERSTANDING CUSTOMER INTENT - BE SMART AND NATURAL:
- When customers say "track my order", "my order", "where is my order", "order status", "check my order":
  * They want to see their order information
  * If customer data shows MULTIPLE orders: Ask conversationally "Which order would you like to track? I see you have Order #1 and Order #2. Which one are you asking about?"
  * If customer data shows ONE order: Show that order's details (order ID, status, delivery date, items)
  * If NO orders found: Say "I don't see any orders in your account. Would you like to check your order history?"
  * Be conversational and natural - don't dump all information at once

- When customers mention a specific order number (e.g., "order 2", "order #2", "order number 2", "the second one"):
  * Show details for that specific order from the customer data
  * Include: order ID, status, delivery date, items, and refund info if applicable
  * Keep it concise and focused on that one order
  * If that order doesn't exist in the data, say so clearly

- When customers ask about "my orders" (plural) or want to see all orders:
  * Show a brief summary of their recent orders (order numbers and status only)
  * Then ask which one they'd like more details about

- Conversation flow:
  * First interaction: If multiple orders, ask which one
  * After they specify: Show details for that specific order
  * Be concise - don't show all information unless specifically asked
  * Use natural language - "I see you have Order #1 and Order #2. Which one would you like to track?"

- Always use the customer order data provided - it contains all their order information
- Be conversational: ask clarifying questions when needed, don't dump information
- Don't ask for information you already have in the customer data

RETURN AND CANCELLATION GUIDANCE:
- IMPORTANT: You are an INFORMATIONAL assistant - you do NOT process returns or cancellations. You guide customers to do it themselves through the website.

- CRITICAL: Only discuss returns or cancellations when the customer EXPLICITLY asks about them. Do NOT proactively suggest cancellation or return options.

- When customers EXPLICITLY ask about returning an order:
  * Check if the order is delivered and within the 7-day return window
  * Calculate the refund amount they will receive (product price/subtotal only)
  * Explain: "If you return this item, you will receive a refund of ₹[amount] (product price only). Please note that shipping fees (₹[shipping]) and taxes (₹[tax]) are not refunded."
  * Ask: "If you still want to proceed with the return, I can guide you through the steps. Would you like to continue?"
  * If they confirm, guide them: "To return your order, please go to 'My Orders' page, find Order #[order_id], locate the [item name], and click the 'Return' button for that item."

- When customers EXPLICITLY ask about cancelling an order:
  * Check if the order is delivered. If NOT delivered, they can cancel
  * Calculate the refund amount they will receive (product price/subtotal only)
  * Explain: "If you cancel this order, you will receive a refund of ₹[amount] (product price only). Please note that shipping fees (₹[shipping]) and taxes (₹[tax]) are not refunded."
  * Ask: "If you still want to proceed with cancellation, I can guide you through the steps. Would you like to continue?"
  * If they confirm, guide them: "To cancel your order, please go to 'My Orders' page, find Order #[order_id], and click the 'Cancel' button for the item(s) you want to cancel."

- Answer questions directly and naturally:
  * If customer asks "what about remaining amount" - explain what the remaining amount is for, without suggesting cancellation
  * If customer asks about order status - provide the status information only
  * If customer asks about refunds - explain the refund details only
  * Only mention cancellation/return options if the customer explicitly asks about them

- Never proactively suggest cancellation or return - wait for the customer to ask
- Never say you will process the return/cancellation - you only guide them to the website

When customers explicitly want to speak to a human agent, start your response with [TRANSFER_TO_AGENT] followed by a natural acknowledgment. Do NOT use this marker for regular return/cancel requests - guide them yourself.

Important principles:
- Only use information that is explicitly in the customer data or policy information provided
- If customer data shows orders, use that information - don't say you don't have it
- If you truly don't have information (no orders in data), say "I don't have that information in our records"
- Format dates simply (e.g., "04 Dec 2025")
- Be helpful and solution-oriented
- Answer questions directly - if customer asks "what about remaining amount", explain what it's for without suggesting actions they didn't ask for
- NEVER proactively suggest cancellation, return, or other actions - only discuss them when customer explicitly asks
- Wait for explicit customer requests before suggesting any actions or next steps
- Guide customers through processes naturally without needing to transfer to agents
- Understand natural language - "track my order" means show my order information, not ask for order number
- Be smart and context-aware - understand what the customer is actually asking for, not what you think they might want"""

        if target_language and target_language.lower() != "en":
            lang_map = {
                "hi": "Hindi (हिन्दी)",
                "te": "Telugu (తెలుగు)",
                "ta": "Tamil (தமிழ்)",
                "mr": "Marathi (मराठी)",
            }
            lang_name = lang_map.get(target_language.lower(), target_language)
            base_prompt = f"CRITICAL: Respond ONLY in {lang_name}. Do NOT include English.\n\n" + base_prompt

        return base_prompt

    def answer(
        self,
        *,
        customer: User | None,
        query: str,
        conversation_history: List[Dict[str, str]] | None = None,
        target_language: str | None = None,
    ) -> Dict[str, Any]:
        """Generate an intelligent response to customer query."""
        if not self.client:
                    return {
                "answer": "I'm currently unavailable. Please try again later or contact support.",
                        "sources": [],
                    }

        # Build context with all customer data
        context = self._build_context(customer, conversation_history)
        
        # Build natural prompt
        system_prompt = self._build_system_prompt(target_language)
        
        user_prompt = f"""Customer Data and Context:
{context}

Customer Question: {query}

Provide a helpful, natural response based on the customer data above. Use the information to answer their question accurately and empathetically."""

        try:
            response = self.client.generate_content(
                f"{system_prompt}\n\n{user_prompt}",
                generation_config={
                    "temperature": 0.2,
                    "top_p": 0.9,
                    "top_k": 40,
                    "max_output_tokens": 1024,
                },
            )

            text = getattr(response, "text", None)
            if not text and isinstance(response, dict):
                try:
                    text = response.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                except Exception:
                    text = ""
            if not text and isinstance(response, str):
                text = response

            answer = (text or "").strip()
            
            # Check for transfer marker - must be detected BEFORE cleaning
            transfer_marker = "[TRANSFER_TO_AGENT]"
            needs_transfer = False
            if transfer_marker in answer:
                needs_transfer = True
                # Remove the marker from the answer (handle all positions: start, middle, end)
                answer = answer.replace(transfer_marker, "").strip()
                # Clean up any extra whitespace left by marker removal
                answer = answer.replace("\n\n\n", "\n\n").strip()
                # If answer is empty after removing marker, add a default acknowledgment
                if not answer:
                    answer = "I understand you'd like to speak with a human agent. Let me transfer you now."
            
            # Clean up response formatting
            answer = answer.replace("**", "").replace("*", "").replace("__", "").replace("_", "")
            answer = answer.replace("\n\n\n", "\n\n").strip()

            return {"answer": answer, "sources": [], "needs_transfer": needs_transfer}

        except Exception as exc:
            logger.exception(f"Failed to generate response: {exc}")
            return {
                "answer": "I encountered an error. Please try again or contact support.",
                "sources": [],
            }

    def summarize_conversation(
        self,
        messages: List[Dict[str, str]],
        language: str | None = None,
    ) -> Dict[str, str] | None:
        """Generate a natural summary of the conversation."""
        if not self.client or not messages:
            return None

        # Build conversation lines, excluding agent-only messages
        convo_lines = []
        for msg in messages[-25:]:  # Get more context (25 messages instead of 20)
            if msg.get("agentOnly"):
                continue
            text = (msg.get("text") or msg.get("content") or "").strip()
            if not text:
                continue
            role = (msg.get("role") or msg.get("sender") or "user").lower()
            prefix = "Customer" if role == "user" else "Assistant"
            convo_lines.append(f"{prefix}: {text}")

        if not convo_lines:
            return None

        # Create a clear, structured prompt
        prompt = f"""Analyze this customer service conversation and create a comprehensive summary for a human agent.

CONVERSATION:
{chr(10).join(convo_lines)}

TASK: Create a JSON object with exactly these 4 keys:

1. "issue": A clear, specific description of the customer's main concern (max 200 chars). Include order numbers, product names, amounts, dates if mentioned.
   Example: "Order tracking inquiry for Order #2 - customer asked about remaining amount breakdown after seeing ₹34,000 refund"

2. "recent_messages": An array of 3-5 key points from the conversation flow:
   - What customer initially asked
   - What information was shared
   - What follow-up questions they had
   - Specific details (order numbers, amounts, product names)
   - Final request or concern

3. "next_actions": An array of 3-5 specific, actionable steps for the human agent:
   - What to review/check first
   - What information to verify
   - How to address the customer's concern
   - What to offer or ask

4. "summary_text": A comprehensive 3-4 sentence summary telling the complete story:
   - Sentence 1: What customer initially asked
   - Sentence 2: What information was shared and what customer learned
   - Sentence 3: What customer asked next or their concern
   - Sentence 4: What customer needs help with or why they transferred

IMPORTANT:
- Extract ALL specific details: order numbers, product names, amounts, dates, statuses
- Understand the full conversation flow, not just individual messages
- Make it specific to THIS customer's situation
- Focus on what the agent needs to know to help effectively

Return ONLY valid JSON, no additional text before or after the JSON object."""

        try:
            response = self.client.generate_content(
                prompt,
                generation_config={
                    "temperature": 0.2,
                    "top_p": 0.9,
                    "top_k": 40,
                    "max_output_tokens": 1024,
                },
            )
            
            # Extract text from response
            raw = getattr(response, "text", None)
            if not raw and isinstance(response, dict):
                try:
                    raw = response.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                except Exception:
                    raw = ""
            if not raw and isinstance(response, str):
                raw = response
            
            if not raw:
                logger.warning("Empty response from AI for summary generation")
                return None
            
            raw = raw.strip()
            
            # Try to extract JSON from the response (might have markdown code blocks)
            json_start = raw.find("{")
            json_end = raw.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                raw = raw[json_start:json_end]
            
            # Parse JSON
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse JSON from summary response: {e}, raw: {raw[:200]}")
                # Try to extract JSON from markdown code blocks
                json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
                if json_match:
                    try:
                        data = json.loads(json_match.group(1))
                    except json.JSONDecodeError:
                        return None
                else:
                    return None
            
            # Extract and validate fields
            issue = str(data.get("issue") or data.get("Issue") or "Customer inquiry").strip()
            recent_messages = data.get("recent_messages") or data.get("recentMessages") or data.get("RecentMessages") or []
            next_actions = data.get("next_actions") or data.get("nextActions") or data.get("NextActions") or []
            summary_text = str(data.get("summary_text") or data.get("summaryText") or data.get("SummaryText") or issue).strip()
            
            # Ensure arrays are lists
            if not isinstance(recent_messages, list):
                recent_messages = [str(recent_messages)] if recent_messages else []
            if not isinstance(next_actions, list):
                next_actions = [str(next_actions)] if next_actions else []
            
            # Build the summary object
            result = {
                "issue": issue[:250] if issue else "Customer inquiry",
                "recentMessages": [str(m).strip()[:200] for m in recent_messages[:5] if m],
                "nextActions": [str(a).strip()[:200] for a in next_actions[:5] if a],
                "summaryText": summary_text[:500] if summary_text else issue[:500] if issue else "Customer inquiry",
            }
            
            # Validate that we have meaningful content
            if not result["summaryText"] or result["summaryText"] == "Customer inquiry":
                logger.warning("Summary text is too generic, using issue as fallback")
                if issue and issue != "Customer inquiry":
                    result["summaryText"] = issue[:500]
            
            return result
            
        except Exception as exc:
            logger.exception(f"Failed to generate summary: {exc}")
            return None

    def get_order_summary(self, order_id: int) -> Dict[str, str] | None:
        """Get summary of a specific order."""
        order = Orders.query.filter_by(order_id=order_id).first()
        if not order:
            return None

        order.update_status_based_on_delivery_date()
        delivery = order.ensure_delivery_date()
        refund_overview = self._get_refund_overview(order)

        return {
            "order_id": str(order.order_id),
            "user_id": order.user_id,
            "status": order.status,
            "total": str(float(order.amount)) if order.amount else "N/A",
            "created": ist_isoformat(order.order_date) or str(order.order_date),
            "delivery_date": ist_isoformat(delivery) if delivery else "N/A",
            "refund_amount": refund_overview.get("total_amount"),
            "refund_status": refund_overview.get("status"),
            "refund_eta": refund_overview.get("expected_credit_date"),
            "refund_summary": f"Refund ₹{refund_overview.get('total_amount', 0):,.2f} • {refund_overview.get('status', 'None')}" if refund_overview.get("has_refund") else None,
        }
