<template>
  <div class="agent-requests-page">
    <AdminNavbar style="margin-top:18px;" :links="adminLinks" brand="Shop Assist" />

    <main class="page-inner">
      <section class="card">
        <header class="card-head">
          <div>
            <h2>Pending Agent Requests</h2>
            <p class="muted">Approve or reject users who registered as agents.</p>
          </div>
          <button class="btn" @click="loadPendingAgents" :disabled="loading">
            <span v-if="loading">Refreshing…</span>
            <span v-else>Refresh</span>
          </button>
        </header>

        <p v-if="error" class="status error" role="alert">{{ error }}</p>
        <p v-else-if="!isAdmin" class="status warning">Administrator access required.</p>
        <p v-else-if="pendingAgents.length === 0" class="status">No pending agents right now.</p>

        <ul v-if="isAdmin && pendingAgents.length" class="agent-list">
          <li v-for="agent in pendingAgents" :key="agent.id" class="agent-item">
            <div class="meta">
              <div class="name">{{ agent.fullname }}</div>
              <div class="email">{{ agent.email }}</div>
            </div>
            <div class="actions">
              <button class="btn approve" @click="approveAgent(agent.id)" :disabled="loading">Approve</button>
              <button class="btn reject" @click="rejectAgent(agent.id)" :disabled="loading">Reject</button>
            </div>
          </li>
        </ul>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import AdminNavbar from '../NavBars/AdminNavbar.vue'
import { useAuthStore } from '../../stores/auth'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const adminLinks = [
  { name: 'Add Product', to: '/admin/add-product' },
  { name: 'Summary', to: '/admin/summary' },
  { name: 'Agent Requests', to: '/admin/agent-requests' },
]

const auth = useAuthStore()

const pendingAgents = ref([])
const loading = ref(false)
const error = ref('')

const isAdmin = computed(() => auth.user?.role === 'admin')

async function loadPendingAgents() {
  if (!isAdmin.value) {
    pendingAgents.value = []
    return
  }
  loading.value = true
  error.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/admin/agents/pending`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (response.status === 401) {
      throw new Error('Session expired. Please sign in again.')
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load pending agents.')
    }
    const payload = await response.json()
    pendingAgents.value = Array.isArray(payload) ? payload : []
  } catch (err) {
    pendingAgents.value = []
    error.value = err instanceof Error ? err.message : 'Unable to load pending agents.'
  } finally {
    loading.value = false
  }
}

async function approveAgent(agentId) {
  try {
    const response = await fetch(`${API_BASE}/api/admin/agents/${agentId}/approve`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to approve agent.')
    }
    await loadPendingAgents()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to approve agent.'
  }
}

async function rejectAgent(agentId) {
  try {
    const response = await fetch(`${API_BASE}/api/admin/agents/${agentId}/reject`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to reject agent.')
    }
    await loadPendingAgents()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to reject agent.'
  }
}

onMounted(loadPendingAgents)

watch(() => auth.token, () => {
  loadPendingAgents()
})
</script>

<style scoped>
.agent-requests-page {
  min-height: 100vh;
  font-family: 'Inter', sans-serif;
}

.page-inner {
  max-width: 960px;
  margin: 32px auto;
  padding: 0 20px 60px;
}

.card {
  background: rgba(255, 255, 255, 0.9);
  border-radius: 16px;
  box-shadow: 0 18px 45px rgba(8, 18, 36, 0.08);
  padding: 24px;
}

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}

.card-head h2 {
  margin: 0 0 6px;
  font-size: 1.4rem;
}

.muted {
  margin: 0;
  color: #6b7280;
  font-size: 0.95rem;
}

.status {
  margin: 12px 0;
  color: #374151;
}

.status.error {
  color: #b91c1c;
}

.status.warning {
  color: #b45309;
}

.agent-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.agent-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 16px;
  border-radius: 12px;
  background: rgba(245, 247, 255, 0.9);
  border: 1px solid rgba(59, 130, 246, 0.15);
}

.meta .name {
  font-weight: 700;
  font-size: 1.05rem;
}

.meta .email {
  color: #6b7280;
  font-size: 0.92rem;
}

.actions {
  display: flex;
  gap: 8px;
}

.btn {
  padding: 8px 14px;
  border-radius: 8px;
  border: none;
  cursor: pointer;
  font-weight: 700;
  background: linear-gradient(90deg, #6cc1ff, #6ef1c6);
  color: #042033;
}

.btn.approve {
  background: linear-gradient(90deg, #34d399, #10b981);
  color: #064e3b;
}

.btn.reject {
  background: linear-gradient(90deg, #fca5a5, #f87171);
  color: #7f1d1d;
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .card-head {
    flex-direction: column;
    align-items: flex-start;
  }

  .agent-item {
    flex-direction: column;
    align-items: flex-start;
  }

  .actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
