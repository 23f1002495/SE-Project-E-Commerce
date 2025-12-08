<template>
  <div class="service-page">
    <CustomerNavbar />

    <div class="service-inner">
      <aside class="left-sidebar" aria-label="Customer service sidebar">
        <div class="side-card hi">
          <h3>Hi, {{ userName }}</h3>
          <p class="muted">Welcome back — how can we help today?</p>
        </div>

        <nav class="side-actions" aria-label="Customer service actions">
          <button class="side-btn" :class="{ active: view === 'chat' }" @click="startChat">
            <span class="btn-ico">💬</span>
            <span>Start a chat</span>
          </button>
          <button class="side-btn" :class="{ active: view === 'chat-history' }" @click="setView('chat-history')">
            <span class="btn-ico">🕘</span>
            <span>Previous chats</span>
          </button>
          <button class="side-btn" :class="{ active: view === 'create' }" @click="setView('create')">
            <span class="btn-ico">✉️</span>
            <span>Create ticket</span>
          </button>
          <button class="side-btn" :class="{ active: view === 'history' }" @click="setView('history')">
            <span class="btn-ico">📚</span>
            <span>Tickets history</span>
          </button>
        </nav>
      </aside>

      <main class="main-area">
        <section class="recent-tickets" v-if="view === 'list' || view === 'history'">
          <h2 v-if="view === 'list'">Your recent tickets</h2>
          <h2 v-else>Tickets history</h2>
          <p id="tickets-desc" class="muted">A summary of your most recent support requests.</p>

          <div v-if="!isLoggedIn" class="muted">Sign in to view your support tickets.</div>
          <template v-else>
            <p v-if="ticketsLoading" class="muted">Loading tickets…</p>
            <p v-else-if="ticketsError" class="muted error">{{ ticketsError }}</p>

            <div class="table-wrap" v-else>
            <table class="tickets-table" role="table" aria-describedby="tickets-desc">
              <thead>
                <tr>
                  <th>TICKET</th>
                  <th>SUBJECT</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                  <tr v-for="(t, index) in tickets" :key="t.displayId ?? t.id" :style="{ animationDelay: (index * 80) + 'ms' }"
                  class="clickable" @click="openTicket(t)">
                    <td class="mono">{{ t.displayId ?? t.id }}</td>
                  <td>{{ t.subject }}</td>
                  <td><span :class="['status', t.status.toLowerCase()]">{{ t.status }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          </template>

        </section>
        <section v-if="view === 'create'" class="create-area">
          <TicketModal @created="onTicketCreated" @cancel="() => setView('list')" />
        </section>

        <section v-if="view === 'detail'" class="ticket-detail">
          <button class="back-btn" @click="setView('list')">← Back to tickets</button>
          <div v-if="selectedTicket" class="detail-card">
            <h2>{{ selectedTicket.subject }}</h2>
            <div class="meta">Status: <strong>{{ selectedTicket.status }}</strong> • Created: <em>{{ new
              Date(selectedTicket.createdAt).toLocaleString() }}</em></div>
            <div class="detail-message">
              <h4>Message</h4>
              <p>{{ selectedTicket.message }}</p>
            </div>

            <div class="comments">
              <h4>Comments</h4>
              <div v-if="(selectedTicket.comments || []).length === 0" class="muted">No comments yet.</div>
              <ul>
                <li v-for="c in (selectedTicket.comments || [])" :key="c.id">
                  <div class="comment-text">{{ c.text }}</div>
                  <div class="comment-meta muted">{{ new Date(c.createdAt).toLocaleString() }}</div>
                </li>
              </ul>

              <div v-if="canCommentOnTicket(selectedTicket)" class="add-comment">
                <textarea v-model="newComment" placeholder="Add a comment" rows="3"></textarea>
                <div class="actions"><button class="btn primary"
                    @click="() => { addComment(newComment); newComment = ''; }" :disabled="!newComment.trim()">Add
                    comment</button></div>
              </div>
              <div v-else class="muted">This ticket is closed — comments are read-only.</div>
            </div>
          </div>
        </section>

        <section v-if="view === 'chat'" class="chat-area">
          <div class="chat-header">
            <h2>Live chat</h2>
            <div class="header-controls">
              <select v-model="selectedLang" class="lang-select">
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="te">Telugu</option>
                <option value="ta">Tamil</option>
              </select>
              <button 
                class="voice-toggle-btn speaker-btn" 
                :class="{ active: voiceEnabled }" 
                @click="toggleVoice"
                :title="voiceEnabled ? 'Sound On - Click to turn off' : 'Sound Off - Click to turn on'"
              >
                {{ voiceEnabled ? '🔊' : '🔇' }}
              </button>
              <button class="end-btn" @click="endChat" v-if="sessionId && sessionStatus !== 'ended'" :disabled="sessionStatus === 'ended'">End</button>
            </div>
          </div>

          <div class="chat-box" ref="chatBox" role="log" aria-live="polite">
            <div v-for="(m, i) in messages" :key="m.id"
              :class="['message', m.sender === 'user' ? 'user' : (m.sender === 'bot' ? 'bot' : 'system')]">
              <div class="bubble">{{ m.text }}</div>
            </div>

            <div v-if="typing" class="message bot typing">
              <div class="bubble dots"> <span></span><span></span><span></span> </div>
            </div>


          </div>

          <div class="chat-input" aria-label="Send a message to support">
            <textarea v-model="messageText" @keydown="onKeydown" placeholder="Type your message and press Enter to send"
              rows="1" aria-label="Message" :disabled="sessionStatus === 'ended'" />

            <template v-if="!recognizing">
              <button class="mic-btn" :class="{ active: recognizing }" @click="toggleMic" :aria-pressed="recognizing" title="Voice input 🎙️">🎙️</button>
            </template>
            <template v-else>
              <button class="mic-btn active" @click="toggleMic" title="Stop recording" aria-label="Stop recording">⏹️ Stop</button>
            </template>

            <button class="send-btn" @click="sendMessage" :disabled="sending || !messageText.trim() || sessionStatus === 'ended'">Send</button>
          </div>

          <div v-if="chatError" class="muted error" style="margin-top:12px">{{ chatError }}</div>
          <div v-if="showRatingPrompt && !sessionRating" class="rating-panel">
            <p class="rating-title">How was our support today?</p>
            <div class="rating-buttons">
              <button v-for="score in [1,2,3,4,5]" :key="score" @click="submitRating(score)" :disabled="ratingSubmitting">
                {{ score }}
              </button>
            </div>
            <p class="muted" v-if="ratingError">{{ ratingError }}</p>
          </div>
          <div v-else-if="sessionRating && sessionRating > 0" class="rating-panel thankyou">
            <p>Thanks for rating us {{ sessionRating }}/5!</p>
          </div>
        </section>

        <section v-if="view === 'chat-history'" class="chat-history">
          <div class="chat-header">
            <h2>Previous chats</h2>
            <button class="refresh-btn" @click="fetchChatHistory" :disabled="chatHistoryLoading">
              {{ chatHistoryLoading ? 'Refreshing…' : 'Refresh' }}
            </button>
          </div>
          <p class="muted">Pick up right where you left off, or review a recent conversation.</p>
          <div v-if="!isLoggedIn" class="muted">Sign in to view earlier chats.</div>
          <template v-else>
            <p v-if="chatHistoryLoading" class="muted">Loading chats…</p>
            <p v-else-if="chatHistoryError" class="muted error">{{ chatHistoryError }}</p>
            <div v-else-if="!chatHistory.length" class="empty-state muted">You haven’t started any chats yet.</div>
            <ul v-else class="history-list">
              <li v-for="chat in chatHistory" :key="chat.sessionId" class="history-card">
                <div class="history-meta">
                  <strong>{{ formatDate(chat.startedAt) }}</strong>
                  <span class="status-pill" :class="(chat.status || '').toLowerCase()">{{ chat.status || 'active' }}</span>
                </div>
                <p class="history-snippet">
                  {{ chat.summary?.summaryText || chat.lastMessage || 'Conversation saved' }}
                </p>
                <div class="history-actions">
                  <button 
                    class="history-open" 
                    @click="openHistorySession(chat)"
                    :disabled="chatHistoryLoading"
                    type="button"
                  >
                    {{ chatHistoryLoading ? 'Loading...' : 'Open conversation' }}
                  </button>
                </div>
              </li>
            </ul>
          </template>
        </section>

      </main>
    </div>
  </div>
</template>

<script setup>
import CustomerNavbar from '../NavBars/CustomerNavbar.vue'
import TicketModal from './TicketModal.vue'
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import Voice from '../../services/voice'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:5050'
const CHAT_SESSION_STORAGE_KEY = 'customerLiveChatSessionId'
const defaultWelcomeMessage = [
  { id: 'welcome', sender: 'system', text: "Hi! I'm Shop Assist. Ask me about your orders, tickets, or products." },
]

const route = useRoute()
const auth = useAuthStore()
const isLoggedIn = computed(() => !!auth.isAuthenticated)
const userName = computed(() => auth.user?.fullname?.split(' ')[0] || 'Customer')

const view = ref('list')
const selectedLang = ref('en')
const LANG_STORAGE_KEY = 'customerLiveChatLang'
const langDirty = ref(false) // true once user explicitly changes dropdown

// Internal flag to control recognition lifecycle (avoids race with reactive ref)
let listeningActive = false
// Track the last final text to avoid duplicates
let lastFinalText = ''

// Restore previously chosen language from localStorage if available
if (typeof window !== 'undefined') {
  try {
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY)
    if (saved) selectedLang.value = saved
  } catch (e) {
    /* ignore localStorage errors */
  }
}

const tickets = ref([])
const ticketsLoading = ref(false)
const ticketsError = ref('')
const selectedTicket = ref(null)
const newComment = ref('')

const chatBox = ref(null)
const messages = ref([])
const messageText = ref('')
const sending = ref(false)
const typing = ref(false)
const recognizing = ref(false)
const chatError = ref('')
const sessionId = ref(null)
const sessionPoller = ref(null)
const sessionStatus = ref('idle')
const sessionRating = ref(null)
const showRatingPrompt = ref(false)
const ratingSubmitting = ref(false)
const ratingError = ref('')
const chatHistory = ref([])
const chatHistoryLoading = ref(false)
const chatHistoryError = ref('')
// Track last message count to detect new messages for voice playback
const lastMessageCount = ref(0)
const lastMessageIds = ref(new Set())
// Track spoken message texts to prevent duplicate TTS (by content hash)
const spokenMessageHashes = ref(new Set())

// Helper function to create a safe hash from Unicode text (works with Telugu, Hindi, etc.)
const createTextHash = (text) => {
  if (!text || !text.trim()) return ''
  try {
    // Use a simple hash function that works with Unicode
    // Convert string to array of char codes, sum them, and create a hash
    let hash = 0
    const str = text.trim()
    for (let i = 0; i < str.length; i++) {
      const char = str.charCodeAt(i)
      hash = ((hash << 5) - hash) + char
      hash = hash & hash // Convert to 32-bit integer
    }
    // Convert to positive hex string and take first 32 chars
    return Math.abs(hash).toString(16).padStart(8, '0').slice(0, 32)
  } catch (err) {
    // Fallback: use a simple string-based hash
    try {
      // Encode to UTF-8 first, then use btoa
      const utf8 = unescape(encodeURIComponent(text.trim()))
      return btoa(utf8).slice(0, 32).replace(/[^a-zA-Z0-9]/g, '')
    } catch (e) {
      // Last resort: use string length and first/last chars
      const str = text.trim()
      return `${str.length}_${str.slice(0, 10)}_${str.slice(-10)}`.slice(0, 32)
    }
  }
}

// TTS UI indicator state
const speakingActive = ref(false)
const speakVoiceName = ref('')
const speakSource = ref('')

// Voice On/Off toggle state (speaker symbol)
const VOICE_ENABLED_KEY = 'customerLiveChatVoiceEnabled'
const voiceEnabled = ref(false) // Default to OFF (speaker muted)

// Restore voice enabled state from localStorage
if (typeof window !== 'undefined') {
  try {
    const saved = window.localStorage.getItem(VOICE_ENABLED_KEY)
    if (saved !== null) {
      voiceEnabled.value = saved === 'true'
    }
    // If no saved value, default to false (off)
  } catch (e) {
    /* ignore localStorage errors */
  }
}

function _onSpeakStart(e) {
  try {
    const d = e && e.detail ? e.detail : {}
    speakingActive.value = true
    speakVoiceName.value = d.voiceName || ''
    speakSource.value = d.source || 'client'
  } catch (_) {}
}
function _onSpeakEnd(e) {
  try {
    speakingActive.value = false
    // keep last voice name visible briefly? we clear it now
    speakVoiceName.value = ''
    speakSource.value = ''
  } catch (_) {}
}
function _onVoiceError(e) {
  try {
    const d = e && e.detail ? e.detail : {}
    const errorMsg = d.message || d.error || 'Voice output error'
    chatError.value = errorMsg
    // Clear error after 10 seconds
    setTimeout(() => {
      if (chatError.value === errorMsg) {
        chatError.value = ''
      }
    }, 10000)
    try { console.error && console.error('Voice error:', d) } catch (_) {}
  } catch (_) {}
}

function toggleVoice() {
  voiceEnabled.value = !voiceEnabled.value
  // Save to localStorage
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(VOICE_ENABLED_KEY, String(voiceEnabled.value))
    } catch (e) {
      /* ignore localStorage errors */
    }
  }
  // If turning off, cancel any ongoing speech
  if (!voiceEnabled.value) {
    try {
      Voice.cancel()
    } catch (_) {}
  }
}

const endChat = async () => {
  if (!sessionId.value) {
    chatError.value = 'No active chat session to end.'
    return
  }
  if (sessionStatus.value === 'ended') {
    chatError.value = 'This chat has already ended.'
    return
  }
  
  try {
    const response = await fetch(`${API_BASE}/api/live-chat/session/${sessionId.value}/end`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.error || payload.message || 'Failed to end chat session.')
    }
    
    const payload = await response.json()
    sessionStatus.value = payload.status || 'ended'
    
    // Add system message confirming chat ended
    messages.value.push({
      id: 'end' + Date.now().toString().slice(-6),
      sender: 'system',
      text: 'You ended this chat. Start a new message to begin again.',
    })
    
    // Stop any ongoing voice recognition
    if (recognizing.value) {
      try {
        listeningActive = false
        Voice.stopRecognition()
        recognizing.value = false
      } catch (_) {}
    }
    
    // Stop any ongoing speech
    try {
      Voice.cancel()
    } catch (_) {}
    
    // Stop session polling
    stopSessionPolling()
    
    // Refresh chat history
    await fetchChatHistory()
    await scrollToBottom()
    
    // Show rating prompt if applicable
    evaluateRatingPrompt()
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : 'Failed to end chat session.'
    chatError.value = errorMessage
    try { console.error && console.error('Failed to end chat', error) } catch (_) {}
  }
}

const canCommentOnTicket = (ticket) => {
  if (!ticket) return false
  const status = (ticket.status || '').toLowerCase()
  return status !== 'resolved' && status !== 'closed'
}

const scrollToBottom = async () => {
  await nextTick()
  try { if (chatBox.value) chatBox.value.scrollTop = chatBox.value.scrollHeight } catch (e) { }
}

const setView = (v) => { view.value = v }

const setDefaultWelcome = () => {
  messages.value = [...defaultWelcomeMessage]
  resetSessionMeta()
}

const persistSessionId = (id) => {
  if (typeof window === 'undefined') return
  if (id) {
    window.localStorage.setItem(CHAT_SESSION_STORAGE_KEY, id)
  } else {
    window.localStorage.removeItem(CHAT_SESSION_STORAGE_KEY)
  }
}

const resetSessionMeta = () => {
  sessionStatus.value = 'active'
  sessionRating.value = null
  showRatingPrompt.value = false
  ratingSubmitting.value = false
  ratingError.value = ''
}

const evaluateRatingPrompt = () => {
  // Only show rating prompt if:
  // 1. Session is ended
  // 2. No rating has been submitted (rating is null, undefined, or 0)
  // 3. Session ID exists
  // Note: rating can be 0, so we check for null/undefined explicitly
  const hasRating = sessionRating.value !== null && sessionRating.value !== undefined && sessionRating.value > 0
  showRatingPrompt.value =
    sessionStatus.value === 'ended' &&
    !hasRating &&
    !!sessionId.value
}

const startChat = async () => {
  // Always start a new chat when user clicks "Start a chat"
  // Clear any existing session from localStorage
  const savedId = typeof window !== 'undefined' ? window.localStorage.getItem(CHAT_SESSION_STORAGE_KEY) : null
  if (savedId) {
    // Clear the old session ID from localStorage
    persistSessionId('')
  }
  // Stop any existing session polling
  stopSessionPolling()
  // Start a fresh new chat
  await startNewChat()
  setView('chat')
}

const loadTickets = async () => {
  if (!isLoggedIn.value) {
    tickets.value = []
    ticketsError.value = ''
    return
  }

  ticketsLoading.value = true
  ticketsError.value = ''
  try {
    const search = route?.query?.search ? String(route.query.search) : ''
    const qs = search ? `?search=${encodeURIComponent(search)}` : ''
    const response = await fetch(`${API_BASE}/api/tickets${qs}`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (response.status === 401) {
      throw new Error('Please sign in again to view tickets.')
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load tickets.')
    }
    const payload = await response.json()
    tickets.value = Array.isArray(payload)
      ? payload.map((ticket) => ({
        id: ticket.ticket_id,
        displayId: `TCK-${String(ticket.ticket_id).padStart(3, '0')}`,
        subject: ticket.subject,
        status: ticket.ticket_status,
        createdAt: ticket.date_created,
      }))
      : []
  } catch (err) {
    tickets.value = []
    ticketsError.value = err instanceof Error ? err.message : 'Unable to load tickets.'
  } finally {
    ticketsLoading.value = false
  }
}

const statusBadgeClass = (status) => {
  const normalized = (status || '').toLowerCase()
  if (normalized === 'accepted') return 'accepted'
  if (normalized === 'transferred') return 'transferred'
  if (normalized === 'closed' || normalized === 'ended' || normalized === 'resolved') return 'closed'
  return 'pending'
}

const readableChatStatus = (status) => {
  const normalized = (status || '').toLowerCase()
  if (normalized === 'accepted') return 'Accepted'
  if (normalized === 'transferred') return 'In queue'
  if (normalized === 'closed' || normalized === 'ended') return 'Closed'
  return 'Pending'
}

const fetchChatHistory = async () => {
  if (!isLoggedIn.value) {
    chatHistory.value = []
    chatHistoryError.value = ''
    return
  }
  chatHistoryLoading.value = true
  chatHistoryError.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/live-chat/history?limit=10`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (response.status === 401) {
      throw new Error('Please sign in again to view chats.')
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load chat history.')
    }
    const payload = await response.json()
    chatHistory.value = Array.isArray(payload.history) ? payload.history : []
  } catch (err) {
    chatHistory.value = []
    chatHistoryError.value = err instanceof Error ? err.message : 'Unable to load chat history.'
  } finally {
    chatHistoryLoading.value = false
  }
}

const fetchTicketDetail = async (ticketId) => {
  const response = await fetch(`${API_BASE}/api/tickets/${ticketId}`, {
    headers: {
      'Content-Type': 'application/json',
      ...auth.authHeader,
    },
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new Error(payload.message || 'Unable to load ticket details.')
  }
  const detail = await response.json()
  return {
    id: detail.ticket_id,
    displayId: `TCK-${String(detail.ticket_id).padStart(3, '0')}`,
    subject: detail.subject,
    status: detail.ticket_status,
    createdAt: detail.date_created,
    message: detail.description,
    comments: Array.isArray(detail.comments)
      ? detail.comments.map((c) => ({
        id: c.cmt_id || `c${crypto.randomUUID().slice(-6)}`,
        text: c.message,
        createdAt: c.created_at,
      }))
      : [],
  }
}

const onTicketCreated = async () => {
  await loadTickets()
  setView('list')
}

const openTicket = async (ticket) => {
  if (!ticket) return
  if (!isLoggedIn.value) return
  try {
    ticketsError.value = ''
    const detail = await fetchTicketDetail(ticket.id)
    selectedTicket.value = detail
    setView('detail')
    await scrollToBottom()
  } catch (err) {
    ticketsError.value = err instanceof Error ? err.message : 'Unable to load ticket details.'
    setView('list')
  }
}

const addComment = async (text) => {
  if (!selectedTicket.value || !isLoggedIn.value) return
  if (!canCommentOnTicket(selectedTicket.value)) {
    ticketsError.value = 'This ticket is closed — comments are read-only.'
    return
  }
  const trimmed = (text || '').trim()
  if (!trimmed) return
  try {
    const response = await fetch(`${API_BASE}/api/tickets/${selectedTicket.value.id}/comments`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: JSON.stringify({ ticket_msg: trimmed }),
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to add comment.')
    }
    selectedTicket.value = await fetchTicketDetail(selectedTicket.value.id)
    await loadTickets()
  } catch (err) {
    ticketsError.value = err instanceof Error ? err.message : 'Unable to add comment.'
  }
}

const openHistorySession = async (chat) => {
  // Defensive check for chat object and sessionId
  if (!chat) {
    try { console.warn && console.warn('Cannot open history session: chat is null or undefined') } catch (_) {}
    chatError.value = 'Invalid chat session. Please try refreshing the chat history.'
    return
  }
  
  // Try multiple possible property names for sessionId
  const sessionIdValue = chat.sessionId || chat.session_id || chat.id
  if (!sessionIdValue) {
    try { console.warn && console.warn('Cannot open history session: missing sessionId', chat) } catch (_) {}
    chatError.value = 'Chat session ID is missing. Please try refreshing the chat history.'
    return
  }
  
  try {
    sessionId.value = sessionIdValue
    persistSessionId(sessionIdValue)
    
    // Clear any previous errors
    chatError.value = ''
    
    // Pass isInitialLoad=true to prevent TTS from reading all existing messages when opening from history
    const loaded = await fetchSessionTranscript(sessionIdValue, true)
    
    // Set status from chat history if fetchSessionTranscript didn't set it
    // This ensures we can still open the chat even if the API call partially fails
    if (!sessionStatus.value || sessionStatus.value === 'idle') {
      const chatStatus = (chat.status || '').toLowerCase()
      if (chatStatus === 'ended' || chatStatus === 'closed' || chatStatus === 'resolved') {
        // Chat is ended - set status to 'ended' to disable messaging
        sessionStatus.value = 'ended'
      } else if (chatStatus && chatStatus !== 'idle') {
        // Use status from history if it indicates an active chat (active, transferred, accepted, etc.)
        sessionStatus.value = chatStatus
      } else {
        // Default to 'active' if we have a sessionId but no clear status
        // This ensures the end button shows for active chats
        sessionStatus.value = 'active'
      }
    } else {
      // If fetchSessionTranscript set a status, use it but normalize 'ended' variants
      const currentStatus = (sessionStatus.value || '').toLowerCase()
      if (currentStatus === 'ended' || currentStatus === 'closed' || currentStatus === 'resolved') {
        sessionStatus.value = 'ended'
      }
      // Otherwise keep the status as-is (active, transferred, accepted, etc.)
    }
    
    // Ensure rating prompt is evaluated after status and rating are set
    // This prevents showing the prompt for already-rated chats
    evaluateRatingPrompt()
    
    // Switch to chat view regardless of whether fetchSessionTranscript succeeded
    // This allows the user to see the chat even if there was a partial failure
    view.value = 'chat'
    
    // If messages weren't loaded, show an error but still allow viewing
    if (!loaded) {
      chatError.value = 'Unable to load full chat history. Some messages may be missing.'
      try { console.warn && console.warn('Failed to load session transcript for', chat.sessionId) } catch (_) {}
    }
    
    await scrollToBottom()
    
    // If chat is active, transferred, or accepted, start polling for new messages
    const status = (sessionStatus.value || '').toLowerCase()
    if (['active', 'transferred', 'accepted'].includes(status)) {
      startSessionPolling()
    }
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : 'Failed to open chat session.'
    chatError.value = errorMessage
    try { console.error && console.error('Error opening history session', error) } catch (_) {}
    // Still switch to chat view so user can see what happened
    view.value = 'chat'
  }
}

const sendMessage = async () => {
  const txt = (messageText.value || '').trim()
  if (!txt) return
  if (sessionStatus.value === 'ended') {
    chatError.value = 'This chat has ended. Please start a new chat if you need more help.'
    messageText.value = ''
    return
  }
  // CRITICAL: Stop any ongoing audio when user sends a new message
  try {
    Voice.cancel()
  } catch (_) {}
  const id = 'u' + Date.now().toString().slice(-6)
  messages.value.push({ id, sender: 'user', text: txt })
  messageText.value = ''
  sending.value = true
  typing.value = true
  chatError.value = ''
  await scrollToBottom()

  try {
    const headers = {
      'Content-Type': 'application/json',
      ...auth.authHeader,
    }
    
    const response = await fetch(`${API_BASE}/api/live-chat/message`, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        sessionId: sessionId.value,
        message: txt,
        targetLanguage: selectedLang.value,
      }),
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      // If session is ended, update status and show appropriate message
      if (payload.status === 'ended' || response.status === 403) {
        sessionStatus.value = 'ended'
        chatError.value = payload.error || payload.message || 'This chat session has ended. Please start a new chat if you need more help.'
        // Remove the user message that was just added since it failed
        messages.value = messages.value.filter(msg => msg.id !== id)
        return
      }
      throw new Error(payload.error || payload.message || 'Unable to get a response right now.')
    }

    if (payload.sessionId) {
      sessionId.value = payload.sessionId
      persistSessionId(sessionId.value)
    }
    const payloadStatus = (payload.status || '').toLowerCase()
    if (payload.status) {
      sessionStatus.value = payload.status
      evaluateRatingPrompt()
    }
    if (['transferred', 'accepted'].includes(payloadStatus)) {
      // Mark all current messages as seen to prevent re-speaking when polling starts
      messages.value.forEach(msg => {
        if (msg.id) lastMessageIds.value.add(msg.id)
        if (msg.text && msg.text.trim()) {
          const textHash = createTextHash(msg.text)
          if (textHash) spokenMessageHashes.value.add(textHash)
        }
      })
      // Cancel any ongoing speech before starting polling
      try {
        Voice.cancel()
      } catch (_) {}
      startSessionPolling()
    }

    if (payload.queued) {
      sessionStatus.value = 'transferred'
      evaluateRatingPrompt()
      const queuedMsgId = 'q' + Date.now().toString().slice(-6)
      const queuedText = 'Your case has been sent to a human agent. Hold tight while they review it.'
      messages.value.push({
        id: queuedMsgId,
        sender: 'system',
        text: queuedText,
      })
      // Update tracking so this message won't be spoken again
      lastMessageCount.value = messages.value.length
      lastMessageIds.value.add(queuedMsgId)
      // Mark all current messages as seen to prevent re-speaking when polling starts
      messages.value.forEach(msg => {
        if (msg.id) lastMessageIds.value.add(msg.id)
        if (msg.text) {
          const textHash = createTextHash(msg.text)
          if (textHash) spokenMessageHashes.value.add(textHash)
        }
      })
      // Cancel any ongoing speech before starting polling
      try {
        Voice.cancel()
      } catch (_) {}
      startSessionPolling()
      return
    }

    if (payload.reply && payload.reply.trim()) {
      const replyText = payload.reply.trim()
      const msgId = 'b' + Date.now().toString().slice(-6)
      messages.value.push({
        id: msgId,
        sender: 'bot',
        text: replyText,
      })
      // Update tracking
      lastMessageCount.value = messages.value.length
      lastMessageIds.value.add(msgId)
      // Track this message text to prevent duplicate TTS
          const textHash = createTextHash(replyText)
          if (textHash) spokenMessageHashes.value.add(textHash)
      
      // Speak bot reply in selected language (customer only, if voice is enabled)
      if (voiceEnabled.value) {
        try {
          try { console.debug && console.debug('Calling TTS for bot reply', { lang: selectedLang.value, text: replyText.slice(0, 50) }) } catch (_) {}
          Voice.speak(replyText, { lang: selectedLang.value })
        } catch (err) {
          try { console.warn && console.warn('Failed to speak bot reply', err) } catch (_) {}
        }
      }
    }

    if (payload.escalate) {
      const escalateMsgId = 'x' + Date.now().toString().slice(-6)
      const escalateText = 'I am transferring you to a human agent for further assistance. You will get an update shortly.'
      messages.value.push({
        id: escalateMsgId,
        sender: 'system',
        text: escalateText,
      })
      // Update tracking so this message won't be spoken again
      lastMessageCount.value = messages.value.length
      lastMessageIds.value.add(escalateMsgId)
      // Track this message text to prevent duplicate TTS
      const textHash = createTextHash(escalateText)
      if (textHash) spokenMessageHashes.value.add(textHash)
      // Mark all current messages as seen to prevent re-speaking when polling starts
      messages.value.forEach(msg => {
        if (msg.id) lastMessageIds.value.add(msg.id)
        if (msg.text) {
          const msgTextHash = createTextHash(msg.text)
          if (msgTextHash) spokenMessageHashes.value.add(msgTextHash)
        }
      })
      // Cancel any ongoing speech before starting polling
      try {
        Voice.cancel()
      } catch (_) {}
      startSessionPolling()
    }

  } catch (error) {
    const message = error instanceof Error ? error.message : 'Chat request failed.'
    chatError.value = message
    messages.value.push({
      id: 'e' + Date.now().toString().slice(-6),
      sender: 'system',
      text: message,
    })
  } finally {
    sending.value = false
    typing.value = false
    await scrollToBottom()
    await fetchChatHistory()
  }
}

const submitRating = async (value) => {
  if (!sessionId.value || ratingSubmitting.value) return
  ratingSubmitting.value = true
  ratingError.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/live-chat/rating`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: JSON.stringify({
        sessionId: sessionId.value,
        rating: value,
      }),
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.error || payload.message || 'Unable to submit rating.')
    }
    await response.json().catch(() => ({}))
    sessionRating.value = value
    showRatingPrompt.value = false
    messages.value.push({
      id: 'rating' + Date.now().toString().slice(-6),
      sender: 'system',
      text: `You rated this conversation ${value}/5. Thanks for your feedback!`,
    })
  } catch (error) {
    ratingError.value = error instanceof Error ? error.message : 'Unable to submit rating.'
  } finally {
    ratingSubmitting.value = false
  }
}

const onKeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}

onMounted(async () => {
  await loadTickets()
  await fetchChatHistory()
  await restoreExistingChat()
  // Listen for global voice speak events to show UI indicator
  try {
    window.addEventListener('voice:speak:start', _onSpeakStart)
    window.addEventListener('voice:speak:end', _onSpeakEnd)
    window.addEventListener('voice:error', _onVoiceError)
  } catch (_) {}
})

// Watch for search query changes
watch(
  () => route.query.search,
  () => {
    if (view.value === 'list' || view.value === 'history') {
      loadTickets()
    }
  }
)


watch(messages, () => {
  scrollToBottom()
})

// Persist user's language choice when it changes and notify backend
watch(selectedLang, async (val, oldVal) => {
  try {
    if (typeof window !== 'undefined') window.localStorage.setItem(LANG_STORAGE_KEY, val)
  } catch (e) { /* ignore */ }
  // Mark that the user has explicitly chosen a language in this session
  if (val !== oldVal) langDirty.value = true
  // If a live session exists, update the server so agent messages translate correctly
  if (sessionId.value && val) {
    try {
      await fetch(`${API_BASE}/api/live-chat/session/language`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...auth.authHeader },
        body: JSON.stringify({ sessionId: sessionId.value, language: val })
      })
    } catch (e) { /* non-fatal */ }
  }
})

watch(isLoggedIn, async (loggedIn) => {
  await loadTickets()
  if (loggedIn) {
    await fetchChatHistory()
    await restoreExistingChat()
  } else {
    chatHistory.value = []
    sessionId.value = null
    persistSessionId('')
    setDefaultWelcome()
    resetSessionMeta()
  }
})

// Generate stable message ID based on content and position
const generateStableMessageId = (msg, idx, allMsgs) => {
  // Try to use existing ID if available
  if (msg.id) return msg.id
  if (msg.message_id) return `msg-${msg.message_id}`
  
  // Create stable ID based on content hash and position
  const role = (msg.role || msg.sender || '').toString().toLowerCase() || 'user'
  const text = (msg.text || msg.content || msg.message || '').toString()
  
  // Use a simple hash of the text content for stability
  let hash = 0
  const textHash = text.slice(0, 50) // Use first 50 chars for hash
  for (let i = 0; i < textHash.length; i++) {
    const char = textHash.charCodeAt(i)
    hash = ((hash << 5) - hash) + char
    hash = hash & hash // Convert to 32-bit integer
  }
  
  // Include role and hash, but not index (to avoid changes when order shifts slightly)
  return `${role}-${Math.abs(hash)}-${idx}`
}

const mapTranscriptMessages = (msgs = []) => {
  const rawList = (Array.isArray(msgs) ? msgs : [])
    .filter((msg) => !msg.agentOnly)
    .map((msg, idx, arr) => {
      const role = (msg.role || msg.sender || '').toString().toLowerCase() || 'user'
      // Normalize roles: assistant -> bot, agent -> system (agent messages shown as system to customer), user -> user
      let sender = 'system'
      if (role === 'user') sender = 'user'
      else if (role === 'assistant' || role === 'bot') sender = 'bot'
      else if (role === 'agent') sender = 'system'

      // Normalize text from possible fields
      const text = (msg.text || msg.content || msg.message || '').toString()
      // Use the message text as returned by the server (server translates agent text when needed)
      const displayText = text

      return {
        id: generateStableMessageId(msg, idx, arr),
        sender,
        text: displayText,
      }
    })

  // Deduplicate consecutive messages with same sender and text
  return rawList.filter((msg, i) => {
    if (i === 0) return true
    const prev = rawList[i - 1]
    // Filter out if same sender AND same text
    if (msg.sender === prev.sender && msg.text === prev.text) {
      return false
    }
    return true
  })
}

const formatDate = (isoString) => {
  // Display timestamps in IST timezone (Asia/Kolkata) per user request.
  if (!isoString) return '—'
  try {
    const d = new Date(isoString)
    // Format in IST timezone using Asia/Kolkata
    try {
      return d.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })
    } catch (_err) {
      return d.toLocaleString('en-IN')
    }
  } catch (e) {
    return isoString
  }
}

const fetchSessionTranscript = async (targetSessionId = sessionId.value, isInitialLoad = false) => {
  if (!targetSessionId) return false
  try {
    // Include current language selection so only new messages are translated
    const url = new URL(`${API_BASE}/api/live-chat/session/${targetSessionId}`)
    url.searchParams.set('targetLanguage', selectedLang.value)
    const response = await fetch(url.toString(), {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (!response.ok) {
      // If session not found (404), stop polling and clear session
      if (response.status === 404) {
        stopSessionPolling()
        // Clear session ID if it matches the one we tried to fetch
        if (sessionId.value === targetSessionId) {
          sessionId.value = null
          persistSessionId('')
          // Reset to default welcome message
          setDefaultWelcome()
        }
      }
      return false
    }
    const payload = await response.json()
    if (Array.isArray(payload.messages)) {
      const newMessages = mapTranscriptMessages(payload.messages)
      
      // Create a map of existing messages by ID for efficient lookup
      const existingMessagesMap = new Map()
      messages.value.forEach(msg => {
        if (msg.id) existingMessagesMap.set(msg.id, msg)
      })
      
      // Merge new messages with existing ones, preserving existing message objects when IDs match
      const mergedMessages = newMessages.map(newMsg => {
        const existing = existingMessagesMap.get(newMsg.id)
        // If message ID exists and text hasn't changed, keep the existing object (preserves Vue reactivity)
        if (existing && existing.text === newMsg.text && existing.sender === newMsg.sender) {
          return existing
        }
        return newMsg
      })
      
      // If this is the initial load (page reload or restoring chat), initialize tracking BEFORE processing
      // This prevents all existing messages from being read out loud
      if (isInitialLoad || lastMessageCount.value === 0) {
        // Initialize tracking with all current messages - mark them as already seen
        lastMessageCount.value = mergedMessages.length
        lastMessageIds.value = new Set(mergedMessages.map(msg => msg.id).filter(Boolean))
        // Also track text content hashes to prevent duplicate TTS
        mergedMessages.forEach(msg => {
          if (msg.text && msg.text.trim()) {
            const textHash = createTextHash(msg.text)
            if (textHash) spokenMessageHashes.value.add(textHash)
          }
        })
        // Don't speak any messages on initial load - they're all old
        messages.value = mergedMessages
        // Still need to set status even on initial load - don't return yet
      }
      
      // For subsequent polls, only detect truly new messages
      // Find messages that weren't in our tracking set
      const trulyNewMessages = mergedMessages.filter(msg => {
        return !lastMessageIds.value.has(msg.id)
      })
      
      // Only speak bot/agent messages that are truly new (not in tracking set)
      if (trulyNewMessages.length > 0 && voiceEnabled.value) {
        const newBotOrAgentMessages = trulyNewMessages.filter(msg => {
          // Only speak bot, agent, or assistant messages (not user messages)
          return (msg.sender === 'bot' || msg.sender === 'agent' || msg.sender === 'assistant' || msg.sender === 'system') && msg.text && msg.text.trim()
        })
        
        // Speak each new bot/agent message (only one at a time, queue them)
        // But check both ID and text content to prevent duplicates
        for (const msg of newBotOrAgentMessages) {
          const msgId = msg.id
          const msgText = (msg.text || '').trim()
          if (!msgText) continue
          
          // Create a hash of the message text to check for duplicates
          const textHash = createTextHash(msgText)
          
          // Only speak if we haven't seen this message ID AND haven't spoken this text content
          if (!lastMessageIds.value.has(msgId) && !spokenMessageHashes.value.has(textHash)) {
            lastMessageIds.value.add(msgId)
            spokenMessageHashes.value.add(textHash)
            try {
              try { console.debug && console.debug('Calling TTS for new message', { 
                lang: selectedLang.value, 
                sender: msg.sender, 
                text: msgText.slice(0, 50) 
              }) } catch (_) {}
              // Use selected language for voice output
              // Voice.speak will queue messages automatically
              Voice.speak(msgText, { lang: selectedLang.value })
            } catch (err) {
              try { console.warn && console.warn('Failed to speak message', err) } catch (_) {}
            }
          } else {
            // Message already spoken, just track it
            if (msgId) lastMessageIds.value.add(msgId)
            if (textHash) spokenMessageHashes.value.add(textHash)
          }
        }
      }
      
      // Update tracking for all messages (including new ones)
      mergedMessages.forEach(msg => {
        if (msg.id && !lastMessageIds.value.has(msg.id)) {
          lastMessageIds.value.add(msg.id)
        }
      })
      
      // Only update messages if they've actually changed (prevents unnecessary re-renders)
      const messagesChanged = mergedMessages.length !== messages.value.length || 
        mergedMessages.some((msg, idx) => {
          const existing = messages.value[idx]
          return !existing || existing.id !== msg.id || existing.text !== msg.text
        })
      
      if (messagesChanged) {
        // Update tracking count
        lastMessageCount.value = mergedMessages.length
        messages.value = mergedMessages
      }
    }
    // Update session status from payload - IMPORTANT: do this even on initial load
    if (payload.status) {
      sessionStatus.value = payload.status
    } else if (targetSessionId && sessionId.value && (!sessionStatus.value || sessionStatus.value === 'idle')) {
      // If we have a sessionId but no status from payload, default to 'active'
      // This ensures the end button shows for active chats when loading from history
      sessionStatus.value = 'active'
    }
    // Set rating from payload - handle null, undefined, and 0 properly
    // Also check messages for rating confirmation message as fallback
    let ratingFound = false
    if (Object.prototype.hasOwnProperty.call(payload, 'rating')) {
      const ratingValue = payload.rating
      // Only set rating if it's a valid number > 0
      // Handle both number and string representations
      const numRating = typeof ratingValue === 'string' ? parseInt(ratingValue, 10) : ratingValue
      if (numRating !== null && numRating !== undefined && !isNaN(numRating) && numRating > 0) {
        sessionRating.value = numRating
        ratingFound = true
      }
    }
    
    // If rating not found in payload, check messages for rating confirmation
    if (!ratingFound && Array.isArray(payload.messages)) {
      for (const msg of payload.messages) {
        const text = (msg.text || msg.content || '').toLowerCase()
        // Check for rating message pattern: "rated the chat X/5"
        const ratingMatch = text.match(/rated the chat (\d+)\/5/i)
        if (ratingMatch) {
          const ratingNum = parseInt(ratingMatch[1], 10)
          if (ratingNum > 0 && ratingNum <= 5) {
            sessionRating.value = ratingNum
            ratingFound = true
            break
          }
        }
      }
    }
    
    // If still no rating found, set to null to allow rating prompt
    if (!ratingFound) {
      sessionRating.value = null
    }
    
    evaluateRatingPrompt()
    if (payload.sessionId) {
      sessionId.value = payload.sessionId
      persistSessionId(payload.sessionId)
    }
    // Don't override user's selected language from server
    // The user's dropdown selection (selectedLang) should always take precedence
    // Only update if no language has been selected yet (first time)
    if (payload.language && !langDirty.value && selectedLang.value === 'en') {
      // Only set if user hasn't explicitly chosen a language and it's still default
      selectedLang.value = payload.language
      try {
        if (typeof window !== 'undefined') window.localStorage.setItem(LANG_STORAGE_KEY, payload.language)
      } catch (e) { /* ignore storage errors */ }
    }
    const status = (payload.status || '').toLowerCase()
    if (['transferred', 'accepted'].includes(status)) {
      startSessionPolling()
    } else if (['ended', 'closed', 'resolved'].includes(status)) {
      stopSessionPolling()
    }
    return true
  } catch (err) {
    console.warn('Failed to fetch transcript', err)
    return false
  }
}

const restoreExistingChat = async () => {
  // Try to restore previous chat for both logged-in and guest users
  const savedId = typeof window !== 'undefined' ? window.localStorage.getItem(CHAT_SESSION_STORAGE_KEY) : null
  if (savedId) {
    sessionId.value = savedId
    // Pass isInitialLoad=true to prevent TTS from reading all existing messages
    const restored = await fetchSessionTranscript(savedId, true)
    if (restored) {
      // Tracking is already set in fetchSessionTranscript when isInitialLoad=true
      // Keep current view as-is; user can switch to Chat to continue
      return
    }
  }
  setDefaultWelcome()
}

const startNewChat = async () => {
  // Stop any existing session polling
  stopSessionPolling()
  // Clear session ID completely
  sessionId.value = null
  persistSessionId('')
  // Reset all UI state
  setDefaultWelcome()
  messageText.value = ''
  chatError.value = ''
  typing.value = false
  sending.value = false
  resetSessionMeta()
  // Reset message tracking for voice
  lastMessageCount.value = 0
  lastMessageIds.value.clear()
  // Ensure no old messages are displayed
  messages.value = [...defaultWelcomeMessage]
}

const startSessionPolling = () => {
  if (!sessionId.value) return
  if (sessionPoller.value) return
  // If tracking is not initialized (lastMessageCount is 0 but we have messages), 
  // treat the first poll as initial load to prevent reading all messages
  const isFirstPoll = lastMessageCount.value === 0 && messages.value.length > 0
  sessionPoller.value = setInterval(() => fetchSessionTranscript(), 4000)
  // First poll: if tracking not initialized, treat as initial load
  fetchSessionTranscript(sessionId.value, isFirstPoll)
}

const stopSessionPolling = () => {
  if (sessionPoller.value) {
    clearInterval(sessionPoller.value)
    sessionPoller.value = null
  }
}

onBeforeUnmount(() => {
  stopSessionPolling()
  try { Voice.stopRecognition() } catch (_) {}
  try {
    window.removeEventListener('voice:speak:start', _onSpeakStart)
    window.removeEventListener('voice:speak:end', _onSpeakEnd)
    window.removeEventListener('voice:error', _onVoiceError)
  } catch (_) {}
})

// Toggle microphone for voice input (speech-to-text)
const toggleMic = async () => {
  if (!Voice.isRecognitionSupported()) {
    chatError.value = 'Voice input is not supported in this browser.'
    return
  }
  // Reset tracking when starting/stopping
  if (recognizing.value) {
    lastFinalText = ''
    // Stop any existing recognition before starting new one
    try { Voice.stopRecognition() } catch (_) {}
  }
  // Helper to start recognition with our handlers so we can restart onEnd
  function startListening() {
    lastFinalText = '' // Reset when starting new recognition
    // Use 'auto' for automatic language detection, or pass selected language
    const rec = Voice.startRecognition({
      lang: 'auto',  // Enable automatic language detection
      interimResults: true,
      continuous: true,
      onResult: ({ finalText, interimText }) => {
        try {
          if (typeof finalText === 'string' && finalText.trim()) {
            const finalTrimmed = finalText.trim()
            
            // Check if this is the same final text we just processed (avoid duplicates)
            if (finalTrimmed === lastFinalText) {
              return
            }
            
            // Get current text before updating lastFinalText
            let currentText = messageText.value || ''
            
            // Remove the previous lastFinalText if it exists in current text
            // This allows us to replace partial results with complete ones
            if (lastFinalText && currentText.includes(lastFinalText)) {
              // Remove the old final text to avoid duplication
              currentText = currentText.replace(lastFinalText, '').trim()
            }
            
            // Check if the new final text is already in the message (prevent duplicates)
            // But allow if it's part of a longer sentence being built
            if (currentText && currentText.includes(finalTrimmed) && !currentText.endsWith(finalTrimmed)) {
              // Text already exists in middle, skip but update tracking
              lastFinalText = finalTrimmed
              return
            }
            
            // Update last final text for next comparison
            lastFinalText = finalTrimmed
            
            // Append the new final text (accumulate complete sentences)
            // This builds up the complete sentence as user speaks
            // Only append if it's not already at the end (avoid duplicates)
            if (!currentText.endsWith(finalTrimmed)) {
              const space = currentText && !currentText.endsWith(' ') ? ' ' : ''
              messageText.value = currentText + space + finalTrimmed
            }
          } else if (typeof interimText === 'string' && interimText && interimText.trim()) {
            // For interim text, show it after the final text
            const currentText = messageText.value || ''
            // Remove any previous interim text by keeping only up to lastFinalText
            let baseText = currentText
            if (lastFinalText && currentText.includes(lastFinalText)) {
              // Keep everything up to and including lastFinalText, remove interim after it
              const parts = currentText.split(lastFinalText)
              baseText = parts[0] + lastFinalText
            }
            // Only update if interim text is different from what we already have
            const currentInterim = baseText.replace(lastFinalText || '', '').trim()
            if (currentInterim !== interimText.trim()) {
              messageText.value = baseText.trim() + (baseText.trim() ? ' ' : '') + interimText.trim()
            }
          }
          try {
            console.debug && console.debug('CustomerService STT', { interimText, finalText, messageText: messageText.value, timestamp: new Date().toISOString() })
          } catch (_) {}
        } catch (_) {}
      },
      onError: () => { if (!listeningActive) recognizing.value = false },
      onEnd: () => {
        try { console.debug && console.debug('CustomerService STT:onend', { listeningActive, timestamp: new Date().toISOString() }) } catch (_) {}
        // Use non-reactive flag to avoid race conditions with recognizing ref
        if (listeningActive) {
          setTimeout(() => { try { startListening() } catch (_) { listeningActive = false; recognizing.value = false } }, 200)
        } else {
          recognizing.value = false
        }
      },
    })
    return rec
  }

  if (recognizing.value) {
    // Stop requested by user: stop recognition and send accumulated text
    listeningActive = false
    try { Voice.stopRecognition() } catch (_) {}
    recognizing.value = false
    setTimeout(() => {
      try { if (messageText.value && messageText.value.trim()) sendMessage() } catch (_) {}
    }, 200)
    return
  }
  // Ensure microphone permission is granted first (prompts user if needed)
  const perm = await Voice.requestMicPermission().catch(() => ({ granted: false, reason: 'error' }))
  if (!perm || !perm.granted) {
    listeningActive = false
    if (perm && perm.reason === 'denied') {
      chatError.value = 'Microphone access was denied. Please allow microphone access in your browser.'
    } else if (perm && perm.reason === 'unavailable') {
      chatError.value = 'Microphone is not available on this device.'
    } else {
      chatError.value = 'Microphone access denied or unavailable. Please allow microphone access.'
    }
    recognizing.value = false
    return
  }

  // Start recognition: set internal active flag first to avoid races
  listeningActive = true
  try {
    const rec = startListening()
    if (!rec) {
      listeningActive = false
      chatError.value = 'Unable to start microphone. Check permissions.'
      try { console.warn && console.warn('CustomerService: Voice.startRecognition returned null') } catch (_) {}
      recognizing.value = false
      return
    }
    recognizing.value = true
  } catch (e) {
    listeningActive = false
    chatError.value = 'Unable to start microphone. Check permissions and try again.'
    recognizing.value = false
  }
}
</script>

<style scoped>
.service-page {
  --accent-1: #60c5ff;
  --accent-2: #7ef0b6;
  --bg: #ffffff;
  --muted: #50606f;
  min-height: 100vh;
  position: relative;
  font-family: Inter, Arial, sans-serif;
}

.service-inner {
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 28px;
  max-width: 1200px;
  margin: 24px auto;
  padding: 12px;
  box-sizing: border-box;
  max-height: 76vh;
}

.left-sidebar {
  background: linear-gradient(180deg, rgba(226, 145, 107, 0.98), rgba(245, 249, 255, 0.98));
  border-radius: 18px;
  padding: 18px;
  box-shadow: 0 20px 50px rgba(8, 20, 40, 0.06);
  border: 1px solid rgba(12, 20, 40, 0.04);
  height: calc(100vh - 120px);
  position: sticky;
  top: 64px;
  display: flex;
  flex-direction: column;
  max-height: 76vh;
}

.side-card.hi {
  padding: 18px 12px;
  border-radius: 12px;
  background: linear-gradient(180deg, rgba(246, 250, 255, 0.95), rgba(224, 202, 159, 0.9));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.6);
  transform-origin: left center;
  animation: floatSoft 5s ease-in-out infinite;
}

.side-card.hi h3 {
  margin: 0 0 6px;
  font-size: 1.12rem;
}

.muted {
  color: var(--muted);
  font-size: 0.92rem;
}

.muted.error {
  color: #b91c1c;
  font-weight: 600;
}

.side-actions {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.side-btn {
  display: flex;
  align-items: center;
  gap: 10px;
  background: linear-gradient(90deg, rgba(235, 225, 231, 0.98), rgba(185, 231, 251, 0.98));
  border: 2px solid rgba(66, 190, 243, 0.12);
  padding: 12px 14px;
  border-radius: 14px;
  text-align: left;
  cursor: pointer;
  font-weight: 800;
  transition: transform .18s cubic-bezier(.2, .9, .3, 1), box-shadow .18s ease, background-color .18s ease;
  box-shadow: 0 6px 18px rgba(6, 12, 22, 0.06);
}

.side-btn .btn-ico {
  font-size: 1.05rem;
  width: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.side-btn:hover {
  transform: translateY(-6px) scale(1.01);
  box-shadow: 0 18px 40px rgba(10, 20, 40, 0.08);
}

.side-btn.active {
  background: linear-gradient(90deg, rgba(96, 197, 255, 0.12), rgba(126, 240, 182, 0.06));
  border-color: rgba(30, 150, 220, 0.18);
  box-shadow: 0 22px 60px rgba(24, 70, 120, 0.08);
  transform: translateY(-6px);
}

.side-btn.active::after {
  content: '';
  position: absolute;
  left: 8px;
  top: 8px;
  bottom: 8px;
  width: 4px;
  background: linear-gradient(180deg, var(--accent-1), var(--accent-2));
  border-radius: 6px;
}

.main-area {
  background: rgba(244, 222, 203, 0.98);
  border-radius: 16px;
  padding: 20px;
  box-shadow: 0 16px 40px rgba(8, 18, 30, 0.06);
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  overflow: hidden;
  /* prevent page overflow */
  max-height: 76vh;
  overflow-y: auto;
}

.recent-tickets h2 {
  margin: 0 0 6px;
}

.table-wrap {
  margin-top: 14px;
  overflow: auto;
}

.tickets-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0 8px;
  min-width: 560px;
  border-radius: 20px;
  table-layout: fixed;
}

.tickets-table thead th {
  font-weight: 800;
  font-size: 0.95rem;
  padding: 12px 14px;
  color: #0b2740;
  text-transform: uppercase;
  letter-spacing: 0.6px;
  background: rgb(250, 182, 104, 0.5);
  text-align: left;
  vertical-align: middle;
}

.tickets-table thead th:first-child {
  width: 140px;
  padding-left: 16px;
}

.tickets-table thead th:nth-child(2) {
  width: auto;
}

.tickets-table thead th:last-child {
  width: 120px;
  text-align: center;
  padding-right: 16px;
}

.tickets-table tbody tr {
  background: linear-gradient(180deg, rgba(255, 255, 255, 1), rgb(163, 216, 251));
  box-shadow: 0 8px 20px rgba(10, 20, 40, 0.04);
  transform-origin: left center;
  animation: rowIn .48s cubic-bezier(.2, .9, .3, 1) both;
  transition: transform .22s cubic-bezier(.2, .9, .3, 1), box-shadow .2s ease;
  border-radius: 20px;
}

.tickets-table tbody tr:hover {
  transform: translateY(-8px) scale(1.01);
  box-shadow: 0 26px 60px rgba(8, 20, 40, 0.08);
}

.tickets-table tbody tr.clickable {
  cursor: pointer;
}

.tickets-table td {
  padding: 14px;
  vertical-align: middle;
  text-align: left;
}

.tickets-table td:first-child {
  width: 140px;
  font-weight: 800;
  color: #07334a;
  padding-left: 16px;
}

.tickets-table td:nth-child(2) {
  width: auto;
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.tickets-table td:last-child {
  width: 120px;
  text-align: center;
  padding-right: 16px;
}

.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, "Roboto Mono", monospace;
  color: #0b4b66;
}

.status {
  padding: 6px 12px;
  border-radius: 999px;
  font-weight: 700;
  display: inline-block;
  text-align: center;
  min-width: 70px;
  text-transform: capitalize;
}

.status.open {
  background: linear-gradient(90deg, #fff6ea, #fff1e0);
  color: #b45c00;
}

.status.pending {
  background: linear-gradient(90deg, #fffaf2, #fff7f0);
  color: #b77a00;
}

.status.resolved {
  background: linear-gradient(90deg, #f2fff6, #ecfff2);
  color: #0a7a3b;
}

.chat-box {
  flex: 1;
  background: linear-gradient(180deg, rgba(250, 252, 255, 1), rgba(255, 255, 255, 1));
  border-radius: 12px;
  padding: 5px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.6);
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-y: auto;
  height: 58vh;
  scroll-behavior: smooth;
}

.message {
  max-width: 76%;
  padding: 10px 12px;
  border-radius: 12px;
}

.message.system {
  background: linear-gradient(90deg, #eef6ff, #f7fbff);
  align-self: flex-start;
  color: #08456a;
  box-shadow: 0 8px 20px rgba(6, 12, 22, 0.04);
  transform: translateY(0);
  animation: floatSoft .9s ease 1;
}

.message.user {
  background: linear-gradient(90deg, #fff7f7, #fffaf7);
  align-self: flex-end;
  color: #3a2b2b;
  box-shadow: 0 8px 20px rgba(6, 12, 22, 0.04);
}

.message.bot {
  background: linear-gradient(90deg, #f0fbff, #eefbff);
  align-self: flex-start;
  color: #063e5a;
  box-shadow: 0 8px 18px rgba(6, 12, 22, 0.04);
}

.message .bubble {
  display: inline-block;
  max-width: 60ch;
}

.chat-input {
  display: flex;
  align-items: center;
  margin-top: 12px;
}

.chat-input textarea {
  flex: 1;
  min-height: 20px;
  max-height: 140px;
  resize: none;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(10, 20, 30, 0.06);
  box-shadow: 0 8px 20px rgba(6, 12, 22, 0.03) inset;
  font-family: inherit;
}

.chat-input .send-btn {
  background: linear-gradient(90deg, var(--accent-1), var(--accent-2));
  color: #fff;
  border: none;
  padding: 10px 14px;
  border-radius: 10px;
  font-weight: 800;
  cursor: pointer;
  box-shadow: 0 12px 30px rgba(30, 120, 200, 0.12);
  transition: transform .16s ease, box-shadow .16s ease;
}

.chat-input .send-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.chat-input .send-btn:hover:not(:disabled) {
  transform: translateY(-4px);
  box-shadow: 0 18px 40px rgba(30, 120, 200, 0.14);
}

.rating-panel {
  margin-top: 16px;
  background: rgba(255, 255, 255, 0.85);
  border-radius: 12px;
  padding: 14px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.6);
  text-align: center;
}

.rating-panel.thankyou {
  background: rgba(126, 240, 182, 0.18);
}

.rating-title {
  margin: 0 0 8px;
  font-weight: 700;
  color: #0b2740;
}

.rating-buttons {
  display: flex;
  justify-content: center;
  gap: 10px;
}

.rating-buttons button {
  width: 40px;
  height: 40px;
  border-radius: 999px;
  border: none;
  background: linear-gradient(90deg, var(--accent-1), var(--accent-2));
  color: white;
  font-weight: 800;
  cursor: pointer;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.08);
}

.rating-buttons button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.chat-history {
  background: #fff7f1;
  border-radius: 14px;
  padding: 16px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.4);
  min-height: 300px;
}

.history-list {
  list-style: none;
  padding: 0;
  margin: 18px 0 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.history-card {
  background: linear-gradient(120deg, rgba(255, 255, 255, 0.92), rgba(199, 230, 250, 0.92));
  border-radius: 14px;
  padding: 14px;
  box-shadow: 0 12px 34px rgba(10, 20, 40, 0.08);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.history-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 0.95rem;
}

.status-pill {
  padding: 4px 10px;
  border-radius: 999px;
  font-weight: 700;
  text-transform: capitalize;
  background: rgba(6, 83, 126, 0.12);
  color: #064b7e;
}

.status-pill.transferred {
  background: rgba(224, 102, 51, 0.15);
  color: #b04b1a;
}

.status-pill.accepted {
  background: rgba(96, 197, 255, 0.2);
  color: #045b7c;
}

.status-pill.resolved,
.status-pill.closed,
.status-pill.ended {
  background: rgba(91, 227, 171, 0.2);
  color: #06603d;
}

.history-snippet {
  margin: 0;
  color: #123248;
  font-weight: 600;
}

.history-actions {
  display: flex;
  justify-content: flex-end;
}

.history-open {
  background: linear-gradient(90deg, #8fd7ff, #8ef5c8);
  border: none;
  border-radius: 10px;
  padding: 8px 14px;
  font-weight: 700;
  cursor: pointer;
  color: #093049;
  box-shadow: 0 12px 24px rgba(9, 48, 73, 0.12);
  transition: transform 0.2s ease, opacity 0.2s ease;
  pointer-events: auto;
  position: relative;
  z-index: 1;
}

.history-open:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 16px 32px rgba(9, 48, 73, 0.18);
}

.history-open:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

.refresh-btn {
  border: none;
  background: rgba(255, 255, 255, 0.8);
  border-radius: 999px;
  padding: 6px 14px;
  font-weight: 700;
  cursor: pointer;
  color: #0b4b66;
  box-shadow: 0 8px 20px rgba(11, 75, 102, 0.12);
}

.refresh-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.empty-state {
  padding: 24px;
  background: rgba(255, 255, 255, 0.7);
  border-radius: 12px;
  text-align: center;
  border: 1px dashed rgba(9, 48, 73, 0.18);
}

.message.typing .dots {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}

.message.typing .dots span {
  width: 8px;
  height: 8px;
  background: #1f9fe6;
  border-radius: 999px;
  display: inline-block;
  opacity: 0.85;
  transform: translateY(0);
  animation: dot 1s infinite linear;
}

.message.typing .dots span:nth-child(2) {
  animation-delay: .12s
}

.message.typing .dots span:nth-child(3) {
  animation-delay: .28s
}

.mic-btn {
  background: linear-gradient(90deg, #c3e2f8, #a9faf9);
  color: #333;
  border: none;
  padding: 10px 14px;
  border-radius: 10px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 12px 30px rgba(30, 120, 200, 0.1);
  transition: transform .16s ease, box-shadow .16s ease;
  position: relative;
}

.mic-btn:hover {
  transform: translateY(-4px);
  box-shadow: 0 18px 40px rgba(30, 120, 200, 0.15);
}

.mic-btn.active {
  outline: 2px solid #1f9fe6;
  box-shadow: 0 18px 40px rgba(30, 120, 200, 0.22);
}

.mic-btn.active::after {
  content: '';
  position: absolute;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: -1;
  background: rgba(31, 159, 230, 0.12);
  animation: micPulse 1.6s ease-out infinite;
}

@keyframes micPulse {
  0% { transform: translate(-50%, -50%) scale(0.9); opacity: 0.9 }
  50% { transform: translate(-50%, -50%) scale(1.25); opacity: 0.35 }
  100% { transform: translate(-50%, -50%) scale(1.6); opacity: 0 }
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
  gap: 16px;
}

.chat-header .header-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.chat-header h2 {
  margin: 0;
  font-weight: 700;
  color: #222;
}

.lang-select {
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid #ccc;
  background: #e9f3ff;
  font-weight: 600;
  color: #333;
  cursor: pointer;
  transition: all 0.2s ease;
}
.lang-select:hover {
  background: #d8ebff;
}

.voice-toggle-btn.speaker-btn {
  min-width: 40px;
  width: 40px;
  height: 36px;
  padding: 0;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  border: 1px solid #ddd;
  background: #fff;
  color: #666;
  cursor: pointer;
  transition: all 0.2s ease;
  margin-left: 0;
}

.voice-toggle-btn.speaker-btn:hover {
  background: #f5f5f5;
  border-color: #bbb;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.voice-toggle-btn.speaker-btn.active {
  background: #e8f5e9;
  border-color: #4caf50;
  color: #2e7d32;
  box-shadow: 0 2px 8px rgba(76, 175, 80, 0.2);
}

.voice-toggle-btn {
  padding: 8px 16px;
  border-radius: 8px;
  border: 2px solid #ff9500;
  background: #fff;
  font-weight: 700;
  color: #ff9500;
  cursor: pointer;
  transition: all 0.2s ease;
  margin-left: 8px;
  font-size: 0.9rem;
}

.end-btn {
  padding: 8px 16px;
  border-radius: 8px;
  border: 2px solid #e74c3c;
  background: #fff;
  font-weight: 700;
  color: #e74c3c;
  cursor: pointer;
  transition: all 0.2s ease;
  margin-left: 0;
  font-size: 0.9rem;
}

.end-btn:hover {
  background: #ffe6e6;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(231, 76, 60, 0.2);
}

.tts-indicator {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: 0;
  background: rgba(0,0,0,0.05);
  padding: 6px 8px;
  border-radius: 8px;
}
.tts-indicator .dot {
  width: 8px;
  height: 8px;
  background: #1f9fe6;
  border-radius: 50%;
  box-shadow: 0 0 8px rgba(31,159,230,0.6);
  animation: micPulse 1.6s ease-out infinite;
}
.tts-indicator small {
  font-size: 0.76rem;
  color: #233;
}



@keyframes dot {
  0% {
    transform: translateY(0);
    opacity: .6
  }

  50% {
    transform: translateY(-6px);
    opacity: 1
  }

  100% {
    transform: translateY(0);
    opacity: .6
  }
}

@keyframes floatSoft {
  0% {
    transform: translateY(0)
  }

  50% {
    transform: translateY(-4px)
  }

  100% {
    transform: translateY(0)
  }
}

@keyframes rowIn {
  from {
    transform: translateY(12px) scale(.995);
    opacity: 0
  }

  to {
    transform: translateY(0) scale(1);
    opacity: 1
  }
}


@media (prefers-reduced-motion: reduce) {

  .side-card.hi,
  .tickets-table tbody tr,
  .side-btn,
  .message {
    animation: none !important;
    transition: none !important;
  }
}

@media (max-width: 880px) {
  .service-inner {
    grid-template-columns: 1fr;
  }

  .left-sidebar {
    position: relative;
    height: auto;
    top: 0;
    flex-direction: row;
    gap: 12px;
    overflow: auto;
    padding: 12px;
  }

  .side-actions {
    flex-direction: row;
  }

  .side-btn {
    min-width: 140px;
  }
}

.ticket-detail .detail-card {
  background: linear-gradient(180deg, #fff, #fbfdff);
  padding: 18px;
  border-radius: 12px;
  box-shadow: 0 20px 60px rgba(6, 12, 22, 0.06);
}

.ticket-detail .meta {
  margin: 10px 0;
  color: var(--muted)
}

.ticket-detail .detail-message {
  margin: 12px 0;
}

.ticket-detail .comments ul {
  list-style: none;
  padding: 0;
  margin: 8px 0;
  display: flex;
  flex-direction: column;
  gap: 8px
}

.ticket-detail .comments li {
  background: #fff;
  padding: 10px;
  border-radius: 8px;
  box-shadow: 0 8px 22px rgba(6, 12, 22, 0.04)
}

.ticket-detail textarea {
  width: 100%;
  padding: 10px;
  border-radius: 8px;
  border: 1px solid rgba(10, 20, 30, 0.06);
}

.back-btn {
  background: transparent;
  border: none;
  color: #0b5f8d;
  font-weight: 800;
  margin-bottom: 12px;
  cursor: pointer
}

</style>
