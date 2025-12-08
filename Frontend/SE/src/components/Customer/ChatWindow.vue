<template>
  <div
    class="chat-widget"
    :class="{ minimized: !isOpen, dragging: isDragging }"
    :style="widgetStyle"
    ref="widgetRef"
  >
    <button
      v-if="!isOpen"
      type="button"
      class="chat-toggle"
      @click="openChat"
      title="Customer support"
      aria-label="Open customer support chat"
    >
      CS
    </button>
    <section v-else class="chat-shell" aria-labelledby="support-chat-heading">
      <header class="chat-header" @pointerdown="startDrag">
        <div class="chat-header-main">
          <h2 id="support-chat-heading">Customer Support Agent</h2>
          <p class="chat-subtitle">Ask about orders, refunds, and policy questions.</p>
        </div>
        <div class="header-actions">
          <div
            v-if="chatStore.lastIntent || chatStore.lastGuardrail?.status"
            class="chat-meta"
          >
            <span
              v-if="chatStore.lastIntent"
              class="intent-pill"
              :title="`Latest intent: ${chatStore.lastIntent}`"
            >
              Intent: {{ chatStore.lastIntent }}
            </span>
            <span
              v-if="chatStore.lastGuardrail?.status"
              class="guardrail-pill"
              :class="{ warn: chatStore.lastGuardrail?.status !== 'pass' }"
            >
              Guardrail: {{ chatStore.lastGuardrail.status }}
            </span>
          </div>
          <button
            type="button"
            class="minimize-btn"
            @click="minimizeChat"
            @pointerdown.stop
            aria-label="Minimize chat window"
          >
            <span aria-hidden="true">-</span>
          </button>
        </div>
      </header>

    <div v-if="!isAuthenticated" class="chat-placeholder">
      <p>Please sign in to start a conversation with the assistant.</p>
    </div>

    <div v-else class="chat-body">
      <div class="transcript" ref="transcriptEl" role="log" aria-live="polite">
        <article
          v-for="message in conversationMessages"
          :key="message.id"
          class="message"
          :class="message.role"
        >
          <header>
            <span class="role">{{ message.role === 'agent' ? 'Agent' : 'You' }}</span>
            <time :datetime="message.created_at">{{ formatTimestamp(message.created_at) }}</time>
          </header>
          <p class="content">{{ message.content }}</p>
          <footer v-if="message.role === 'agent' && message.metadata">
            <span v-if="message.metadata.intent">Intent: {{ message.metadata.intent }}</span>
            <span v-if="message.metadata.citations?.length">Citations: {{ message.metadata.citations.length }}</span>
          </footer>
        </article>
        <article v-if="chatStore.sending" class="message agent shimmer">
          <p class="content">Agent is typing…</p>
        </article>
      </div>

      <div class="chat-errors" v-if="chatStore.error || voiceError">
        <p v-if="chatStore.error">{{ chatStore.error }}</p>
        <p v-if="voiceError">{{ voiceError }}</p>
      </div>

      <form class="composer" @submit.prevent="handleSend">
        <label class="sr-only" for="chat-input">Type your message</label>
        <textarea
          id="chat-input"
          v-model="messageText"
          :disabled="chatStore.sending"
          placeholder="Ask about an order, refund, or policy…"
          rows="3"
        ></textarea>
        <div class="composer-actions">
          <div class="voice-controls">
            <button
              type="button"
              class="btn voice"
              :disabled="!voiceSupported || chatStore.sending"
              @click="toggleRecording"
              :aria-pressed="isRecording"
            >
              <span v-if="isRecording">Stop Recording</span>
              <span v-else>Speak to Assistant</span>
            </button>
            <span v-if="isRecording" class="recording-indicator" aria-live="assertive">Listening…</span>
          </div>
          <div class="send-controls">
            <button type="button" class="btn ghost" :disabled="!latestAgentMessage" @click="playVoiceReply">
              Listen to reply
            </button>
            <button type="submit" class="btn primary" :disabled="chatStore.sending || !messageText.trim()">
              <span v-if="chatStore.sending">Sending…</span>
              <span v-else>Send</span>
            </button>
          </div>
        </div>
      </form>
    </div>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'

import { useAuthStore } from '../../stores/auth'
import { useChatStore } from '../../stores/chat'

const chatStore = useChatStore()
const authStore = useAuthStore()
const { conversationMessages, latestAgentMessage } = storeToRefs(chatStore)

const isAuthenticated = computed(() => authStore.isAuthenticated)
const transcriptEl = ref(null)
const messageText = ref('')
const voiceError = ref('')
const isRecording = ref(false)
const mediaRecorder = ref(null)
const mediaStream = ref(null)
const audioChunks = ref([])
const playingAudio = ref(null)
const voiceSupported = typeof window !== 'undefined' && 'MediaRecorder' in window && navigator.mediaDevices

// Keep the floating widget within horizontal viewport bounds
function clampLeft(left) {
  if (typeof window === 'undefined') {
    return left
  }
  const minLeft = 16
  const widgetWidth = widgetRef.value?.offsetWidth ?? 360
  const viewportWidth = window.innerWidth
  const maxLeft = Math.max(minLeft, viewportWidth - widgetWidth - 16)
  return Math.min(Math.max(left, minLeft), maxLeft)
}

function setWidgetPosition(left) {
  widgetPosition.value = clampLeft(left)
}

const dragState = {
  startX: 0,
  startLeft: 24,
}

function handlePointerMove(event) {
  if (!isDragging.value) {
    return
  }
  if (typeof event.clientX !== 'number') {
    return
  }
  const delta = event.clientX - dragState.startX
  setWidgetPosition(dragState.startLeft + delta)
}

function stopDrag() {
  if (!isDragging.value) {
    return
  }
  isDragging.value = false
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointermove', handlePointerMove)
    window.removeEventListener('pointerup', stopDrag)
    window.removeEventListener('pointercancel', stopDrag)
  }
}

function startDrag(event) {
  if (event.pointerType === 'mouse' && event.button !== 0) {
    return
  }
  if (typeof event.clientX !== 'number') {
    return
  }
  const target = event.target
  if (target instanceof Element && target.closest('button, textarea, input, a, select')) {
    return
  }
  dragState.startX = event.clientX
  dragState.startLeft = widgetPosition.value
  isDragging.value = true
  if (typeof window !== 'undefined') {
    window.addEventListener('pointermove', handlePointerMove)
    window.addEventListener('pointerup', stopDrag)
    window.addEventListener('pointercancel', stopDrag)
  }
  event.preventDefault()
}

function minimizeChat() {
  stopRecording()
  stopStream()
  stopDrag()
  isOpen.value = false
}

function openChat() {
  isOpen.value = true
  nextTick(() => {
    setWidgetPosition(widgetPosition.value)
  })
}

function handleResize() {
  setWidgetPosition(widgetPosition.value)
}
const widgetRef = ref(null)
const widgetPosition = ref(24)
const isOpen = ref(true)
const isDragging = ref(false)

const widgetStyle = computed(() => ({ left: `${widgetPosition.value}px` }))

function formatTimestamp(isoString) {
  // Format timestamp in IST timezone (Asia/Kolkata)
  if (!isoString) return '—'
  try {
    const d = new Date(isoString)
    return d.toLocaleTimeString('en-IN', { 
      hour: '2-digit', 
      minute: '2-digit',
      timeZone: 'Asia/Kolkata'
    })
  } catch (error) {
    return isoString
  }
}

async function ensureConversationLoaded() {
  try {
    await chatStore.ensureConversation()
    await chatStore.fetchTranscript()
  } catch (error) {
    voiceError.value = error instanceof Error ? error.message : 'Unable to start conversation'
  }
}

async function handleSend() {
  if (!messageText.value.trim()) {
    return
  }
  const text = messageText.value
  messageText.value = ''
  try {
    await chatStore.sendMessage(text)
  } catch (error) {
    voiceError.value = error instanceof Error ? error.message : 'Unable to send message'
    messageText.value = text
  }
}

function scrollTranscript() {
  if (transcriptEl.value) {
    transcriptEl.value.scrollTop = transcriptEl.value.scrollHeight
  }
}

watch(
  () => conversationMessages.value.length,
  () => {
    scrollTranscript()
  },
)

async function startRecording() {
  voiceError.value = ''
  if (!voiceSupported) {
    voiceError.value = 'Voice recording is not supported in this browser.'
    return
  }
  try {
    // Use high-quality audio constraints for better recognition
    // Request ideal settings for speech recognition
    const audioConstraints = {
      audio: {
        sampleRate: 48000,  // Higher sample rate for better quality (browser will use best available)
        channelCount: 1,     // Mono for better compatibility
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        // Request high quality
        sampleSize: 16,
        latency: 0.01,
        // Additional constraints for better quality
        googEchoCancellation: true,
        googNoiseSuppression: true,
        googAutoGainControl: true,
        googHighpassFilter: true,
        googTypingNoiseDetection: true
      }
    }
    
    mediaStream.value = await navigator.mediaDevices.getUserMedia(audioConstraints)
    audioChunks.value = []
    
    // Try to use the best available audio format
    let mimeType = 'audio/webm;codecs=opus'
    if (!MediaRecorder.isTypeSupported(mimeType)) {
      mimeType = 'audio/webm'
    }
    if (!MediaRecorder.isTypeSupported(mimeType)) {
      mimeType = 'audio/mp4'
    }
    
    // Store mimeType for use in onstop handler
    const recordedMimeType = mimeType
    
    // Record with timeslice to ensure we capture ALL audio data
    // Using timeslice helps capture data continuously
    mediaRecorder.value = new MediaRecorder(mediaStream.value, { 
      mimeType: mimeType,
      audioBitsPerSecond: 128000  // Higher bitrate for better quality
    })
    
    // Collect ALL audio chunks - this is critical
    mediaRecorder.value.ondataavailable = (event) => {
      if (event.data && event.data.size > 0) {
        audioChunks.value.push(event.data)
        // Log each chunk for debugging
        try {
          console.debug && console.debug('Audio chunk received:', { size: event.data.size, totalChunks: audioChunks.value.length })
        } catch (_) {}
      }
    }
    
    mediaRecorder.value.onstop = async () => {
      // CRITICAL: Wait longer to ensure ALL chunks are collected
      // MediaRecorder may still have data in buffer even after stop()
      await new Promise(resolve => setTimeout(resolve, 800))
      
      // Request any remaining data multiple times to ensure we get everything
      // Some browsers need multiple requests to flush the buffer
      for (let i = 0; i < 3; i++) {
        if (mediaRecorder.value && mediaRecorder.value.state !== 'inactive') {
          try {
            mediaRecorder.value.requestData()
            await new Promise(resolve => setTimeout(resolve, 300))
          } catch (_) {
            break  // If requestData fails, stop trying
          }
        } else {
          break  // If recorder is inactive, stop
        }
      }
      
      // Final wait to ensure all data events have fired
      await new Promise(resolve => setTimeout(resolve, 300))
      
      // Combine all audio chunks into a single blob
      const audioBlob = new Blob(audioChunks.value, { type: recordedMimeType })
      stopStream()
      isRecording.value = false
      
      if (audioBlob.size === 0) {
        voiceError.value = 'No audio recorded. Please try again.'
        audioChunks.value = []
        return
      }
      
      // Log audio size for debugging - CRITICAL for troubleshooting
      try {
        const estimatedDuration = (audioBlob.size / 16000 / 2).toFixed(2)
        const totalChunkSize = audioChunks.value.reduce((sum, chunk) => sum + chunk.size, 0)
        console.log('🔊 Audio recorded:', { 
          size: audioBlob.size, 
          sizeKB: (audioBlob.size / 1024).toFixed(2) + ' KB',
          type: recordedMimeType, 
          chunks: audioChunks.value.length,
          totalChunkSize: totalChunkSize,
          duration: estimatedDuration + 's (estimated)',
          chunkSizes: audioChunks.value.map(c => c.size),
          chunkSizeMatch: audioBlob.size === totalChunkSize ? '✅' : '⚠️ MISMATCH'
        })
        
        // Warn if audio seems too short
        if (audioBlob.size < 5000) {
          console.warn('⚠️ Audio file seems very small - might be incomplete!')
        }
        
        // Warn if chunk sizes don't match
        if (audioBlob.size !== totalChunkSize) {
          console.warn(`⚠️ Audio size mismatch! Blob: ${audioBlob.size}, Chunks total: ${totalChunkSize}`)
        }
      } catch (_) {}
      
      try {
        // Don't specify language - let it auto-detect for better accuracy
        const transcript = await chatStore.transcribeAudio(audioBlob, {
          language: null,  // Auto-detect language
          hints: 'order status, cancellation, refunds, product questions, customer service, help, support',
        })
        
        // Log transcript for debugging - CRITICAL for troubleshooting
        try {
          console.log('📝 Transcript received:', { 
            text: transcript?.text || '(empty)',
            textLength: transcript?.text?.length || 0,
            wordCount: transcript?.text ? transcript.text.split(/\s+/).length : 0,
            confidence: transcript?.confidence,
            language: transcript?.language,
            detectedLanguage: transcript?.detected_language,
            error: transcript?.error,
            message: transcript?.message
          })
          
          if (transcript?.text) {
            console.log(`✅ Transcription: "${transcript.text}"`)
          } else {
            console.warn('⚠️ No transcription text received!', transcript)
          }
        } catch (_) {}
        
        if (transcript?.text && transcript.text.trim()) {
          messageText.value = transcript.text.trim()
          await handleSend()
        } else {
          // Check if there's an error in the response
          if (transcript?.error) {
            voiceError.value = transcript.message || transcript.error || 'Speech recognition failed'
          } else {
            voiceError.value = 'Could not recognize speech. Please try speaking more clearly or check your microphone.'
          }
        }
      } catch (error) {
        console.error && console.error('Transcription error:', error)
        voiceError.value = error instanceof Error ? error.message : 'Unable to transcribe audio. Please try again.'
      } finally {
        // Clear chunks for next recording
        audioChunks.value = []
      }
    }
    
    // Start recording with timeslice to ensure continuous data capture
    // Timeslice of 250ms ensures we get data regularly and don't lose any audio
    mediaRecorder.value.start(250)  // Request data every 250ms
    isRecording.value = true
  } catch (error) {
    voiceError.value = error instanceof Error ? error.message : 'Microphone access denied'
    stopStream()
  }
}

function stopStream() {
  if (mediaStream.value) {
    mediaStream.value.getTracks().forEach((track) => track.stop())
    mediaStream.value = null
  }
}

function stopRecording() {
  // Don't immediately set isRecording to false - let onstop handler do it
  // This ensures all audio chunks are collected
  if (mediaRecorder.value && mediaRecorder.value.state !== 'inactive') {
    try {
      // Request any pending data before stopping
      mediaRecorder.value.requestData()
      // Small delay to let requestData process
      setTimeout(() => {
        if (mediaRecorder.value && mediaRecorder.value.state !== 'inactive') {
          mediaRecorder.value.stop()
        }
      }, 100)
    } catch (e) {
      // If requestData fails, just stop
      try {
        mediaRecorder.value.stop()
      } catch (_) {}
    }
  } else {
    isRecording.value = false
  }
}

function toggleRecording() {
  if (isRecording.value) {
    stopRecording()
  } else {
    startRecording()
  }
}

async function playVoiceReply() {
  voiceError.value = ''
  if (!latestAgentMessage.value) {
    return
  }
  try {
    const speech = await chatStore.speak(latestAgentMessage.value.content)
    // If server returned an audio URL, play it. Otherwise, assume client TTS already played.
    if (speech && speech.audioUrl) {
      if (playingAudio.value) {
        const previousUrl = playingAudio.value.src
        playingAudio.value.pause()
        URL.revokeObjectURL(previousUrl)
      }
      const audio = new Audio(speech.audioUrl)
      audio.onended = () => {
        URL.revokeObjectURL(audio.src)
      }
      playingAudio.value = audio
      audio.play().catch(() => {
        voiceError.value = 'Unable to play audio reply.'
      })
    } else if (speech && speech.synthesized) {
      // synthesized via client TTS (Voice.speak) — nothing further to do
    }
  } catch (error) {
    voiceError.value = error instanceof Error ? error.message : 'Unable to request speech synthesis'
  }
}

onMounted(() => {
  if (typeof window !== 'undefined') {
    nextTick(() => {
      setWidgetPosition(widgetPosition.value)
    })
    window.addEventListener('resize', handleResize)
  }
  if (isAuthenticated.value && !chatStore.hasConversation) {
    ensureConversationLoaded()
  } else if (isAuthenticated.value) {
    chatStore.fetchTranscript()
  }
})

watch(
  () => isAuthenticated.value,
  (authed) => {
    if (authed) {
      ensureConversationLoaded()
    } else {
      chatStore.reset()
    }
  },
)

onUnmounted(() => {
  stopRecording()
  stopStream()
  stopDrag()
  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', handleResize)
  }
  if (playingAudio.value) {
    const previousUrl = playingAudio.value.src
    playingAudio.value.pause()
    URL.revokeObjectURL(previousUrl)
  }
})
</script>

<style scoped>
.chat-widget {
  position: fixed;
  bottom: 24px;
  left: 24px;
  width: min(360px, 90vw);
  z-index: 1200;
  transition: left 0.25s cubic-bezier(.2,.9,.3,1);
}

.chat-widget.dragging {
  transition: none;
}

.chat-widget.minimized {
  width: auto;
}

.chat-toggle {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  border: 0;
  background: linear-gradient(135deg, #6b46c1, #ff6b6b);
  color: #fff;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 16px 40px rgba(16, 24, 40, 0.2);
  display: flex;
  align-items: center;
  justify-content: center;
  letter-spacing: 1px;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.chat-toggle:hover,
.chat-toggle:focus-visible {
  transform: translateY(-3px);
  box-shadow: 0 22px 46px rgba(16, 24, 40, 0.24);
}

.chat-toggle:focus-visible {
  outline: 2px solid rgba(107, 70, 193, 0.4);
  outline-offset: 2px;
}

.chat-shell {
  background: rgba(255, 255, 255, 0.94);
  border-radius: 20px;
  box-shadow: 0 24px 60px rgba(20, 24, 40, 0.18);
  display: flex;
  flex-direction: column;
  width: 100%;
  height: min(65vh, 540px);
  max-height: 540px;
  padding: 24px;
  box-sizing: border-box;
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  border-bottom: 1px solid rgba(120, 130, 150, 0.16);
  padding-bottom: 14px;
  cursor: grab;
  user-select: none;
  touch-action: none;
}

.chat-header h2 {
  margin: 0;
  font-size: 1.4rem;
  color: #1d1f35;
}

.chat-widget.dragging .chat-header {
  cursor: grabbing;
}

.chat-header-main {
  flex: 1;
  min-width: 0;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.chat-subtitle {
  margin: 4px 0 0;
  color: #6b6f85;
  font-size: 0.92rem;
}

.chat-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.intent-pill,
.guardrail-pill {
  background: rgba(107, 70, 193, 0.08);
  color: #50328f;
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
}

.guardrail-pill.warn {
  background: rgba(255, 168, 0, 0.1);
  color: #a05a00;
}

.minimize-btn {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 0;
  background: rgba(0, 0, 0, 0.04);
  color: #5c5f78;
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background 0.18s ease, color 0.18s ease;
}

.minimize-btn:hover,
.minimize-btn:focus-visible {
  background: rgba(107, 70, 193, 0.16);
  color: #3b2672;
}

.minimize-btn:focus-visible {
  outline: 2px solid rgba(107, 70, 193, 0.4);
  outline-offset: 2px;
}

.chat-placeholder {
  padding: 28px;
  text-align: center;
  color: #4b4f63;
}

.chat-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.transcript {
  flex: 1;
  overflow-y: auto;
  margin: 16px 0;
  padding-right: 6px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.message {
  padding: 12px 14px;
  border-radius: 14px;
  max-width: 82%;
  box-shadow: 0 12px 30px rgba(16, 24, 40, 0.12);
  position: relative;
  animation: fadeUp 0.28s ease both;
}

.message header {
  display: flex;
  justify-content: space-between;
  font-size: 0.78rem;
  color: rgba(0, 0, 0, 0.55);
  margin-bottom: 6px;
}

.message.agent {
  align-self: flex-start;
  background: linear-gradient(145deg, rgba(107, 70, 193, 0.12), rgba(107, 70, 193, 0.18));
}

.message.user {
  align-self: flex-end;
  background: #fff;
}

.message .content {
  margin: 0;
  font-size: 0.98rem;
  color: #1f2134;
  white-space: pre-wrap;
}

.message footer {
  margin-top: 8px;
  font-size: 0.72rem;
  display: flex;
  gap: 10px;
  color: #5c6280;
}

.message.shimmer {
  background: linear-gradient(110deg, rgba(210, 214, 255, 0.4) 8%, rgba(240, 242, 255, 0.9) 18%, rgba(210, 214, 255, 0.4) 33%);
  background-size: 200% 100%;
  animation: shimmer 1.2s linear infinite;
}

.chat-errors {
  color: #a94442;
  background: rgba(255, 199, 199, 0.38);
  border-radius: 12px;
  padding: 10px 12px;
  font-size: 0.88rem;
  margin-bottom: 12px;
}

.composer {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.composer textarea {
  width: 100%;
  resize: vertical;
  min-height: 72px;
  border-radius: 12px;
  border: 1px solid rgba(120, 130, 150, 0.24);
  padding: 12px 14px;
  font-size: 0.96rem;
  font-family: inherit;
  box-shadow: inset 0 2px 4px rgba(20, 24, 40, 0.04);
}

.composer textarea:focus {
  outline: none;
  border-color: rgba(107, 70, 193, 0.6);
  box-shadow: 0 0 0 3px rgba(107, 70, 193, 0.18);
}

.composer-actions {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.voice-controls,
.send-controls {
  display: flex;
  gap: 10px;
  align-items: center;
}

.btn {
  border: none;
  border-radius: 999px;
  padding: 10px 18px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.btn.primary {
  background: linear-gradient(135deg, #6b46c1, #ff6b6b);
  color: #fff;
  box-shadow: 0 12px 30px rgba(107, 70, 193, 0.22);
}

.btn.primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  box-shadow: none;
}

.btn.voice {
  background: rgba(107, 70, 193, 0.1);
  color: #4a1d96;
}

.btn.voice:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.btn.ghost {
  background: transparent;
  border: 1px solid rgba(107, 70, 193, 0.2);
  color: #4a1d96;
}

.btn:hover:not(:disabled) {
  transform: translateY(-2px);
}

.recording-indicator {
  color: #c0392b;
  font-size: 0.85rem;
  font-weight: 600;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  border: 0;
}

@keyframes fadeUp {
  from {
    opacity: 0;
    transform: translateY(12px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

@media (max-width: 900px) {
  .chat-widget {
    left: 16px;
    bottom: 16px;
    width: min(360px, calc(100vw - 32px));
  }
  .chat-widget.minimized {
    width: auto;
  }
  .chat-shell {
    height: min(70vh, 520px);
    max-height: none;
  }
  .message {
    max-width: 100%;
  }
  .composer-actions {
    flex-direction: column;
    align-items: stretch;
  }
  .send-controls,
  .voice-controls {
    justify-content: space-between;
  }
}

@media (max-width: 600px) {
  .chat-toggle {
    width: 48px;
    height: 48px;
    font-size: 0.85rem;
  }
}
</style>
