<template>
  <nav class="colorful-nav agent-nav" role="navigation" aria-label="Agent navigation">
    <div class="nav-inner">

      <div class="left-area">
        <template v-if="hasRouter">
          <router-link :to="brandHref" class="brand" aria-label="Go to dashboard">
            <span class="logo" aria-hidden>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
                <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-agent)" />
                <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round"
                  stroke-linejoin="round" opacity="0.95" />
                <defs>
                  <linearGradient id="g-agent" x1="0" x2="1">
                    <stop offset="0" stop-color="#6FA1F9" />
                    <stop offset="1" stop-color="#C36BF8" />
                  </linearGradient>
                </defs>
              </svg>
            </span>
            <span class="brand-text">Shop Assist</span>
          </router-link>
        </template>
        <template v-else>
          <div class="brand"><span class="logo" aria-hidden>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
                <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-agent2)" />
                <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round"
                  stroke-linejoin="round" opacity="0.95" />
                <defs>
                  <linearGradient id="g-agent2" x1="0" x2="1">
                    <stop offset="0" stop-color="#6FA1F9" />
                    <stop offset="1" stop-color="#C36BF8" />
                  </linearGradient>
                </defs>
              </svg></span>
            <span class="brand-text">Shop Assist</span>
          </div>
        </template>

        <div class="left-group">
          <router-link :to="{ name: 'agent-dashboard' }" class="nav-btn">Tickets</router-link>
          <router-link :to="incomingLink" class="nav-btn">Messages</router-link>
        </div>
      </div>

      <div class="right-actions">

        <button class="nav-btn ghost" @click="logout">Logout</button>
      </div>

    </div>
  </nav>
</template>

<script setup>
import { computed, getCurrentInstance } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'

let router = null
let route = { path: (typeof window !== 'undefined' && window.location && window.location.pathname) ? window.location.pathname : '/' }
let hasRouter = false
try {
  router = useRouter()
  route = useRoute()
  hasRouter = !!router
} catch (e) {
  try {
    const inst = getCurrentInstance()
    if (inst && inst.appContext && inst.appContext.config.globalProperties && inst.appContext.config.globalProperties.$router) {
      hasRouter = true
      router = inst.appContext.config.globalProperties.$router
      route = inst.appContext.config.globalProperties.$route || route
    }
  } catch (__) { hasRouter = false }
}

const brandHref = computed(() => ({ name: 'agent-dashboard' }))

const incomingLink = computed(() => ({ name: 'incoming-chat' }))

function logout() {
  try {
    const auth = useAuthStore()
    auth.logout()
  } catch (e) { }
  try {
    if (hasRouter && router) { router.push({ path: '/' }) }
    else if (typeof window !== 'undefined') window.location.href = '/'
  } catch (e) { }
}
</script>

<style scoped>
.agent-nav {
  position: sticky;
  top: 12px;
  z-index: 80;
  padding: 6px 12px
}

.nav-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  margin-bottom: 10px;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 18px;
  border-radius: 14px;
  background: linear-gradient(90deg, rgba(196, 146, 249, 0.888), rgba(249, 102, 175, 0.926));
  backdrop-filter: blur(8px) saturate(120%);
  border: 1px solid rgba(255, 255, 255, 0.06);
  box-shadow: 0 10px 30px rgba(6, 12, 28, 0.12);
}

.brand {
  font-weight: 900;
  font-size: 1.12rem;
  letter-spacing: 0.4px;
  color: #fff;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  text-decoration: none;
  padding: 6px 10px;
  border-radius: 10px;
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.06), rgba(255, 255, 255, 0.02));
  -webkit-background-clip: text;
  background-clip: text;
}

.brand:hover {
  transform: translateY(-2px);
}

.logo {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 9px;
  box-shadow: 0 6px 18px rgba(12, 20, 40, 0.12);
  overflow: hidden;
}

.brand-text {
  font-weight: 900;
  margin-left: 4px;
  color: #fadf19
}

.left-area {
  display: flex;
  align-items: center;
  gap: 8px
}

.left-group {
  display: flex;
  gap: 8px;
  margin-left: 0;
  align-items: center
}

.nav-btn {
  background: rgba(255, 255, 255, 0.12);
  border: 0;
  border-radius: 999px;
  padding: 8px 12px;
  cursor: pointer;
  font-weight: 700;
  color: #fff;
  transition: transform .16s ease, background-color .16s ease;
  white-space: nowrap;
  position: relative;
  text-decoration: none;

}

.nav-btn:hover {
  transform: translateY(-3px);
  background: rgba(255, 255, 255, 0.14)
}

.nav-btn::after {
  content: '';
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: 6px;
  height: 3px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  transform: scaleX(0);
  transform-origin: left center;
  transition: transform .26s cubic-bezier(.2, .8, .25, 1), opacity .16s ease;
  opacity: 0;

}

.nav-btn:hover::after,
.nav-btn.selected::after {
  transform: scaleX(1);
  opacity: 1
}

.nav-btn.selected {
  background: #fff;
  color: #111;
  box-shadow: 0 8px 20px rgba(16, 24, 40, 0.08)
}

.nav-btn.ghost {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.08)
}

@keyframes gradientShift {
  0% {
    background-position: 0% 50%;
  }

  50% {
    background-position: 100% 50%;
  }

  100% {
    background-position: 0% 50%;
  }
}

@keyframes navPop {
  from {
    transform: translateY(8px) scale(.995);
    opacity: 0
  }

  to {
    transform: translateY(0) scale(1);
    opacity: 1
  }
}

.nav-inner::before {
  content: '';
  position: absolute;
  inset: -6px -10px -14px -10px;
  z-index: 1;
  background: radial-gradient(420px 90px at 10% 40%, rgba(88, 219, 139, 0.06), transparent 8%), radial-gradient(420px 90px at 90% 60%, rgba(111, 161, 249, 0.04), transparent 12%);
  filter: blur(14px) saturate(110%);
  pointer-events: none;
}

@media (max-width: 720px) {
  .nav-inner {
    padding: 8px 12px
  }

  .left-group {
    display: none;
  }

  .right-actions {
    gap: 8px
  }
}


.right-actions {
  display: flex;
  gap: 16px;
  align-items: center
}
</style>
