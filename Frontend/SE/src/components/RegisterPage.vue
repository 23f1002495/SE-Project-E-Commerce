
<template>
  <div class="auth-page">
    <div class="decor" aria-hidden="true"></div>
    <div class="auth-container">
      <div class="brand">Shop Assist</div>
      <h2 class="title">Create account</h2>
  <p class="subtitle">Create an account and get exclusive deals</p>
      <form class="auth-form" @submit.prevent="register" autocomplete="on">
        <div v-if="hasErrors" ref="errorSummary" tabindex="-1" role="alert" class="error-summary">
          <strong>There are issues with your submission:</strong>
          <ul>
            <li v-if="errors.name">{{ errors.name }}</li>
            <li v-if="errors.email">{{ errors.email }}</li>
            <li v-if="errors.password">{{ errors.password }}</li>
            <li v-if="errors.confirm">{{ errors.confirm }}</li>
            <li v-if="errors.role">{{ errors.role }}</li>
            <li v-if="errors.general">{{ errors.general }}</li>
          </ul>
        </div>
        <div class="input-group" :class="{ filled: name }">
          <input type="text" v-model="name" id="name" required aria-describedby="name-help" autocomplete="name" />
          <label for="name">Full name</label>
          <div id="name-help" class="input-error" v-if="errors.name" aria-live="polite">{{ errors.name }}</div>
        </div>
        <div class="input-group" :class="{ filled: email }">
          <input type="email" v-model="email" id="email" required aria-describedby="email-help" autocomplete="email" />
          <label for="email">Email</label>
          <div id="email-help" class="input-error" v-if="errors.email" aria-live="polite">{{ errors.email }}</div>
        </div>
        <div class="input-group" :class="{ filled: role }">
          <select v-model="role" id="role" required aria-label="Select account role">
            <option value="customer">Customer</option>
            <option value="agent">Agent (requires admin approval)</option>
          </select>
          <label for="role">Account role</label>
          <div class="input-error" v-if="errors.role" aria-live="polite">{{ errors.role }}</div>
        </div>
        <div class="input-row">
          <div class="input-group password-group" :class="{ filled: password, 'has-error': errors.password }">
            <input :type="showPassword ? 'text' : 'password'" v-model="password" id="password" required aria-describedby="password-help" autocomplete="new-password" spellcheck="false" />
            <label for="password">Password</label>
            <button type="button" class="pass-toggle" @click="showPassword = !showPassword" :aria-pressed="showPassword">{{ showPassword ? 'Hide' : 'Show' }}</button>
            <div id="password-help" class="input-error" v-if="errors.password" aria-live="polite">{{ errors.password }}</div>
            <div class="pw-strength" aria-hidden="true">{{ pwStrength }}</div>
            <div class="strength-meter" aria-hidden="true">
              <div class="bar" :class="pwStrength.toLowerCase()" :style="{ width: (pwScore * 25) + '%' }"></div>
            </div>
          </div>
          <div class="input-group password-group" :class="{ filled: confirm, 'has-error': errors.confirm }">
            <input :type="showPassword ? 'text' : 'password'" v-model="confirm" id="confirm" required aria-describedby="confirm-help" autocomplete="new-password" spellcheck="false" />
            <label for="confirm">Confirm</label>
            <div id="confirm-help" class="input-error" v-if="errors.confirm" aria-live="polite">{{ errors.confirm }}</div>
          </div>
        </div>
        <div class="actions">
          <button type="submit" class="btn primary" :disabled="submitting">
            <span v-if="submitting">Creating account…</span>
            <span v-else>Register</span>
          </button>
          <router-link :to="{ name: 'login' }" class="btn ghost" aria-label="Go to login">Login</router-link>
          <router-link :to="{ name: 'home' }" class="btn ghost" aria-label="Cancel and go back">Cancel</router-link>
        </div>
        <p v-if="successMessage" class="success" role="status">{{ successMessage }}</p>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick } from 'vue'
import { useRouter } from 'vue-router'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const router = useRouter()

const name = ref('')
const email = ref('')
const role = ref('customer')
const password = ref('')
const confirm = ref('')
const showPassword = ref(false)
const errors = ref({ name: '', email: '', password: '', confirm: '', role: '', general: '' })
const submitting = ref(false)
const successMessage = ref('')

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
  if (!p) return ''
  const score = pwScore.value
  if (score <= 1) return 'Weak'
  if (score === 2) return 'Medium'
  return 'Strong'
})

const errorSummary = ref(null)
const hasErrors = computed(() => Object.values(errors.value).some(Boolean))

async function register() {
  errors.value = { name: '', email: '', password: '', confirm: '', role: '', general: '' }
  successMessage.value = ''

  if (!name.value.trim()) errors.value.name = 'Please enter your name'
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value)) errors.value.email = 'Enter a valid email'
  if (!['customer', 'agent'].includes(role.value)) errors.value.role = 'Please select a valid role'
  if (!password.value || password.value.length < 8) errors.value.password = 'Password must be at least 8 characters'
  else if (!/[0-9]/.test(password.value)) errors.value.password = 'Password should include at least one number'
  if (password.value !== confirm.value) errors.value.confirm = 'Passwords do not match'
  if (hasErrors.value) {
    await nextTick()
    if (errorSummary.value) errorSummary.value.focus()
    return
  }

  submitting.value = true
  try {
    const response = await fetch(`${API_BASE}/api/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        fullname: name.value.trim(),
        email: email.value.trim().toLowerCase(),
        password: password.value,
        role: role.value,
      }),
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to register. Please try again.')
    }
    successMessage.value = payload.message || (role.value === 'agent'
      ? 'Agent registration submitted. Please wait for admin approval.'
      : 'Registration successful! You can now log in.')
    await nextTick()
    setTimeout(() => {
      router.push({ name: 'login' })
    }, 1200)
  } catch (error) {
    if (error instanceof Error && error.message === 'Failed to fetch') {
      errors.value.general = 'Unable to reach the server. Please confirm the backend is running and that the API base URL is correct.'
    } else {
      errors.value.general = error instanceof Error ? error.message : 'Registration failed'
    }
  await nextTick()
    if (errorSummary.value) errorSummary.value.focus()
  } finally {
    submitting.value = false
  }
}

</script>

<style scoped>

.auth-page{
  position: relative;
  min-height: 100vh;
  display:flex;
  align-items:center;
  justify-content:center;
  padding:48px 20px;
}
.auth-container{
  width: 600px;
  max-width: calc(100% - 48px);
  padding: 34px 28px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.94), rgba(250,250,255,0.9));
  border-radius: 16px;
  box-shadow: 0 20px 50px rgba(16,24,40,0.12);
  text-align: center;
  position: relative;
  z-index: 3; 
  animation: popIn .6s cubic-bezier(.2,.9,.3,1);
}

button {
  padding:10px 22px; 
  border-radius:10px; 
  font-weight:700; 
  cursor:pointer; 
  border:0
}

.brand{
  font-weight:800;
  font-size:1.1rem;
  color:#4b2b6b;
  margin-bottom:6px;
}
.title{ font-size:1.45rem; 
  margin:4px 0 6px; 
  color:#1a2340 }
.subtitle{ color:#56607a; 
  font-size:0.95rem; 
  margin-bottom:20px 
}

.input-group{ 
  position:relative; 
  margin:15px 0 
}
.input-group input,
.input-group select{
  width:95%;
  padding:14px; 
  border-radius:10px; 
  border:1px solid rgba(121, 124, 226, 0.496); 
  background:rgba(255,255,255,0.98); 
  transition: box-shadow .18s ease, border-color .18s ease 
}
.input-group label{ 
  position:absolute; 
  left:14px; 
  top:12px; 
  color:#979bd4; 
  pointer-events:none; 
  transition: transform .18s ease, font-size .18s ease 
}
.input-group:focus-within label{ 
  transform: translateY(-10px); 
  font-size:0.78rem; 
  color:#5b37a6 
}
.input-row{ 
  display:flex; 
  gap:12px 
}
.password-group input{ padding:8px 10px; font-size:0.95rem }
.input-row .input-group{ 
  flex:1 
}

.actions{ 
  display:flex; 
  gap:12px; 
  justify-content:center; 
  margin-top:18px;
  flex-wrap:wrap;
}
.btn{ min-width:110px; padding:10px 18px; border-radius:12px; transition: transform .12s ease, box-shadow .12s ease, background .12s ease }
.btn.primary{ 
  background: linear-gradient(90deg,#6b46c1,#ff6b6b); 
  color:#fff; 
  box-shadow: 0 10px 30px rgba(107,70,193,0.12);
  font-weight:800;
}
.btn.primary:hover{ transform: translateY(-3px); box-shadow: 0 18px 40px rgba(107,70,193,0.16) }
.btn.ghost{ 
  background:transparent; 
  border:1px solid rgba(107,70,193,0.14); 
  color:#4b2b6b; 
  backdrop-filter: blur(4px);
}
.btn.ghost:hover{ background: rgba(107,70,193,0.04); transform: translateY(-2px) }

.btn[aria-label="Cancel and go back"]{ border-color: rgba(0,0,0,0.06); color: #374151 }
.btn[aria-label="Cancel and go back"]:hover{ background: rgba(0,0,0,0.04) }

.pass-toggle{ 
  position:absolute; 
  right:10px; 
  top:10px; 
  background:transparent; 
  border:0; 
  color:#5b37a6; 
  font-weight:600; 
  cursor:pointer; 
  padding:6px 
}
.input-error{ 
  margin-top:8px; 
  font-size:0.85rem; 
  color:#c84b4b 
}
.success{
  margin-top:16px;
  color:#0f7a3a;
  font-weight:600;
}
.input-group.filled label{ 
  transform: translateY(-6px) scale(.98); 
  opacity: 0; 
  visibility: hidden 
}
.pw-strength{ 
  margin-top:8px; 
  font-size:0.83rem; 
  color:#6b5aa6 
}

.auth-page .decor{ 
  position:absolute; 
  width:60vmax; 
  height:60vmax; 
  right:-6%; 
  bottom:-10%; 
  background: radial-gradient(circle at 30% 30%, rgba(255,140,140,0.10), transparent 18%), radial-gradient(circle at 70% 70%, rgba(120,90,255,0.08), transparent 18%); 
  filter: blur(60px); 
  z-index:1 
}

@keyframes popIn{ 
  0%{ transform: translateY(18px) scale(.98); opacity:0 } 
  100%{ transform:none; opacity:1 } 
  }
</style>
