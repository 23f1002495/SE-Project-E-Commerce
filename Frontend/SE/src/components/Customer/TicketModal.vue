<template>
  <div class="modal-backdrop" role="dialog" aria-modal="true">
    <div class="modal">
      <header class="modal-head">
        <h3>Create a support ticket</h3>
      </header>

      <form @submit.prevent="submit">
        <label class="field">
          <span>Subject</span>
          <input v-model="subject" :disabled="submitting" required />
        </label>

        <label class="field">
          <span>Message</span>
          <textarea v-model="message" rows="6" :disabled="submitting" required></textarea>
        </label>

        <p v-if="error" class="form-error" role="alert">{{ error }}</p>

        <div class="actions">
          <button type="button" class="btn ghost" @click="onCancel" :disabled="submitting">Cancel</button>
          <button type="submit" class="btn primary" :disabled="submitting">
            <span v-if="submitting">Submitting…</span>
            <span v-else>Create ticket</span>
          </button>
        </div>
      </form>

    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useAuthStore } from '../../stores/auth'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const subject = ref('')
const message = ref('')
const submitting = ref(false)
const error = ref('')

const auth = useAuthStore()

const emit = defineEmits(['created', 'cancel'])

const submit = async () => {
  const subj = (subject.value || '').trim()
  const msg = (message.value || '').trim()
  if (!subj || !msg) {
    error.value = 'Please provide both subject and message.'
    return
  }

  if (!auth.isAuthenticated) {
    error.value = 'Please sign in to create a support ticket.'
    return
  }

  submitting.value = true
  error.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/tickets`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: JSON.stringify({ subject: subj, ticket_msg: msg }),
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to create ticket.')
    }
    emit('created')
  subject.value = ''
  message.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to create ticket.'
  } finally {
    submitting.value = false
  }
}

const onCancel = () => emit('cancel')
</script>

<style scoped>
.modal-backdrop{ 
    position:fixed; 
    inset:0; 
    display:flex; 
    align-items:center; 
    justify-content:center; 
    background: rgba(6,12,22,0.36); 
    z-index:120; 
}

.modal{ 
    width:min(720px,94%); 
    background:#a2dcfb; 
    border-radius:12px; 
    padding:18px; 
    box-shadow:0 30px 80px rgba(6,12,22,0.36); 
}
.modal-head h3{ 
    margin:0 0 8px; 
}
.field{ 
    display:block; 
    margin-bottom:12px; 
}
.field span{ 
    display:block; 
    font-weight:700; 
    margin-bottom:6px; 
}
.field input, .field textarea{ 
    width:90%; 
    padding:10px 12px; 
    border-radius:8px; 
    border:1px solid rgba(10,20,30,0.08); 
}
.form-error{
  color:#b91c1c;
  font-weight:600;
  margin:6px 0 0;
}
.actions{ display:flex; 
    gap:10px; 
    justify-content:flex-end; 
    margin-top:8px; 
}
.btn{ padding:8px 12px; 
    border-radius:8px; 
    font-weight:700; 
    cursor:pointer; 
}
.btn.ghost{ background:transparent; 
    border:1px solid rgba(10,20,30,0.06); 
}
.btn.primary{ 
    background: linear-gradient(90deg,#3fb7ff,#1f9fe6); 
    color:#fff; border:none; 
}
.btn[disabled]{
  opacity:0.6;
  cursor:not-allowed;
}
</style>