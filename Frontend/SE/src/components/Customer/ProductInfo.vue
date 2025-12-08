<template>
  <CustomerNavbar />

  <div class="product-info-page" :style="pageBackground" :key="route.fullPath">
    <!-- Product Info -->
    <div class="product-section" style="background-color: rgb(245 225 202 / 40%);">
      <div v-if="loading" class="status">Loading product…</div>
      <div v-else-if="error" class="status error" role="alert">
        {{ error }}
        <div v-if="error.includes('login') || error.includes('Authentication')" style="margin-top: 12px;">
          <router-link :to="{ name: 'login', query: { redirect: $route.fullPath } }"
            style="color: #3b82f6; text-decoration: underline;">
            Click here to login
          </router-link>
        </div>
      </div>
      <div v-else-if="cartMessage" class="status success">{{ cartMessage }}</div>
      <div v-else-if="!product" class="status empty">Product not found.</div>
      <div v-else class="product-info">
        <div class="img-bar">
          <img :src="product.image" alt="product" class="laptop-img" />
        </div>
        <div class="info">

          <!-- Product Name -->
          <h4 class="title">{{ product.name }}</h4>

          <!-- Price -->
          <div class="prices">
            <span class="new-price">₹{{ product.priceNew }}</span>
          </div>

          <!-- Buttons -->
          <div class="action-btns">
            <button class="buy" @click="handleBuy">Buy Now</button>
            <button class="cart" @click="handleAddToCart">Add to Cart</button>
          </div>

          <!-- Description -->
          <div class="desc-block">
            <h4>Description</h4>
            <p>{{ product.raw.product_desc }}</p>
          </div>

          <!-- Specifications -->
          <div class="spec-block">
            <h4>Specifications</h4>

            <div v-for="spec in product.raw.specifications" :key="spec.spec_title" class="spec-row">
              <span class="spec-title">{{ spec.spec_title }}</span>:
              <span class="spec-desc">{{ spec.spec_desc }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

  <!-- Chat Box -->
  <div class="ai-panel">
    <div class="ai-header">
      <div class="header-top">
        <h3>Shopping Assistant</h3>
        <div class="header-controls">
          <select v-model="selectedLang" class="lang-select">
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="te">Telugu</option>
            <option value="ta">Tamil</option>
          </select>
          <button class="voice-toggle-btn speaker-btn" :class="{ active: soundEnabled }" @click="toggleSound"
            :title="soundEnabled ? 'Sound On - Click to turn off' : 'Sound Off - Click to turn on'">
            {{ soundEnabled ? '🔊' : '🔇' }}
          </button>
        </div>
      </div>
      <p>Ask me about laptops, prices, or deals</p>
    </div>

    <div class="chat-area" ref="chatArea">
      <div v-for="(msg, index) in messages" :key="index" :class="['msg', msg.role]">
        <p>{{ msg.text }}</p>
      </div>
      <div v-if="assistantThinking" class="msg assistant typing">
        <span class="dot"></span>
        <span class="dot"></span>
        <span class="dot"></span>
      </div>
    </div>

    <p v-if="chatErrorMsg" class="chat-error">{{ chatErrorMsg }}</p>

    <div class="chat-input">
      <input v-model="userInput" placeholder="Type something..." @keyup.enter="sendMessage"
        :disabled="assistantThinking" />
      <template v-if="!recognizing">
        <button class="mic-btn" @click="toggleMic" title="Voice input 🎙️" :disabled="assistantThinking">🎙️</button>
      </template>
      <template v-else>
        <button class="mic-btn active" @click="toggleMic" title="Stop recording" aria-label="Stop recording">⏹️
          Stop</button>
      </template>
      <button @click="sendMessage" :disabled="assistantThinking || !userInput.trim()">Send</button>
    </div>
  </div>
  </div>
</template>

<script setup>
import { ref, nextTick, watch, onMounted, onBeforeUnmount, computed } from 'vue'
import Voice from '../../services/voice'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import CustomerNavbar from '../NavBars/CustomerNavbar.vue'
import bgImage from '../../assets/bg-login.jpg'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:5050'
const FALLBACK_IMAGE = new URL('../../assets/1.1.png', import.meta.url).href

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const product = ref(null)
const loading = ref(false)
const error = ref('')
const cartMessage = ref('')

const userInput = ref('')
const messages = ref([])
const assistantThinking = ref(false)
const chatErrorMsg = ref('')
const chatArea = ref(null)
const introShown = ref(false)

const selectedLang = ref('en')
const recognizing = ref(false)

// Product-specific conversation ID - resets when product changes or page reloads
const conversationId = ref('')

// Sound toggle for product chat
const SOUND_ENABLED_KEY = 'productChatSoundEnabled'
const soundEnabled = ref(false) // Default to OFF (speaker muted)

// Restore sound enabled state from localStorage
if (typeof window !== 'undefined') {
  try {
    const saved = window.localStorage.getItem(SOUND_ENABLED_KEY)
    if (saved !== null) {
      soundEnabled.value = saved === 'true'
    }
    // If no saved value, default to false (off)
  } catch (e) {
    /* ignore localStorage errors */
  }
}

function toggleSound() {
  soundEnabled.value = !soundEnabled.value
  // Save to localStorage
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(SOUND_ENABLED_KEY, String(soundEnabled.value))
    } catch (e) {
      /* ignore localStorage errors */
    }
  }
  // If turning off, cancel any ongoing speech
  if (!soundEnabled.value) {
    try {
      Voice.cancel()
    } catch (_) { }
  }
}
// Internal flag to control recognition lifecycle (avoids race with reactive ref)
let listeningActive = false
// TTS UI indicator state
const speakingActive = ref(false)
const speakVoiceName = ref('')
const speakSource = ref('')

function _onSpeakStart(e) {
  try {
    const d = e && e.detail ? e.detail : {}
    speakingActive.value = true
    speakVoiceName.value = d.voiceName || ''
    speakSource.value = d.source || 'client'
  } catch (_) { }
}
function _onSpeakEnd(e) {
  try {
    speakingActive.value = false
    speakVoiceName.value = ''
    speakSource.value = ''
  } catch (_) { }
}
function _onVoiceError(e) {
  try {
    const d = e && e.detail ? e.detail : {}
    const errorMsg = d.message || d.error || 'Voice output error'
    chatErrorMsg.value = errorMsg
    // Clear error after 10 seconds
    setTimeout(() => {
      if (chatErrorMsg.value === errorMsg) {
        chatErrorMsg.value = ''
      }
    }, 10000)
    try { console.error && console.error('Voice error:', d) } catch (_) { }
  } catch (_) { }
}
const hasAddress = computed(() => {
  const address = authStore.user?.address
  return Boolean(address && String(address).trim())
})

function resetChatState() {
  messages.value = []
  assistantThinking.value = false
  chatErrorMsg.value = ''
  introShown.value = false
  // Generate a new conversation ID for this product session
  // This ensures each product page and page reload gets a fresh conversation
  conversationId.value = `conv_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`
}

function setDefaultAssistantMessage() {
  const name = product.value?.name
  const greeting = name
    ? `Hi! I can answer anything about ${name}. Ask about specification, pricing or details`
    : 'Hi! Ask me about laptops, prices, or deals from our catalogue.'
  messages.value = [
    {
      role: 'assistant',
      text: greeting,
    },
  ]
  introShown.value = true
}

function buildSpecs(rawProduct) {
  const specsArray = Array.isArray(rawProduct?.specifications)
    ? rawProduct.specifications
      .map((spec) => {
        if (!spec) return ''
        const title = spec.spec_title || ''
        const desc = spec.spec_desc || ''
        return [title, desc].filter(Boolean).join(': ').trim()
      })
      .filter(Boolean)
    : []
  const desc = rawProduct?.product_desc ? [rawProduct.product_desc] : []
  const combined = [...desc, ...specsArray].filter(Boolean)
  return combined.join('\n') || 'Specifications will appear here.'
}

function adaptProduct(rawProduct) {
  if (!rawProduct) return null
  const priceValue = Number(rawProduct.price ?? rawProduct.priceNew ?? rawProduct.priceOld ?? 0)
  const newPriceNumeric = Number.isFinite(priceValue) && priceValue > 0 ? Math.round(priceValue) : 0
  const formattedNew = newPriceNumeric > 0 ? newPriceNumeric.toLocaleString('en-IN') : String(rawProduct.price ?? rawProduct.priceNew ?? rawProduct.priceOld ?? '0')

  return {
    id: rawProduct.product_id ?? rawProduct.id ?? null,
    name: rawProduct.product_name || rawProduct.name || 'Product',
    // show only the current/correct price
    priceNew: formattedNew,
    image: rawProduct.images || rawProduct.image || FALLBACK_IMAGE,
    specs: buildSpecs(rawProduct),
    stockStatus: rawProduct.stock_status || 'In Stock',
    raw: rawProduct,
  }
}

async function fetchProduct(productId) {
  console.debug('[ProductInfo] fetchProduct called with id:', productId)
  if (productId === null || productId === undefined || productId === '') {
    error.value = 'Invalid product identifier.'
    product.value = null
    return
  }

  // Check authentication
  if (!authStore.isAuthenticated) {
    error.value = 'Please login to view product details.'
    product.value = null
    loading.value = false
    return
  }

  // Accept numeric or string IDs — do not force parseInt which can reject UUIDs
  const id = String(productId)

  resetChatState()
  loading.value = true
  error.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/products/${encodeURIComponent(id)}`, {
      headers: {
        'Content-Type': 'application/json',
        ...authStore.authHeader,
      },
    })
    console.debug('[ProductInfo] fetch response status:', response.status)
    if (response.status === 401) {
      error.value = 'Authentication required. Please login to view product details.'
      product.value = null
      // Redirect to login if not authenticated
      router.push({ name: 'login', query: { redirect: route.fullPath } })
      return
    }
    if (response.status === 403) {
      const payload = await response.json().catch(() => ({}))
      error.value = payload.message || 'You do not have permission to view this product.'
      product.value = null
      return
    }
    if (response.status === 404) {
      product.value = null
      error.value = 'Product not found.'
      return
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load product details.')
    }
    const payload = await response.json()
    product.value = adaptProduct(payload)
    setDefaultAssistantMessage()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to load product details.'
    product.value = null
  } finally {
    loading.value = false
    if (!messages.value.length) {
      setDefaultAssistantMessage()
    }
  }
}

onMounted(() => {
  // Check authentication before fetching
  if (!authStore.isAuthenticated) {
    error.value = 'Please login to view product details.'
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  fetchProduct(route.params.id)
  try {
    window.addEventListener('voice:speak:start', _onSpeakStart)
    window.addEventListener('voice:speak:end', _onSpeakEnd)
    window.addEventListener('voice:error', _onVoiceError)
  } catch (_) { }
})

watch(
  () => route.params.id,
  (newId, oldId) => {
    if (newId !== oldId) {
      if (authStore.isAuthenticated) {
        fetchProduct(newId)
      } else {
        error.value = 'Please login to view product details.'
        router.push({ name: 'login', query: { redirect: route.fullPath } })
      }
    }
  }
)

// Watch for authentication changes
watch(
  () => authStore.isAuthenticated,
  (isAuth) => {
    if (isAuth && route.params.id && !product.value) {
      // User just logged in, fetch the product
      fetchProduct(route.params.id)
    } else if (!isAuth && product.value) {
      // User logged out, clear product
      product.value = null
      error.value = 'Please login to view product details.'
    }
  }
)

async function scrollToBottom() {
  await nextTick()
  const el = chatArea.value
  if (el) {
    el.scrollTop = el.scrollHeight
  }
}

async function sendMessage(promptOverride) {
  const textSource = typeof promptOverride === 'string' ? promptOverride : userInput.value
  const cleaned = (textSource || '').trim()
  if (!cleaned || assistantThinking.value) return

  // CRITICAL: Stop any ongoing audio when user sends a new message
  try {
    Voice.cancel()
  } catch (_) {}

  messages.value.push({ role: 'user', text: cleaned })
  userInput.value = ''
  chatErrorMsg.value = ''
  assistantThinking.value = true
  await scrollToBottom()

  try {
    const response = await fetch(`${API_BASE}/api/product-chat/query`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...authStore.authHeader,
      },
      body: JSON.stringify({
        message: cleaned,
        language: selectedLang.value,
        productId: product.value?.id,
        conversationId: conversationId.value,
      }),
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.error || payload.message || 'Unable to reach the assistant.')
    }
    messages.value.push({
      role: 'assistant',
      text: payload.answer || 'I could not generate a useful response just now.',
    })
    // speak assistant reply only if sound is enabled
    if (soundEnabled.value) {
      try {
        try { console.debug && console.debug('Calling TTS for product assistant', { lang: selectedLang.value, text: payload.answer }) } catch (_) { }
        Voice.speak(payload.answer || '', { lang: selectedLang.value })
      } catch (_) { }
    }
  } catch (err) {
    const msg = err instanceof Error ? err.message : 'Something went wrong.'
    chatErrorMsg.value = msg
    messages.value.push({
      role: 'assistant',
      text: 'Sorry, I had trouble fetching that information. Please try again.',
    })
  } finally {
    assistantThinking.value = false
    await scrollToBottom()
  }
}

watch(messages, () => {
  scrollToBottom()
})

// Toggle mic in product chat (uses Web Speech API fallback)
async function toggleMic() {
  if (!Voice.isRecognitionSupported()) {
    chatErrorMsg.value = 'Voice input not supported in this browser.'
    return
  }
  function startListening() {
    const rec = Voice.startRecognition({
      lang: selectedLang.value,
      interimResults: true,
      continuous: true,
      onResult: ({ finalText, interimText }) => {
        try {
          if (typeof finalText === 'string' && finalText.trim()) {
            const finalTrimmed = finalText.trim()
            const currentText = userInput.value || ''

            // Check if this final text is already in the input (prevent duplicates)
            if (currentText.includes(finalTrimmed)) {
              return  // Skip if already present
            }

            // Append the new final text
            const space = currentText && !currentText.endsWith(' ') ? ' ' : ''
            userInput.value = currentText + space + finalTrimmed
            // Do NOT auto-stop — user will click Stop when finished
          } else if (typeof interimText === 'string' && interimText && interimText.trim()) {
            // For interim text, replace previous interim but keep final text
            const currentText = userInput.value || ''
            // Only update if interim text is different
            if (!currentText.endsWith(interimText.trim())) {
              // Remove any previous interim text (keep only final text)
              // For simplicity, just show interim text if no final text yet
              if (!currentText.trim()) {
                userInput.value = interimText
              } else {
                // Keep existing text and append interim
                userInput.value = currentText + ' ' + interimText
              }
            }
          }
          try { console.debug && console.debug('ProductInfo STT', { interimText, finalText, userInput: userInput.value, timestamp: new Date().toISOString() }) } catch (_) { }
        } catch (_) { }
      },
      onError: () => { if (!listeningActive) recognizing.value = false },
      onEnd: () => {
        try { console.debug && console.debug('ProductInfo STT:onend', { listeningActive, timestamp: new Date().toISOString() }) } catch (_) { }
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
    listeningActive = false
    try { Voice.stopRecognition() } catch (_) { }
    recognizing.value = false
    setTimeout(() => { try { if (userInput.value && userInput.value.trim()) sendMessage() } catch (_) { } }, 200)
    return
  }
  // Ensure microphone permission is granted first (prompts user if needed)
  const perm = await Voice.requestMicPermission().catch(() => ({ granted: false, reason: 'error' }))
  if (!perm || !perm.granted) {
    listeningActive = false
    if (perm && perm.reason === 'denied') {
      chatErrorMsg.value = 'Microphone access was denied. Please allow microphone access in your browser.'
    } else if (perm && perm.reason === 'unavailable') {
      chatErrorMsg.value = 'Microphone is not available on this device.'
    } else {
      chatErrorMsg.value = 'Microphone access denied or unavailable. Please allow microphone access.'
    }
    recognizing.value = false
    return
  }

  listeningActive = true
  try {
    const rec = startListening()
    if (!rec) {
      listeningActive = false
      chatErrorMsg.value = 'Unable to start microphone. Check permissions.'
      try { console.warn && console.warn('ProductInfo: Voice.startRecognition returned null') } catch (_) { }
      recognizing.value = false
      return
    }
    recognizing.value = true
  } catch (e) {
    listeningActive = false
    chatErrorMsg.value = 'Unable to start microphone. Check permissions and try again.'
    recognizing.value = false
  }
}


async function handleAddToCart() {
  if (!authStore.isAuthenticated) {
    error.value = 'Please sign in to add items to cart'
    return
  }
  if (!product.value || !product.value.id) {
    error.value = 'Product information not available'
    return
  }

  try {
    const response = await fetch(`${API_BASE}/api/customer/cart`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...authStore.authHeader
      },
      body: JSON.stringify({ product_id: product.value.id, qty: 1 })
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to add to cart')
    }
    cartMessage.value = 'Product added to cart!'
    setTimeout(() => { cartMessage.value = '' }, 3000)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Failed to add to cart'
    setTimeout(() => { error.value = '' }, 3000)
  }
}

onBeforeUnmount(() => {
  try {
    window.removeEventListener('voice:speak:start', _onSpeakStart)
    window.removeEventListener('voice:speak:end', _onSpeakEnd)
    window.removeEventListener('voice:error', _onVoiceError)
  } catch (_) { }
})

async function handleBuy() {
  if (!authStore.isAuthenticated) {
    error.value = 'Please sign in to purchase'
    return
  }
  if (!hasAddress.value) {
    error.value = 'Please update your delivery address in your profile before purchasing.'
    setTimeout(() => {
      if (error.value === 'Please update your delivery address in your profile before purchasing.') {
        error.value = ''
      }
    }, 4000)
    return
  }
  if (!product.value || !product.value.id) {
    error.value = 'Product information not available'
    return
  }

  try {
    const response = await fetch(`${API_BASE}/api/customer/cart`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...authStore.authHeader
      },
      body: JSON.stringify({ product_id: product.value.id, qty: 1 })
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to add to cart for checkout')
    }
    router.push({ name: 'cart', query: { checkout: '1' } })
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to start checkout'
    setTimeout(() => { error.value = '' }, 3000)
  }
}

const pageBackground = {
  backgroundImage: `linear-gradient(rgba(255,255,255,0.18), rgba(250,252,255,0.18)), url(${bgImage})`,
  backgroundSize: 'cover',
  backgroundPosition: 'center',
}


// Note: we intentionally avoid forcing a full page reload when leaving this view.
// The dashboard now watches route changes and will refresh its local product list,
// so a full reload is not required and preserves a smoother navigation experience.
</script>

<style scoped>
.product-info-page {
  display: grid;
  grid-template-columns: 2fr 1.2fr;
  gap: 32px;
  padding: 20px 60px;
  background: #f7f6fb;
  height: 87vh;
  box-sizing: border-box;
}

/* --- Product details --- */
.product-section {
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  align-items: stretch;
  background: #fff;
  padding: 20px 60px;
  border-radius: 20px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.06);
  height: 81vh;
  box-sizing: border-box;
  overflow-y: auto;
}

.product-info {
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  align-items: stretch;
  width: 100%;
  box-sizing: border-box;
  text-decoration: none !important;
}

.product-info * {
  text-decoration: none !important;
  border-bottom: none !important;
}

.img-bar {
  display: flex;
  justify-content: center;
  margin-bottom: 20px;
}

.laptop-img {
  width: 340px;
  height: 240px;
  object-fit: contain;
}

.title {
  font-weight: 700;
  font-size: 1.4rem;
  color: #222;
  text-align: left;
  margin-bottom: 14px;
  text-decoration: none !important;
  border-bottom: none !important;
  outline: none !important;
}

.specs {
  color: #555;
  font-size: 1rem;
  line-height: 1.6;
  white-space: pre-line;
  margin-bottom: 20px;
  text-decoration: none !important;
}

.specs span {
  text-decoration: none !important;
  border-bottom: none !important;
  display: block;
}

.prices {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 24px;
}


.new-price {
  font-weight: 700;
  color: #008b4f;
  font-size: 1.2rem;
  background: #eafaf4;
  padding: 6px 14px;
  border-radius: 8px;
  text-decoration: none !important;
  border-bottom: none !important;
  outline: none !important;
}

.action-btns {
  display: flex;
  gap: 16px;
}

.status {
  text-align: center;
  padding: 24px 0;
  font-size: 1.05rem;
  color: #1f2937;
}

.status.error {
  color: #b91c1c;
}

.status.empty {
  color: #475569;
}

.status.success {
  color: #059669;
  background: #d1fae5;
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 12px;
}

.buy,
.cart {
  border: none;
  padding: 10px 20px;
  border-radius: 10px;
  cursor: pointer;
  font-weight: 600;
  font-size: 1rem;
  transition: all 0.25s ease;
}

.buy {
  background: #7ab2fc;
  color: #444;
}

.buy:hover {
  background: #68a7fa;
}

.cart {
  background: #f1ecfe;
  color: #5b4f75;
}

.cart:hover {
  background: #d9e6ff;
}

.ai-panel {
  background: rgba(156 205 227 / 50%);
  border-radius: 24px;
  box-shadow: 0 8px 30px rgba(60, 30, 100, 0.08);
  padding: 24px 28px;
  height: 75vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.ai-header {
  border-bottom: 1px solid #e3d7f7;
  padding-bottom: 10px;
  margin-bottom: 12px;
}

.ai-header h3 {
  margin: 0;
  font-size: 1.3rem;
  color: #4a3b7a;
}

.ai-header p {
  margin: 4px 0 0;
  font-size: 0.95rem;
  color: #7a6b9a;
}

.chat-area {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
  margin-bottom: 14px;
  scroll-behavior: smooth;
}

.msg.user {
  background: rgb(255, 255, 255, 0.4);
  color: #af8132;
  border-radius: 10px;
  padding: 1px 14px;
  margin-bottom: 10px;
  align-self: flex-end;
  max-width: 85%;
  word-break: break-word;
}

.msg.assistant {
  background: rgba(255, 255, 255, 0.78);
  color: #334155;
  border-radius: 10px;
  padding: 10px 16px;
  margin-bottom: 10px;
  align-self: flex-start;
  max-width: 90%;
  box-shadow: 0 6px 12px rgba(100, 72, 170, 0.08);
}

.msg.assistant.typing {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}

.msg.assistant.typing .dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #8b5cf6;
  animation: blink 1.2s infinite ease-in-out;
}

.msg.assistant.typing .dot:nth-child(2) {
  animation-delay: 0.2s;
}

.msg.assistant.typing .dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes blink {

  0%,
  80%,
  100% {
    opacity: 0.2;
  }

  40% {
    opacity: 1;
  }
}


.chat-input {
  display: flex;
  gap: 10px;
  margin-top: auto;
  background: #fff;
  padding: 10px;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.chat-input input {
  flex: 1;
  padding: 10px 12px;
  border: 1px solid #ccc;
  border-radius: 8px;
  outline: none;
}

.chat-input button {
  background: #ecaa5e;
  border: none;
  color: #555;
  padding: 10px 18px;
  border-radius: 8px;
  cursor: pointer;
  font-weight: 600;
}

.chat-input button:hover {
  background: #e99c45;
}

.chat-input button:disabled,
.chat-input input:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.chat-error {
  margin: 4px 0 0;
  color: #b91c1c;
  font-size: 0.9rem;
}


.header-top {
  display: flex;
  justify-content: space-between;
  /* ✅ title left, dropdown right */
  align-items: center;
  gap: 16px;
}

.header-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.lang-select {
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid #cfc3ef;
  background: #e2effe;
  color: #4a3b7a;
  font-weight: 600;
  font-size: 0.9rem;
  cursor: pointer;
  transition: all 0.2s ease-in-out;
}

.lang-select:hover {
  background: #c9e1fb;
}

.speaker-btn {
  background: transparent;
  border: 1px solid #cfc3ef;
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 1.2rem;
  cursor: pointer;
  transition: all 0.2s ease-in-out;
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 36px;
  height: 32px;
  line-height: 1;
}

.speaker-btn:hover {
  border-color: #8b5cf6;
  background: rgba(139, 92, 246, 0.05);
}

.speaker-btn.active {
  border-color: #8b5cf6;
  background: rgba(139, 92, 246, 0.1);
}

.tts-indicator {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: 12px;
  background: rgba(0, 0, 0, 0.05);
  padding: 6px 8px;
  border-radius: 8px;
}

.tts-indicator .dot {
  width: 8px;
  height: 8px;
  background: #1f9fe6;
  border-radius: 50%;
  box-shadow: 0 0 8px rgba(31, 159, 230, 0.6);
  animation: micPulse 1.6s ease-out infinite;
}

.tts-indicator small {
  font-size: 0.76rem;
  color: #233
}

/* Mic active pulse (scoped to this component) */
.mic-btn {
  position: relative;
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

.desc-block h4,
.spec-block h4 {
  font-size: 1.2rem;
  margin: 20px 0 10px;
  color: #222;
}

.desc-block p {
  font-size: 0.95rem;
  line-height: 1.55;
  color: #333;
}

.spec-row {
  margin-bottom: 8px;
}

.spec-title {
  font-weight: 700;
  color: #222;
}

.spec-desc {
  color: #444;
}


@keyframes micPulse {
  0% {
    transform: translate(-50%, -50%) scale(0.9);
    opacity: 0.9
  }

  50% {
    transform: translate(-50%, -50%) scale(1.25);
    opacity: 0.35
  }

  100% {
    transform: translate(-50%, -50%) scale(1.6);
    opacity: 0
  }
}
</style>