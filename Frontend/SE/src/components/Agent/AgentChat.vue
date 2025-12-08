<template>
    <div class="agent-chat">
        <div class="link-wrapper">
            <AgentNavbar />
        </div>
        <div class="chat-container">
            <div class="customer-panel">
                <div class="sentiment-box" v-if="latestCustomerMessage">
                    <div class="sentiment-header">
                        <strong>Latest Customer Message</strong>
                        <span :class="['sentiment-badge', sentimentLabel]">{{ sentimentLabel || 'neutral' }}</span>
                    </div>
                    <div class="sentiment-content">{{ latestCustomerMessage }}</div>
                    <div class="sentiment-advice" v-if="sentimentAdvice">Advice: {{ sentimentAdvice }}</div>
                </div>
                <div class="chat-window info-message policy-window">
                    <div v-if="chatLoading" class="status-text">Loading chat details...</div>
                    <div v-else-if="chatError" class="status-text error">{{ chatError }}</div>
                    <template v-else>
                        <div v-if="hasSummaryParagraph" class="summary-title">Conversation summary</div>
                        <div v-if="!messages.length" class="status-text">No messages yet.</div>
                    <div v-for="(msg, index) in displayMessages" :key="index" :class="['chat-message', msg.sender]">
                        {{ msg.text }}
                    </div>
                    </template>
                </div>
                <div class="chat-input">
                    <input v-model="newMessage" placeholder="Type a message..." @keyup.enter="sendMessage" :disabled="isEnded" />
                    <button @click="sendMessage" :disabled="isEnded">Send</button>
                </div>
                <div class="end-chat-panel" v-if="!isEnded">
                    <input v-model="closingNote" placeholder="Closing note to customer" :disabled="isEnded" />
                    <button @click="endChat" :disabled="endingChat || isEnded">End chat</button>
                </div>
            </div>
            <div class="info-panel">
                <div class="bot-header">
                    <h3>Policy Details </h3>
                </div>

                <div class="chat-window info-message">
                    <div v-if="chatLoading" class="status-text">Fetching ticket context...</div>
                    <div v-else-if="chatError" class="status-text error">{{ chatError }}</div>
                    <template v-else>
                        <div v-if="chatSession?.ticket">
                            <div class="chat-message agent">
                                {{ chatSession.ticket.title || chatSession.ticket.subject }}
                            </div>
                    <div class="chat-message response">
                                {{ chatSession.ticket.description || 'Ticket details unavailable.' }}
                            </div>
                        </div>
                        <div v-if="chatSession?.ai_summary" class="chat-message bot">
                            {{ chatSession.ai_summary }}
                    </div>
                    <div class="policy-feed">
                        <div
                            v-for="(msg, index) in botMessages"
                            :key="index"
                            :class="['policy-bubble', msg.type || 'bot', { loading: msg.loading }]"
                        >
                            <div class="policy-text" v-html="formatPolicyText(msg.text)"></div>
                        </div>
                    </div>
                    </template>
                </div>
                <div class="input-bar">
                    <input v-model="queries" placeholder="Ask a question..." @keyup.enter="sendBotMessage" />
                    <button @click="sendBotMessage">Send</button>
                </div>
            </div>
        </div>
    </div>

</template>

<script>
import AgentNavbar from "../NavBars/AgentNavbar.vue";
import { useAuthStore } from "../../stores/auth";

const API_BASE = import.meta.env.VITE_API_BASE || '';

export default {
    name: "AgentChat",
    components: {
        AgentNavbar,
    },
    data() {
        const authStore = useAuthStore();
        return {
            authStore,
            sentiment: 'neutral',
            sentimentLabel: 'neutral',
            sentimentAdvice: '',
            latestCustomerMessage: '',
            newMessage: '',
            messages: [],
            queries: '',
            botMessages: [],
            chatLoading: false,
            chatError: '',
            chatSession: null,
            sessionId: null,
            transcriptPoller: null,
            sessionStatus: 'active',
            closingNote: 'Thank you for chatting with us today! Please rate our support from 1-5.',
            endingChat: false,
        }
    },
    computed: {
        agentId() {
            return this.authStore.user?.role === 'agent' ? this.authStore.user.id : null
        },
        customerID() {
            return this.chatSession?.customer?.id || this.$route.params.id || '201'
        },
        hasSummaryParagraph() {
            const t = this.chatSession?.summary?.summaryText
            return typeof t === 'string' && t.trim().length > 0
        },
        displayMessages() {
            // Show the transcript as-is; backend inserts a system summary.
            return this.messages
        },
        isEnded() {
            const s = (this.sessionStatus || '').toLowerCase();
            return ['ended', 'closed', 'resolved'].includes(s);
        },
    },
    watch: {
        '$route.query.chatId': {
            immediate: true,
            handler(newVal) {
                const chatId = newVal || this.$route.params.id || null;
                if (chatId) {
                    this.loadChat(chatId);
                } else {
                    this.chatLoading = false;
                    this.chatError = 'No chat selected.';
                }
            }
        }
    },
    beforeUnmount() {
        this.stopTranscriptPolling();
    },
    methods: {
        async loadChat(chatId) {
            this.chatLoading = true;
            this.chatError = '';
            try {
                const response = await fetch(`${API_BASE}/api/live-chat/agent/transcript?sessionId=${encodeURIComponent(chatId)}`);
                if (!response.ok) {
                    const payload = await response.json().catch(() => ({}));
                    throw new Error(payload.message || 'Unable to load chat session');
                }
                const payload = await response.json();
                this.chatSession = payload;
                this.sessionStatus = payload.status || 'active';
                this.sessionId = payload.sessionId || chatId;
                this.messages = (payload.transcript || []).map((message) => ({
                    text: message.text,
                    sender: message.role === 'agent' ? 'agent' : (message.role === 'system' ? 'system' : 'customer')
                }));
                this.botMessages = [];
                // set sentiment info if provided by backend
                if (payload.sentiment) {
                    this.sentimentLabel = payload.sentiment.label || 'neutral';
                    this.sentimentAdvice = payload.sentiment.advice || '';
                } else {
                    this.sentimentLabel = 'neutral';
                    this.sentimentAdvice = '';
                }
                // extract latest customer message text
                const rev = (payload.transcript || []).slice().reverse();
                const cust = rev.find(m => (m.role || '').toLowerCase() !== 'agent' && (m.role || '').toLowerCase() !== 'system');
                this.latestCustomerMessage = cust ? (cust.text || cust.content || '') : '';
            } catch (error) {
                this.chatError = error instanceof Error ? error.message : 'Failed to load chat';
            } finally {
                this.chatLoading = false;
                this.scrollChats();
                this.startTranscriptPolling();
            }
        },
        async fetchTranscript() {
            if (!this.sessionId) return;
            try {
                const response = await fetch(`${API_BASE}/api/live-chat/agent/transcript?sessionId=${encodeURIComponent(this.sessionId)}`);
                if (!response.ok) return;
                const payload = await response.json();
                this.chatSession = payload;
                this.sessionStatus = payload.status || this.sessionStatus;
                this.messages = (payload.transcript || []).map((message) => ({
                    text: message.text,
                    sender: message.role === 'agent' ? 'agent' : (message.role === 'system' ? 'system' : 'customer')
                }));
                // update sentiment & latest customer message if present
                if (payload.sentiment) {
                    this.sentimentLabel = payload.sentiment.label || 'neutral';
                    this.sentimentAdvice = payload.sentiment.advice || '';
                }
                const rev2 = (payload.transcript || []).slice().reverse();
                const cust2 = rev2.find(m => (m.role || '').toLowerCase() !== 'agent' && (m.role || '').toLowerCase() !== 'system');
                this.latestCustomerMessage = cust2 ? (cust2.text || cust2.content || '') : this.latestCustomerMessage;
                this.scrollChats();
            } catch {
                /* ignore polling errors */
            }
        },
        startTranscriptPolling() {
            if (!this.sessionId || this.transcriptPoller) return;
            this.fetchTranscript();
            this.transcriptPoller = setInterval(() => {
                this.fetchTranscript();
            }, 4000);
        },
        stopTranscriptPolling() {
            if (this.transcriptPoller) {
                clearInterval(this.transcriptPoller);
                this.transcriptPoller = null;
            }
        },
        async sendMessage() {
            if (this.newMessage.trim() === '' || !this.chatSession) return;
            if (this.isEnded) {
                this.chatError = 'Chat already ended.';
                this.newMessage = '';
                return;
            }
            if (!this.agentId) {
                this.chatError = 'Agent ID missing. Please sign in as an agent.';
                return;
            }
            const sessionKey = this.sessionId || this.$route.query.chatId || this.$route.params.id;
            if (!sessionKey) {
                this.chatError = 'Chat session not found. Please re-open the chat.';
                return;
            }
            const text = this.newMessage.trim();
            this.newMessage = '';
            try {
                const response = await fetch(`${API_BASE}/api/live-chat/agent/message`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        sessionId: sessionKey,
                        message: text,
                    }),
                });
                if (!response.ok) {
                    const payload = await response.json().catch(() => ({}));
                    throw new Error(payload.message || 'Unable to send message');
                }
                const saved = await response.json();
                if (Array.isArray(saved.transcript)) {
                    this.messages = saved.transcript.map((message) => ({
                        text: message.text,
                        sender: message.role === 'agent' ? 'agent' : (message.role === 'system' ? 'system' : 'customer'),
                    }));
                    // update latest customer message when agent sends a message
                    const rev3 = saved.transcript.slice().reverse();
                    const cust3 = rev3.find(m => (m.role || '').toLowerCase() !== 'agent' && (m.role || '').toLowerCase() !== 'system');
                    this.latestCustomerMessage = cust3 ? (cust3.text || cust3.content || '') : this.latestCustomerMessage;
                } else {
                    this.messages.push({
                        text,
                        sender: 'agent',
                    });
                }
                this.scrollChats();
            } catch (error) {
                this.chatError = error instanceof Error ? error.message : 'Failed to send message';
            }
        },
        async sendBotMessage() {
            if (this.queries.trim() === '') return;
            const prompt = this.queries.trim();
            this.botMessages.push({
                text: prompt,
                type: 'agent'
            });
            const placeholder = {
                text: 'Looking up policy details…',
                type: 'system',
                loading: true,
                sources: [],
            };
            this.botMessages.push(placeholder);
            this.queries = '';
            try {
                // Build conversation history from botMessages (ALL messages for full context)
                // Include all messages except the current placeholder and system messages
                // Send ALL history, not just last 15, to preserve full context
                const history = this.botMessages
                    .slice(0, -1) // Exclude the current placeholder message
                    .filter(msg => msg.type === 'agent' || msg.type === 'bot')
                    .map(msg => ({
                        role: msg.type === 'agent' ? 'user' : 'assistant',
                        content: (msg.text || '').trim()
                    }))
                    .filter(msg => msg.content && msg.content !== 'Looking up policy details…');
                
                // Use a consistent session ID for this agent to maintain context across requests
                // CRITICAL: Must match backend format exactly
                const userId = this.authStore.user?.id;
                const sessionId = `agent_${userId || 'default'}_policy_chat`;
                
                // Log for debugging
                console.log(`[Policy Chat] Session ID: ${sessionId}, History length: ${history.length}, Question: ${prompt.substring(0, 50)}`);
                
                const response = await fetch(`${API_BASE}/api/policy-chat/query`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        ...this.authStore.authHeader, // Include authentication header
                    },
                    body: JSON.stringify({ 
                        question: prompt,
                        history: history,
                        session_id: sessionId  // Send consistent session ID - MUST match backend format
                    }),
                });
                const payload = await response.json().catch(() => ({}));
                if (!response.ok) {
                    // If there's an error, try to get AI-generated error message from backend
                    // If backend doesn't provide one, show the error but don't use hardcoded messages
                    const errorMsg = payload.error || payload.message || payload.details || 'Error occurred';
                    throw new Error(errorMsg);
                }
                
                // CRITICAL: Backend MUST always return an answer from AI
                // If answer is missing, it's a backend error - don't use fallback
                if (!payload.answer || !payload.answer.trim()) {
                    throw new Error('Backend did not return an AI-generated answer. Please try again.');
                }
                
                placeholder.text = payload.answer;
                placeholder.type = 'bot';
                placeholder.loading = false;
            } catch (error) {
                // For errors, show the actual error message (which should come from backend if possible)
                // Don't use hardcoded fallback messages
                const errorMsg = error instanceof Error ? error.message : String(error);
                placeholder.text = errorMsg;
                placeholder.type = 'error';
                placeholder.loading = false;
            }
            this.$nextTick(() => {
                const rightChat = this.$el.querySelector(".info-panel .chat-window");
                if (rightChat) {
                    rightChat.scrollTop = rightChat.scrollHeight;
                }
            });
        },
        async endChat() {
            if (!this.sessionId || this.isEnded) return;
            this.chatError = '';
            this.endingChat = true;
            try {
                const response = await fetch(`${API_BASE}/api/live-chat/agent/end`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        sessionId: this.sessionId,
                        message: this.closingNote,
                        ratingPrompt: "Please rate our support from 1 (poor) to 5 (excellent).",
                    }),
                });
                if (!response.ok) {
                    const payload = await response.json().catch(() => ({}));
                    throw new Error(payload.message || 'Unable to end chat');
                }
                const result = await response.json();
                this.sessionStatus = result.status || 'ended';
                if (Array.isArray(result.transcript)) {
                    this.messages = result.transcript.map((message) => ({
                        text: message.text,
                        sender: message.role === 'agent' ? 'agent' : (message.role === 'system' ? 'system' : 'customer'),
                    }));
                    const rev4 = result.transcript.slice().reverse();
                    const cust4 = rev4.find(m => (m.role || '').toLowerCase() !== 'agent' && (m.role || '').toLowerCase() !== 'system');
                    this.latestCustomerMessage = cust4 ? (cust4.text || cust4.content || '') : this.latestCustomerMessage;
                }
                this.scrollChats();
            } catch (error) {
                this.chatError = error instanceof Error ? error.message : 'Failed to end chat';
            } finally {
                this.endingChat = false;
            }
        },
        formatPolicyText(text) {
            if (!text) return '';
            // Remove any remaining markdown formatting
            let formatted = text
                .replace(/\*\*([^*]+)\*\*/g, '$1') // Remove **bold**
                .replace(/\*\*([^*]*)\*\*/g, '$1') // Remove **bold** (greedy)
                .replace(/\*([^*]+)\*/g, '$1') // Remove *italic*
                .replace(/#+\s*/g, '') // Remove # headers
                .replace(/`([^`]+)`/g, '$1') // Remove `code`
                .replace(/\[([^\]]+)\]\([^\)]+\)/g, '$1'); // Remove [link](url)
            
            // Convert markdown list items to proper formatting
            formatted = formatted.replace(/^\s*\*\s+/gm, '- '); // Convert * to -
            
            // Preserve line breaks and format properly
            formatted = formatted
                .replace(/\n\n+/g, '\n\n') // Multiple newlines to double
                .trim();
            
            // Convert to HTML with proper line breaks and formatting
            return formatted
                .split('\n')
                .map(line => {
                    const trimmed = line.trim();
                    // Format headings (lines ending with : and reasonable length)
                    if (trimmed.endsWith(':') && trimmed.length < 100 && trimmed.length > 3) {
                        return `<div class="policy-heading">${this.escapeHtml(trimmed)}</div>`;
                    }
                    // Format list items
                    if (trimmed.startsWith('- ')) {
                        return `<div class="policy-list-item">${this.escapeHtml(trimmed.substring(2))}</div>`;
                    }
                    // Regular paragraph (skip empty lines)
                    if (trimmed) {
                        return `<div class="policy-paragraph">${this.escapeHtml(line)}</div>`;
                    }
                    return '';
                })
                .filter(line => line)
                .join('');
        },
        escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        },
        scrollChats() {
            this.$nextTick(() => {
                const chat = this.$el.querySelector(".customer-panel .chat-window");
                if (chat) {
                    chat.scrollTop = chat.scrollHeight;
                }
            });
        }
    }
}
</script>


<style>
.agent-chat {
    font-family: "Poppins", sans-serif;
}

.chat-container {
    display: flex;
    height: 87vh;
    background: #f9f9fc;
}

.chat-window {
    flex: 2;
    display: flex;
    flex-direction: column;
    padding: 20px;
    background: white;
    border-right: 1px solid #ddd;
    margin: 10px;
    overflow-y: auto;
    max-height: 70vh;
    scroll-behavior: smooth;
}

.customer-panel {
    flex: 2;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 10px;
    margin: 10px;
    background: wheat;
}

.chat-message {
    max-width: 70%;
    margin: 10px 0;
    padding: 10px 15px;
    border-radius: 15px;
    font-size: 14px;
}

.chat-message.customer {
    background: #d3b5fa;
    align-self: flex-start;
}

.chat-message.agent {
    background: #d6d6f6;
    align-self: flex-end;
}

.chat-message.bot {
    align-self: center;
}

.happy {
    background: rgb(130, 243, 130)
}

.neutral {
    background: #f7f596;
}

.angry {
    background: rgb(238, 82, 82);
}

.chat-message.feedback {
    background: #f9dada;
    align-self: flex-end;
    text-align: center;
}

.chat-input {
    margin-top: auto;
    display: flex;
    gap: 10px;
}

.chat-input input {
    flex: 1;
    padding: 10px;
    border-radius: 8px;
    border: 1px solid #ccc;
}

.chat-input button {
    background: #d6b5fa;
    border: none;
    padding: 10px 16px;
    border-radius: 8px;
    cursor: pointer;
}

.end-chat-panel {
    margin-top: 10px;
    display: flex;
    gap: 10px;
    align-items: center;
}

.end-chat-panel input {
    flex: 1;
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid #ccc;
}

.end-chat-panel button {
    background: #2563eb;
    color: #fff;
    border: none;
    padding: 10px 18px;
    border-radius: 10px;
    cursor: pointer;
}

.chat-message.system {
    background: rgba(59, 130, 246, 0.15);
    color: #1e3a8a;
    align-self: center;
    font-style: italic;
}

.chat-message.error {
    background: #fee2e2;
    color: #991b1b;
    align-self: center;
    font-weight: 600;
}

.policy-window .policy-feed {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.policy-bubble {
    background: #fff;
    border-radius: 16px;
    padding: 14px 16px;
    box-shadow: 0 10px 30px rgba(79, 70, 229, 0.12);
    border: 1px solid rgba(124, 58, 237, 0.12);
    color: #1f2937;
    white-space: pre-line;
}

.policy-bubble.agent {
    background: linear-gradient(135deg, #e0d5ff, #f6f0ff);
    align-self: flex-end;
    border-color: transparent;
}

.policy-bubble.bot {
    background: #fdfbff;
}

.policy-bubble.error {
    background: #fee2e2;
    border-color: #fecaca;
    color: #7f1d1d;
}

.policy-bubble.loading {
    opacity: 0.75;
    font-style: italic;
}

.policy-text {
    margin: 0;
    font-size: 0.95rem;
    line-height: 1.6;
    word-wrap: break-word;
}

.policy-heading {
    font-weight: 600;
    color: #4f46e5;
    margin-top: 16px;
    margin-bottom: 8px;
    font-size: 1rem;
}

.policy-heading:first-child {
    margin-top: 0;
}

.policy-list-item {
    margin-left: 20px;
    margin-top: 6px;
    margin-bottom: 4px;
    padding-left: 12px;
    position: relative;
}

.policy-list-item::before {
    content: '•';
    position: absolute;
    left: 0;
    color: #7c3aed;
    font-weight: bold;
}

.policy-paragraph {
    margin-top: 8px;
    margin-bottom: 4px;
    line-height: 1.6;
}

.policy-paragraph:first-child {
    margin-top: 0;
}

.sentiment-box {
    background: #fff;
    border-radius: 10px;
    padding: 12px 14px;
    margin: 8px 10px;
    border: 1px solid rgba(0,0,0,0.06);
}
.sentiment-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
}
.sentiment-badge {
    padding: 4px 8px;
    border-radius: 999px;
    font-weight: 600;
    text-transform: capitalize;
}
.sentiment-badge.angry { background: #fecaca; color: #7f1d1d }
.sentiment-badge.frustrated { background: #fde68a; color: #92400e }
.sentiment-badge.positive { background: #bbf7d0; color: #065f46 }
.sentiment-badge.neutral { background: #f3f4f6; color: #374151 }
.sentiment-content { margin-bottom: 6px; color: #111827 }
.sentiment-advice { font-size: 0.9rem; color: #374151; opacity: 0.9 }


.info-panel {
  flex: 1;
  background: #e9e2f4;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 12px;
  border-left: 1px solid #ccc;
}

.bot-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #d6b5fa;
  padding: 10px 15px;
  border-radius: 10px;
  margin-bottom: 8px;
}

.bot-header h3 {
  font-size: 16px;
  font-weight: 600;
  color: #3b3b3b;
  margin: 0;
}


.input-bar {
    display: flex;
    gap: 10px;
}

.input-bar input {
    flex: 1;
    border-radius: 8px;
    border: none;
    padding: 12px;
}

.input-bar button {
    background: #d6b5fa;
    border: none;
    padding: 10px 16px;
    border-radius: 8px;
    cursor: pointer;
}


nav.agent-nav {
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    z-index: 100;
}
</style>
