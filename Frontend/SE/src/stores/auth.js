import { defineStore } from 'pinia'

const API_BASE = import.meta.env.VITE_API_BASE || ''
const SESSION_KEY = 'support_auth_session'  // Single session, not multi-role
const USER_ROLE_KEY = 'support_user_role'

const readSession = () => {
  try {
    return JSON.parse(localStorage.getItem(SESSION_KEY) || 'null')
  } catch (error) {
    console.warn('Failed to parse auth session', error)
    return null
  }
}

const writeSession = (session) => {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session || null))
}

const resolveInitialState = () => {
  const session = readSession()
  return {
    token: session?.token || '',
    user: session?.user || null,
    // Role comes from JWT token only, not localStorage (prevents spoofing)
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    ...resolveInitialState(),
    loading: false,
    error: '',
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    userRole: (state) => (state.user?.role || '').toLowerCase(),
    authHeader: (state) => (state.token ? { Authorization: `Bearer ${state.token}` } : {}),
  },
  actions: {
    persistSession(token, user) {
      writeSession({ token, user })
    },
    async login(email, password) {
      this.loading = true
      this.error = ''
      try {
        const response = await fetch(`${API_BASE}/api/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password }),
        })
        const payload = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(payload.message || payload.error || 'Unable to login')
        }
        // Store the token and user data (role comes from user.role)
        this.token = payload.token
        this.user = payload.user
        this.persistSession(payload.token, payload.user)
        return payload
      } catch (error) {
        this.error = error instanceof Error ? error.message : 'Unknown error'
        throw error
      } finally {
        this.loading = false
      }
    },
    logout() {
      this.token = ''
      this.user = null
      writeSession(null)
    },
    setUser(user) {
      this.user = user
      if (this.token) {
        this.persistSession(this.token, user)
      }
    },
  },
})
