import { defineStore } from 'pinia'
import Voice from '../services/voice'
import { useAuthStore } from './auth'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:5050'
const CONVERSATION_KEY = 'support_active_conversation'

function decodeBase64Audio(base64, contentType) {
  const binary = atob(base64)
  const buffer = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    buffer[index] = binary.charCodeAt(index)
  }
  return new Blob([buffer], { type: contentType || 'audio/wav' })
}

export const useChatStore = defineStore('chat', {
  state: () => ({
    conversationId: sessionStorage.getItem(CONVERSATION_KEY) || '',
    messages: [],
    lastIntent: '',
    lastGuardrail: null,
    loadingTranscript: false,
    sending: false,
    error: '',
    initialized: false,
    lastAgentMessageId: '',
  }),
  getters: {
    hasConversation: (state) => Boolean(state.conversationId),
    conversationMessages: (state) => state.messages,
    latestAgentMessage: (state) => [...state.messages].reverse().find((message) => message.role === 'agent') || null,
  },
  actions: {
    setConversation(id) {
      this.conversationId = id
      if (id) {
        sessionStorage.setItem(CONVERSATION_KEY, id)
      } else {
        sessionStorage.removeItem(CONVERSATION_KEY)
      }
    },
    reset() {
      this.setConversation('')
      this.messages = []
      this.lastIntent = ''
      this.lastGuardrail = null
      this.loadingTranscript = false
      this.sending = false
      this.error = ''
      this.initialized = false
      this.lastAgentMessageId = ''
    },
    async ensureConversation(metadata = {}) {
      if (this.conversationId) {
        return this.conversationId
      }
      const auth = useAuthStore()
      if (!auth.isAuthenticated) {
        throw new Error('User not authenticated')
      }
      const response = await fetch(`${API_BASE}/api/v1/conversations`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...auth.authHeader,
        },
        body: JSON.stringify({ channel: 'web', language: 'en-IN', ...metadata }),
      })
      const payload = await response.json()
      if (!response.ok) {
        throw new Error(payload.error || 'Unable to start conversation')
      }
      this.setConversation(payload.id)
      this.initialized = true
      this.messages = []
      return payload.id
    },
    async fetchTranscript() {
      if (!this.conversationId) {
        return []
      }
      const auth = useAuthStore()
      if (!auth.isAuthenticated) {
        throw new Error('User not authenticated')
      }
      this.loadingTranscript = true
      this.error = ''
      try {
        const response = await fetch(
          `${API_BASE}/api/v1/conversations/${this.conversationId}/messages`,
          {
            headers: {
              ...auth.authHeader,
            },
          },
        )
        const payload = await response.json()
        if (!response.ok) {
          throw new Error(payload.error || 'Unable to load messages')
        }
        this.messages = payload
        return payload
      } catch (error) {
        this.error = error instanceof Error ? error.message : 'Unknown error'
        throw error
      } finally {
        this.loadingTranscript = false
      }
    },
    async sendMessage(text, { metadata = {}, attachments = [] } = {}) {
      const trimmed = (text || '').trim()
      if (!trimmed) {
        return null
      }
      const auth = useAuthStore()
      if (!auth.isAuthenticated) {
        throw new Error('User not authenticated')
      }
      const conversationId = await this.ensureConversation()
      const userMessage = {
        id: crypto.randomUUID(),
        role: 'user',
        content: trimmed,
        metadata: { ...metadata, attachments: attachments.length ? attachments : undefined },
        created_at: new Date().toISOString(),
      }
      this.messages.push(userMessage)
      this.sending = true
      this.error = ''
      try {
        const response = await fetch(`${API_BASE}/api/v1/chat/turn`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...auth.authHeader,
          },
          body: JSON.stringify({
            conversation_id: conversationId,
            message: trimmed,
            metadata,
            attachments,
          }),
        })
        const payload = await response.json()
        if (!response.ok) {
          throw new Error(payload.error || 'Unable to contact agent')
        }
        this.lastIntent = payload.intent || ''
        this.lastGuardrail = payload.guardrail || null
        this.lastAgentMessageId = payload.agent_message_id || ''
        const agentMessage = {
          id: payload.agent_message_id || crypto.randomUUID(),
          role: 'agent',
          content: payload.response,
          metadata: {
            model: payload.model,
            intent: payload.intent,
            guardrail: payload.guardrail,
            citations: payload.citations,
          },
          created_at: new Date().toISOString(),
        }
        this.messages.push(agentMessage)
        return payload
      } catch (error) {
        this.error = error instanceof Error ? error.message : 'Unknown error'
        throw error
      } finally {
        this.sending = false
      }
    },
    async transcribeAudio(blob, { language = null, hints = '' } = {}) {
      // Use server-side STT API with automatic language detection
      try {
        // Convert blob to base64
        const arrayBuffer = await blob.arrayBuffer()
        const bytes = new Uint8Array(arrayBuffer)
        let binary = ''
        const chunkSize = 0x8000
        for (let i = 0; i < bytes.length; i += chunkSize) {
          binary += String.fromCharCode.apply(null, Array.from(bytes.subarray(i, i + chunkSize)))
        }
        const b64 = btoa(binary)
        
        // Don't send language - let server auto-detect for better accuracy
        // Only send language if explicitly provided
        const langCode = language ? (language.split('-')[0] || 'en') : null
        
        // Send to server STT endpoint
        const _BASE = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE)
          ? String(import.meta.env.VITE_API_BASE).replace(/\/$/, '')
          : API_BASE || ''
        const url = _BASE ? `${_BASE}/api/live-chat/voice/transcribe` : '/api/live-chat/voice/transcribe'
        
        const requestBody = { audio: b64 }
        // Don't send language - let server auto-detect for best accuracy
        // Only send if explicitly provided and user wants specific language
        // if (langCode) {
        //   requestBody.language = langCode
        // }
        
        const response = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(requestBody),
        })
        
        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}))
          throw new Error(errorData.message || errorData.error || 'Unable to transcribe audio')
        }
        
        const payload = await response.json()
        if (payload.error) {
          throw new Error(payload.message || payload.error || 'Speech-to-Text failed')
        }
        
        // Return payload with detected language
        return payload
      } catch (err) {
        throw new Error(`Speech-to-Text error: ${err.message || 'Unknown error'}`)
      }
    },
    async speak(text, language = 'en') {
      // Use Voice service which calls server-side TTS API only (no browser fallback)
      try {
        const success = await Voice.speak(text, { lang: language })
        if (!success) {
          throw new Error('Text-to-Speech failed')
        }
        return { synthesized: true }
      } catch (err) {
        throw new Error(`Text-to-Speech error: ${err.message || 'Unknown error'}`)
      }
    },
  },
})
