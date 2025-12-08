
<template>
  <div class="auth-page">
    <div class="decor" aria-hidden="true"></div>
    <div class="auth-container">
      <div class="brand">Shop Assist</div>
      <h2 class="title">Welcome back</h2>
      <p class="subtitle">Sign in to continue to your dashboard</p>
      <form class="auth-form" @submit.prevent="login" autocomplete="on">
        <div
          v-if="hasErrors"
          ref="errorSummary"
          tabindex="-1"
          role="alert"
          class="error-summary"
          aria-live="assertive"
        >
          <strong>There are issues with your submission:</strong>
          <ul>
            <li v-if="errors.email">{{ errors.email }}</li>
            <li v-if="errors.password">{{ errors.password }}</li>
            <li v-if="errors.general">{{ errors.general }}</li>
            <li v-else-if="auth.error">{{ auth.error }}</li>
          </ul>
        </div>
        <div class="input-group" :class="{ filled: email }">
          <input type="email" v-model="email" id="email" required aria-describedby="email-help" autocomplete="email" />
          <label for="email">Email</label>
          <div id="email-help" class="input-error" v-if="errors.email" aria-live="polite">{{ errors.email }}</div>
        </div>
  <div class="input-group" :class="{ filled: password, 'has-error': errors.password }">
          <input :type="showPassword ? 'text' : 'password'" v-model="password" id="password" required aria-describedby="password-help" autocomplete="current-password" spellcheck="false" />
          <label for="password">Password</label>
          <button type="button" class="pass-toggle" @click="showPassword = !showPassword" :aria-pressed="showPassword" :title="showPassword ? 'Hide password' : 'Show password'">
            {{ showPassword ? 'Hide' : 'Show' }}
          </button>
          <div id="password-help" class="input-error" v-if="errors.password" aria-live="polite">{{ errors.password }}</div>
          <div class="pw-strength" aria-hidden="true">{{ pwStrength }}</div>
          <div class="strength-meter" aria-hidden="true">
            <div class="bar" :class="pwStrength.toLowerCase()" :style="{ width: (pwScore * 25) + '%' }"></div>
          </div>
        </div>
        <div class="actions">
          <button type="submit" class="btn primary" :disabled="loading">
            <span v-if="loading">Signing in…</span>
            <span v-else>Login</span>
          </button>
          <router-link
            :to="{ name: 'register' }"
            class="btn ghost"
            aria-label="Go to register"
          >
            Register
          </router-link>
          <router-link
            :to="{ name: 'home' }"
            class="btn ghost"
            aria-label="Cancel and go back"
          >
            Cancel
          </router-link>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { storeToRefs } from 'pinia'

import { useAuthStore } from '../stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { loading } = storeToRefs(auth)

const email = ref('')
const password = ref('')
const showPassword = ref(false)
const errors = ref({ email: '', password: '', general: '' })

const pwScore = computed(() => {
  const p = password.value || ''
  let score = 0
  if (p.length >= 8) score++
  if (/[A-Z]/.test(p)) score++
  if (/[0-9]/.test(p)) score++
  if (/[^A-Za-z0-9]/.test(p)) score++
  return score 
})

const pwStrength = computed(() => {
  const p = password.value || ''
  if (p.length === 0) return ''
  const score = pwScore.value
  if (score <= 1) return 'Weak'
  if (score === 2) return 'Medium'
  return 'Strong'
})

const errorSummary = ref(null)
const hasErrors = computed(
  () => !!(errors.value.email || errors.value.password || errors.value.general || auth.error),
)

async function login() {
  errors.value.email = ''
  errors.value.password = ''
  errors.value.general = ''
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value)) {
    errors.value.email = 'Please enter a valid email address'
  }
  if (!password.value || password.value.length < 8) {
    errors.value.password = 'Password must be at least 8 characters'
  } else if (!/[0-9]/.test(password.value)) {
    errors.value.password = 'Password should include at least one number'
  }
  if (errors.value.email || errors.value.password) {
    await nextTick()
    if (errorSummary.value) errorSummary.value.focus()
    return
  }

  try {
    const payload = await auth.login(email.value, password.value)
    const role = payload?.user?.role || auth.user?.role || 'customer'
    
    // Check if there's a redirect query parameter
    const redirectPath = route.query.redirect
    if (redirectPath && typeof redirectPath === 'string') {
      // Verify the redirect path matches the user's role
      const rolePaths = {
        'customer': ['/customer-dashboard', '/customer/', '/product-info', '/cart', '/category'],
        'agent': ['/agent-dashboard'],
        'admin': ['/admin-dashboard', '/admin/']
      }
      const allowedPaths = rolePaths[role] || []
      const isAllowed = allowedPaths.some(path => redirectPath.startsWith(path))
      
      if (isAllowed) {
        router.push(redirectPath)
        return
      }
    }
    
    // Default redirect based on role
    if (role === 'agent') {
      router.push('/agent-dashboard')
    } else if (role === 'admin') {
      router.push('/admin-dashboard')
    } else {
    router.push('/customer-dashboard')
    }
  } catch (error) {
    errors.value.general = auth.error || (error instanceof Error ? error.message : 'Login failed')
    await nextTick()
    if (errorSummary.value) errorSummary.value.focus()
  }
}

</script>

<style scoped>
.auth-container{
  width: 420px;
  max-width: calc(100% - 48px);
  padding: 34px 28px;
  background: linear-gradient(180deg, rgba(255,255,255,0.9), rgba(250,250,255,0.85));
  border-radius: 16px;
  box-shadow: 0 20px 50px rgba(16,24,40,0.12);
  text-align: center;
  position: relative;
  z-index: 3; /* sit above bg-overlay */
  transform-origin: center;
  animation: popIn .6s cubic-bezier(.2,.9,.3,1);
}
.brand{
  font-weight:800;
  font-size:1.1rem;
  color:#4b2b6b;
  margin-bottom:6px;
}
.title{ font-size:1.45rem; margin:4px 0 6px; color:#1a2340 }
.subtitle{ color:#56607a; font-size:0.95rem; margin-bottom:18px }

.input-group{ position:relative; margin:12px 0; }
.input-group input{
  width:90%;
  padding:14px 14px 12px 14px;
  border-radius:10px;
  border: 1px solid rgba(120, 123, 200, 0.585);
  background: rgba(255,255,255,0.98);
  transition: box-shadow .18s ease, border-color .18s ease, transform .12s ease;
}
.input-group label{
  position:absolute; left:14px; top:12px; pointer-events:none; transition: transform .18s ease, font-size .18s ease, color .18s ease;
  color: #858ad1; font-size:0.92rem;
}
.input-group:focus-within label{ transform: translateY(-10px); font-size:0.78rem; color:#5b37a6 }
.input-group:focus-within input{ box-shadow: 0 10px 30px rgba(91,55,166,0.06); border-color: rgba(91,55,166,0.25) }

.pass-toggle{ position:absolute; right:10px; top:10px; background:transparent; border:0; color:#5b37a6; font-weight:600; cursor:pointer; padding:6px }
.input-error{ margin-top:8px; font-size:0.85rem; color:#c84b4b }

/* when input has value, hide the floating label */
.input-group.filled label{ transform: translateY(-6px) scale(.98); opacity: 0; visibility: hidden }
.pw-strength{ margin-top:8px; font-size:0.83rem; color:#6b5aa6 }

.strength-meter{ width:100%; height:6px; background: rgba(0,0,0,0.04); border-radius:6px; margin-top:8px; overflow:hidden }
.strength-meter .bar{ height:100%; width:0%; transition: width .28s ease, background .28s ease }
.strength-meter .bar.weak{ background: #e57373 }
.strength-meter .bar.medium{ background: #ffb74d }
.strength-meter .bar.strong{ background: #66bb6a }

.error-summary{ background: rgba(220,60,60,0.06); border:1px solid rgba(220,60,60,0.12); padding:10px 12px; margin-bottom:12px; border-radius:8px; color:#7b2b2b }
.input-group.has-error{ animation: shake .32s cubic-bezier(.36,.07,.19,.97) }
@keyframes shake{ 10%,90%{ transform: translateX(-2px) } 20%,80%{ transform: translateX(2px) } 30%,50%,70%{ transform: translateX(-4px) } 40%,60%{ transform: translateX(4px) } }

.actions{ display:flex; gap:12px; justify-content:center; margin-top:18px; flex-wrap:wrap }
.btn{ min-width:110px; padding:10px 22px; border-radius:10px; font-weight:700; cursor:pointer; border:0; display:inline-flex; align-items:center; justify-content:center; text-decoration:none }
.btn.primary{ background: linear-gradient(90deg,#6b46c1,#ff6b6b); color:#fff; box-shadow: 0 8px 24px rgba(107,70,193,0.14); transform: translateZ(0); }
.btn.primary:hover{ transform: translateY(-3px) }
.btn[disabled]{ opacity:0.6; cursor:not-allowed; box-shadow:none }
.btn.ghost{ background:transparent; border:1px solid rgba(107,70,193,0.12); color:#4b2b6b }
.btn.ghost:hover{ background: rgba(107,70,193,0.04); transform: translateY(-2px) }
.btn[aria-label="Cancel and go back"]{ border-color: rgba(0,0,0,0.06); color: #374151 }
.btn[aria-label="Cancel and go back"]:hover{ background: rgba(0,0,0,0.04) }

.auth-page{
  position: relative;
  min-height: 100vh;
  display:flex;
  align-items:center;
  justify-content:center;
  padding:48px 20px;
}
.auth-page .decor{ position:absolute; width:60vmax; height:60vmax; left:-10%; top:-20%; background: radial-gradient(circle at 30% 30%, rgba(155,92,255,0.12), transparent 20%), radial-gradient(circle at 70% 70%, rgba(76,199,255,0.08), transparent 18%); filter: blur(70px); transform: translateZ(0); z-index:1 }

@keyframes popIn{ 0%{ transform: translateY(18px) scale(.98); opacity:0 } 100%{ transform:none; opacity:1 } }
</style>
