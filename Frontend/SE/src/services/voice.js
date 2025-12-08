// Simple voice service wrapping Web Speech APIs for TTS and STT
// Works in modern Chromium-based browsers. Falls back gracefully if unsupported.

let currentUtterance = null
let currentRecognition = null
let lastProcessedResultIndex = -1  // Track last processed result index to avoid duplicates
let currentAudio = null  // Track current Audio element to stop it when new sound starts

function mapLang(code) {
  // Map app language codes to BCP-47 tags for voices/recognition
  switch ((code || 'en').toLowerCase()) {
    case 'en': return 'en-US'
    case 'hi': return 'hi-IN'
    case 'mr': return 'mr-IN'
    case 'ta': return 'ta-IN'
    default: return 'en-US'
  }
}

// Preferred voice names for better quality (language-specific)
// NOTE: All languages (English, Hindi, Telugu, Tamil) now use server-side Gemini TTS
// This constant is kept for potential future use but is not currently used for TTS
const PREFERRED_VOICES = {
  'en-US': [
    'Google UK English Female',
    'Google UK English Male',
    'Google US English',
    'Google UK English'
  ],
  'hi-IN': [
    'Google हिन्दी',
    'Google Hindi',
    'Google India'
  ]
}

const Voice = {
  // ---- TTS ----
  // Determine backend API base. Prefer Vite env var when available, otherwise default to localhost:5050
  _apiBase() {
    try {
      // access import.meta inside try/catch to avoid syntax/runtime issues in some bundlers
      if (import.meta && import.meta.env && import.meta.env.VITE_API_BASE) {
        return String(import.meta.env.VITE_API_BASE).replace(/\/$/, '')
      }
    } catch (_) {}
    return 'http://localhost:5050'
  },
  isTtsSupported() {
    return typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window
  },
  // Request microphone permission via getUserMedia.
  // Returns an object: { granted: boolean, reason?: string, error?: any }
  async requestMicPermission() {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      try { console.warn && console.warn('Voice: getUserMedia not available') } catch (_) {}
      return { granted: false, reason: 'unavailable' }
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      try {
        // Immediately stop tracks to avoid keeping mic open
        stream.getTracks().forEach((t) => t.stop())
      } catch (_) {}
      return { granted: true }
    } catch (err) {
      try { console.warn && console.warn('Voice: microphone permission denied or error', err) } catch (_) {}
      // Distinguish common permission cases
      const name = (err && err.name) ? err.name.toLowerCase() : ''
      if (name === 'notallowederror' || name === 'permissiondeniederror' || name === 'permissiondenied') {
        return { granted: false, reason: 'denied', error: err }
      }
      return { granted: false, reason: 'error', error: err }
    }
  },
  cancel() {
    try {
      // Stop any currently playing Audio element
      if (currentAudio) {
        try {
          currentAudio.pause()
          currentAudio.currentTime = 0
          // Clean up the object URL if it exists
          if (currentAudio.src && currentAudio.src.startsWith('blob:')) {
            URL.revokeObjectURL(currentAudio.src)
          }
        } catch (_) {}
        currentAudio = null
      }
      // Cancel any browser speech synthesis
      if (typeof window !== 'undefined' && window.speechSynthesis) {
        window.speechSynthesis.cancel()
      }
    } catch (_) {}
    currentUtterance = null
  },
  // Helper: get available voices, waiting briefly if the list is initially empty.
  _getVoices(timeout = 1500) {
    return new Promise((resolve) => {
      try {
        const synth = window.speechSynthesis
        let voices = synth.getVoices() || []
        if (voices.length) return resolve(voices)
        const onVoices = () => {
          try {
            voices = synth.getVoices() || []
            synth.removeEventListener('voiceschanged', onVoices)
          } catch (_) {}
          resolve(voices)
        }
        synth.addEventListener('voiceschanged', onVoices)
        // timeout fallback
        setTimeout(() => {
          try { synth.removeEventListener('voiceschanged', onVoices) } catch (_) {}
          resolve(synth.getVoices() || [])
        }, timeout)
      } catch (e) {
        resolve([])
      }
    })
  },

  // Choose the best voice for a requested language code (e.g. 'hi' -> 'hi-IN')
  // NOTE: This method is kept for potential future use but is not currently used
  // All languages now use server-side Gemini TTS instead of browser voices
  async _selectVoiceForLang(lang) {
    try {
      if (typeof window === 'undefined' || !window.speechSynthesis) return null
      const targetLang = mapLang(lang) || 'en-US'
      const target = targetLang.toLowerCase()
      const primaryTag = target.split('-')[0]
      
      // Only allow TTS for Hindi and English
      if (primaryTag !== 'en' && primaryTag !== 'hi') {
        return null
      }
      
      const voices = await this._getVoices()
      if (!voices || !voices.length) return null

      // CRITICAL: Only use Google voices for consistency across systems
      const isGoogleVoice = (voice) => {
        const name = (voice.name || '').toLowerCase()
        return name.includes('google')
      }
      
      // Keep quality keywords generic to voice-quality terms only.
      // Do NOT include vendor names here to avoid giving Microsoft/Amazon voices
      // an artificial quality boost; we want to prefer Google voices only.
      const qualityKeywords = ['neural', 'premium', 'enhanced', 'natural', 'wave']
      const isHighQuality = (voice) => {
        const name = (voice.name || '').toLowerCase()
        return qualityKeywords.some(keyword => name.includes(keyword))
      }

      // Prefer female voices (often better quality neural voices)
      const isFemale = (voice) => {
        const name = (voice.name || '').toLowerCase()
        return name.includes('female') || name.includes('woman') || name.includes('zira') || 
               name.includes('samantha') || name.includes('karen') || name.includes('veena') ||
               name.includes('lekha') || name.includes('neela') || name.includes('aria')
      }
      
      // Check if voice is in preferred list for this language
      // Use targetLang (uppercase) to match PREFERRED_VOICES keys
      const isPreferred = (voice) => {
        const preferred = PREFERRED_VOICES[targetLang] || PREFERRED_VOICES['en-US'] || []
        const name = voice.name || ''
        return preferred.some(pref => name.includes(pref))
      }

      // Score voices: higher score = better quality
      // Prioritize Google voices for better quality
      const scoreVoice = (voice) => {
        let score = 0
        const vl = (voice.lang || '').toLowerCase()
        const name = (voice.name || '').toLowerCase()
        
        // Exact language match gets highest priority
        if (vl === target) score += 1000
        // Primary tag match
        else if (vl.startsWith(primaryTag + '-')) score += 500
        else if (vl.includes(primaryTag)) score += 200
        
        // Google voices get highest priority (best quality)
        if (isGoogleVoice(voice)) score += 800
        // Preferred voices get high bonus (these are known high-quality voices)
        if (isPreferred(voice)) score += 500
        // High quality voices get bonus
        if (isHighQuality(voice)) score += 300
        // Female voices often sound better
        if (isFemale(voice)) score += 150
        // Default voice gets small bonus
        if (voice.default) score += 50
        
        return score
      }

      // Find best voice by score
      // CRITICAL: Only consider Google voices, filter out English voices if we're looking for Hindi
      let best = null
      let bestScore = -1
      
      for (const v of voices) {
        try {
          const vl = (v.lang || '').toLowerCase()
          if (!vl) continue
          
          // Skip English voices if we're looking for Hindi
          if (primaryTag === 'hi' && vl.startsWith('en')) {
            continue
          }
          
          // Must be a Google voice
          if (!isGoogleVoice(v)) {
            continue
          }
          
          const score = scoreVoice(v)
          if (score > bestScore) {
            bestScore = score
            best = v
            // If we found exact match with Google voice, use it immediately (best case)
            if (vl === target && isGoogleVoice(v)) break
          }
        } catch (_) {}
      }
      
      // Fallback if no good match found - try to find Google voice with matching language
      // CRITICAL: Only use Google voices
      if (!best || bestScore < 100) {
        // First priority: Google voice with exact language match
        for (const v of voices) {
          const vl = (v.lang || '').toLowerCase()
          const name = (v.name || '').toLowerCase()
          // Skip English voices if we're looking for Hindi
          if (primaryTag === 'hi' && vl.startsWith('en')) continue
          // Must be Google voice
          if (!name.includes('google')) continue
          if (vl === target) {
            best = v
            bestScore = 2000 // High score for Google + exact match
            break
          }
        }
        
        // Second priority: Google voice with primary tag match
        if (!best || bestScore < 100) {
          for (const v of voices) {
            const vl = (v.lang || '').toLowerCase()
            const name = (v.name || '').toLowerCase()
            // Skip English voices if we're looking for Hindi
            if (primaryTag === 'hi' && vl.startsWith('en')) continue
            // Must be Google voice
            if (!name.includes('google')) continue
            if (vl && vl.startsWith(primaryTag + '-')) {
              best = v
              bestScore = 1500 // High score for Google + primary tag
              break
            }
          }
        }
        
        // Third priority: Any Google voice (for English only)
        if (!best || bestScore < 100) {
          if (primaryTag === 'en') {
            for (const v of voices) {
              const name = (v.name || '').toLowerCase()
              if (name.includes('google')) {
                best = v
                bestScore = 1200 // High score for Google voice
                break
              }
            }
          }
        }
      }
      
      // If no Google voice found, log available voices for debugging
      if (!best) {
        try {
          console.warn && console.warn('No Google voice found for', targetLang)
          // List all Google voices available
          const allGoogleVoices = voices.filter(v => isGoogleVoice(v))
          if (allGoogleVoices.length > 0) {
            console.warn && console.warn('Available Google voices:', allGoogleVoices.map(v => `${v.name} (${v.lang})`))
          } else {
            console.warn && console.warn('No Google voices available. System voices will not be used.')
          }
        } catch (_) {}
      }
      
      // Final safety check: if we have a voice, verify it's a Google voice and matches the language
      if (best) {
        if (!isGoogleVoice(best)) {
          return null
        }
        if (primaryTag === 'hi') {
          const bestLang = (best.lang || '').toLowerCase()
          // Reject if it's English
          if (bestLang.startsWith('en')) {
            try {
              console.error && console.error('Rejecting English voice for Hindi:', best.name, 'lang:', best.lang)
            } catch (_) {}
            return null
          }
        }
      }
      
      return best
    } catch (e) {
      return null
    }
  },
  speak(text, opts = {}) {
    // Speak text using server-side Gemini TTS for all supported languages
    // English, Hindi, Telugu, and Tamil all use server-side TTS
    return new Promise(async (resolve) => {
      const desiredLang = (opts.lang || opts.language || 'en').toLowerCase()
      
      if (!text || !text.trim()) {
        try { console.warn && console.warn('Voice: speak called with empty text') } catch (_) {}
        return resolve(false)
      }

      // Marathi uses server-side STT only (no TTS)
      if (desiredLang === 'mr') {
        // Silently return - no error message, just disable TTS for Marathi
        return resolve(false)
      }
      
      // For English, Hindi, Telugu, and Tamil, use server-side TTS (Gemini/Google Cloud TTS API)
      if (desiredLang === 'en' || desiredLang === 'hi' || desiredLang === 'te' || desiredLang === 'ta') {
        try {
          const _BASE = this._apiBase()
          const url = `${_BASE}/api/live-chat/voice/speak`
          
          const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: String(text).trim(), language: desiredLang })
          })
          
          if (!response.ok) {
            const errorData = await response.json().catch(() => ({}))
            throw new Error(errorData.message || errorData.error || 'TTS failed')
          }
          
          const payload = await response.json()
          if (payload.error) {
            throw new Error(payload.message || payload.error || 'TTS failed')
          }
          
          // Play the audio from server
          if (payload.audio) {
            // CRITICAL: Stop any previous audio before starting new one
            if (currentAudio) {
              try {
                currentAudio.pause()
                currentAudio.currentTime = 0
                // Clean up the previous audio URL
                if (currentAudio.src && currentAudio.src.startsWith('blob:')) {
                  URL.revokeObjectURL(currentAudio.src)
                }
              } catch (_) {}
              currentAudio = null
            }
            
            const audioBlob = await fetch(`data:${payload.contentType || 'audio/wav'};base64,${payload.audio}`)
              .then(r => r.blob())
            const audioUrl = URL.createObjectURL(audioBlob)
            const audio = new Audio(audioUrl)
            
            // Store reference to current audio
            currentAudio = audio
            
            const startDetail = { 
              source: 'server', 
              voiceName: `Gemini TTS (${desiredLang})`, 
              language: desiredLang,
              voiceType: 'gemini_tts'
            }
            window.dispatchEvent(new CustomEvent('voice:speak:start', { detail: startDetail }))
            
            audio.onended = () => {
              // Clear reference when audio ends
              if (currentAudio === audio) {
                currentAudio = null
              }
              URL.revokeObjectURL(audioUrl)
              window.dispatchEvent(new CustomEvent('voice:speak:end', { detail: startDetail }))
              resolve(true)
            }
            
            audio.onerror = (e) => {
              // Clear reference on error
              if (currentAudio === audio) {
                currentAudio = null
              }
              URL.revokeObjectURL(audioUrl)
              window.dispatchEvent(new CustomEvent('voice:error', {
                detail: {
                  error: 'tts_error',
                  message: `Failed to play audio: ${e.message || 'Unknown error'}`
                }
              }))
              window.dispatchEvent(new CustomEvent('voice:speak:end', { detail: startDetail }))
              resolve(false)
            }
            
            audio.play().catch(err => {
              // Clear reference on play error
              if (currentAudio === audio) {
                currentAudio = null
              }
              URL.revokeObjectURL(audioUrl)
              window.dispatchEvent(new CustomEvent('voice:error', {
                detail: {
                  error: 'tts_error',
                  message: `Failed to play audio: ${err.message || 'Unknown error'}`
                }
              }))
              resolve(false)
            })
            return
          }
          
          resolve(false)
        } catch (err) {
          try {
            window.dispatchEvent(new CustomEvent('voice:error', {
              detail: {
                error: 'tts_failed',
                message: `Text-to-Speech failed: ${err.message || 'Unknown error'}`
              }
            }))
          } catch (_) {}
          return resolve(false)
        }
      }

      // If language is not supported, return false
      try {
        window.dispatchEvent(new CustomEvent('voice:error', {
          detail: {
            error: 'unsupported_language',
            message: `TTS not supported for language: ${desiredLang}`
          }
        }))
      } catch (_) {}
      return resolve(false)
    })
  },
  

  // ---- STT ----
  isRecognitionSupported() {
    const supported = typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition)
    if (!supported) {
      // Helpful debug message when running in browsers without Web Speech support
      try { console.debug && console.debug('Voice: SpeechRecognition not supported in this environment') } catch (_) {}
    }
    return supported
  },
  startRecognition({ lang, interimResults = false, continuous = false, onResult, onError, onEnd } = {}) {
    if (!this.isRecognitionSupported()) return null
    try {
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
      const rec = new Rec()
      
      // Use automatic language detection if no specific language is provided
      // Support multiple languages for better recognition
      if (lang && lang !== 'auto') {
        rec.lang = mapLang(lang)
      } else {
        // Try to use a language that supports multiple languages, or let browser auto-detect
        // Chrome's SpeechRecognition supports multiple languages via comma-separated list
        rec.lang = 'en-US,hi-IN,te-IN,ta-IN'  // Support all our languages
      }
      
      rec.interimResults = !!interimResults
      rec.continuous = !!continuous
      
      // Increase maxAlternatives for better results
      if (rec.maxAlternatives !== undefined) {
        rec.maxAlternatives = 3
      }

      rec.onresult = (event) => {
        try {
          let finalText = ''
          let interimText = ''
          
          // Only process NEW results (those after the last processed index)
          // This prevents duplicate processing of the same results
          const startIndex = Math.max(event.resultIndex, lastProcessedResultIndex + 1)
          
          // Process ALL results to build complete sentences
          for (let i = startIndex; i < event.results.length; i++) {
            const res = event.results[i]
            const txt = res[0] && res[0].transcript ? res[0].transcript.trim() : ''
            if (!txt) continue  // Skip empty transcripts
            
            // Check if this result was already processed
            if (i <= lastProcessedResultIndex) continue
            
            if (res.isFinal) {
              // Accumulate all final results to build complete sentences
              // Always append final results (they represent complete phrases)
              // Don't check for duplicates here - let the component handle it
              finalText += (finalText ? ' ' : '') + txt
            } else {
              // For interim results, use the latest one (most recent is most accurate)
              // But only if we don't have a longer interim text already
              if (txt.length > (interimText || '').length) {
                interimText = txt
              }
            }
          }
          
          // If we have final text, clear interim (final is more accurate)
          if (finalText) {
            interimText = ''
          }
          
          // Update last processed index
          if (event.results.length > 0) {
            lastProcessedResultIndex = Math.max(lastProcessedResultIndex, event.results.length - 1)
          }
          
          // Provide a compact debug summary for callers and console
          try {
            const summaries = []
            for (let i = startIndex; i < event.results.length; i++) {
              const r = event.results[i]
              const alt = r[0] || {}
              summaries.push({ transcript: alt.transcript || '', isFinal: r.isFinal, confidence: alt.confidence })
            }
            try { console.debug && console.debug('Voice:onresult', { resultIndex: event.resultIndex, startIndex, lastProcessedResultIndex, resultsLength: event.results.length, summaries, finalText, interimText, timestamp: new Date().toISOString() }) } catch (_) {}
          } catch (_) {}
          
          // Only call onResult if we have new text
          if ((finalText || interimText) && typeof onResult === 'function') {
            onResult({ finalText, interimText })
          }
        } catch (_) {}
      }
      rec.onerror = (e) => { if (typeof onError === 'function') onError(e) }
      rec.onend = () => { if (typeof onEnd === 'function') onEnd() }

      // Attempt to start the recognizer. If `start()` throws or fails,
      // do not set `currentRecognition` and return null so callers know
      // recognition did not actually begin. Swallowing the start error
      // previously caused components to believe recognition was active
      // which produced an immediate onend and flipped the UI back.
      try { console.debug && console.debug('Voice: attempting to start recognition', { lang, continuous }) } catch (_) {}
      let started = false
      try {
        rec.start()
        started = true
      } catch (err) {
        started = false
        try { console.warn && console.warn('Voice: recognition.start() threw', err) } catch (_) {}
      }

      if (!started) {
        // ensure we don't return an unusable recognition object
        try { console.warn && console.warn('Voice: startRecognition failed to start for lang', lang) } catch (_) {}
        return null
      }

      currentRecognition = rec
      return rec
    } catch (e) {
      return null
    }
  },
  stopRecognition() {
    try {
      if (currentRecognition) {
        try { currentRecognition.stop() } catch (_) {}
        currentRecognition = null
        lastProcessedResultIndex = -1  // Reset when stopping
        return true
      }
      lastProcessedResultIndex = -1  // Reset even if no recognition was active
      return false
    } catch (_) {
      currentRecognition = null
      lastProcessedResultIndex = -1
      return false
    }
  },
  recordOnce({ lang } = {}) {
    // Convenience: capture a single final result with a timeout fallback
    return new Promise((resolve, reject) => {
      if (!this.isRecognitionSupported()) return resolve('')
      let captured = ''
      let settled = false
      const cleanup = () => {
        try { this.stopRecognition() } catch (_) {}
      }
      let finish = (text) => {
        if (settled) return
        settled = true
        try { cleanup() } catch (_) {}
        resolve((text || '').trim())
      }

      const rec = this.startRecognition({ lang, interimResults: false, continuous: false,
        onResult: ({ finalText }) => { if (finalText) captured += finalText },
        onEnd: () => { finish(captured) },
        onError: () => { finish(captured) }
      })

      if (!rec) return finish('')

      // Fallback timeout: if no final result happens within X ms, return whatever we have
      const t = setTimeout(() => { finish(captured) }, 8000)
      // Ensure timer cleared on finish
      const originalFinish = finish
      finish = (text) => {
        try { clearTimeout(t) } catch (_) {}
        originalFinish(text)
      }
    })
  },

  // Record short audio using MediaRecorder and send to server transcribe endpoint
  // Returns { text, confidence } or { error }
  async recordAndTranscribeServer({ duration = 5000, language = 'en', endpoint = '/api/live-chat/voice/transcribe' } = {}) {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return { error: 'mic_unavailable' }
    }
    let stream = null
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (err) {
      try { console.warn && console.warn('Voice: recordAndTranscribeServer getUserMedia failed', err) } catch (_) {}
      return { error: 'permission_denied' }
    }

    return await new Promise((resolve) => {
      const options = { mimeType: 'audio/webm;codecs=opus' }
      let recorder
      try {
        recorder = new MediaRecorder(stream, options)
      } catch (e) {
        try { recorder = new MediaRecorder(stream) } catch (_) { recorder = null }
      }
      if (!recorder) {
        stream.getTracks().forEach((t) => t.stop())
        return resolve({ error: 'recorder_unavailable' })
      }

      const chunks = []
      recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) chunks.push(ev.data) }
      recorder.onstop = async () => {
        try {
          const blob = new Blob(chunks, { type: 'audio/webm' })
          const arrayBuffer = await blob.arrayBuffer()
          const bytes = new Uint8Array(arrayBuffer)
          let binary = ''
          const chunkSize = 0x8000
          for (let i = 0; i < bytes.length; i += chunkSize) {
            binary += String.fromCharCode.apply(null, Array.from(bytes.subarray(i, i + chunkSize)))
          }
          const b64 = btoa(binary)
          // send to server
          try {
            // Use configured API base when available, otherwise use provided endpoint
            const _BASE = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE)
              ? String(import.meta.env.VITE_API_BASE).replace(/\/$/, '')
              : ''
            const url = _BASE ? `${_BASE}${endpoint.startsWith('/') ? '' : '/'}${endpoint}` : endpoint
            const res = await fetch(url, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ audio: b64, language }),
            })
            const payload = await res.json().catch(() => ({}))
            stream.getTracks().forEach((t) => t.stop())
            return resolve(payload)
          } catch (err) {
            stream.getTracks().forEach((t) => t.stop())
            return resolve({ error: 'network_error', details: String(err) })
          }
        } catch (err) {
          stream.getTracks().forEach((t) => t.stop())
          return resolve({ error: 'processing_error', details: String(err) })
        }
      }

      recorder.start()
      setTimeout(() => {
        try { recorder.stop() } catch (_) { }
      }, duration)
    })
  },
}

export default Voice
export { mapLang }

