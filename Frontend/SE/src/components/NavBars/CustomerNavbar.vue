<template>
  <nav class="colorful-nav customer-nav" role="navigation" aria-label="Customer navigation">
    <div class="nav-inner">

      <template v-if="hasRouter">
        <router-link :to="brandHref" class="brand" aria-label="Go to dashboard">
          <span class="logo" aria-hidden>
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
              <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-cust)" />
              <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round"
                stroke-linejoin="round" opacity="0.95" />
              <defs>
                <linearGradient id="g-cust" x1="0" x2="1">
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
              <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-cust2)" />
              <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round"
                stroke-linejoin="round" opacity="0.95" />
              <defs>
                <linearGradient id="g-cust2" x1="0" x2="1">
                  <stop offset="0" stop-color="#6FA1F9" />
                  <stop offset="1" stop-color="#C36BF8" />
                </linearGradient>
              </defs>
            </svg></span>
          <span class="brand-text">Shop Assist</span>
        </div>
      </template>
      <div class="left-group">
        <div class="dropdown" tabindex="0" aria-label="Electronics categories">
          <button class="nav-btn" aria-haspopup="true" aria-expanded="false">
            Electronics <span class="caret">▾</span>
          </button>&nbsp;
          <ul class="dropdown-menu" role="menu" aria-hidden="true">
            <li role="none"><router-link role="menuitem" to="/category/laptops">Laptops</router-link></li>
            <li role="none"><router-link role="menuitem" to="/category/mobiles">Mobiles</router-link></li>
            <li role="none"><router-link role="menuitem" to="/category/headphones">Headphones</router-link></li>
          </ul>
        </div>
        <router-link :to="{ name: 'customer-service' }" class="nav-btn">💬 Customer Service</router-link>
      </div>

      <input v-model="searchTerm" @keyup.enter="handleSearch" placeholder="Search" class="nav-search" aria-label="Search products" />
      <div class="right-actions">
        <router-link :to="{ name: 'cart' }" class="nav-btn" aria-label="Cart"><span class="icon">🛒</span></router-link>
        <router-link :to="{ name: 'customer-orders' }" class="nav-btn">My orders</router-link>
        <router-link :to="{ name: 'customer-profile' }" class="nav-btn profile-link" aria-label="Profile"><span
            class="icon">👤</span> Profile</router-link>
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

const brandHref = computed(() => {
  const rn = (route && route.name) ? String(route.name).toLowerCase() : ''
  if (rn) {
    if (rn.includes('admin')) return '/admin-dashboard'
    if (rn === 'product-info' || rn === 'productinfo') return '/customer-dashboard'
    if (rn.startsWith('customer') || rn === 'customer-dashboard' || rn === 'customer-service') return '/customer-dashboard'
    if (rn.includes('agent')) return '/agent-dashboard'
  }
  const p = (route && route.path) ? String(route.path) : '/'
  const lower = p.toLowerCase()
  if (lower.includes('/admin')) return '/admin-dashboard'
  if (lower.includes('/product-info') || lower.includes('/productinfo')) return '/customer-dashboard'
  if (lower.includes('/customer')) return '/customer-dashboard'
  if (lower.includes('/agent')) return '/agent-dashboard'
  return '/'
})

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

import { ref } from 'vue'
const searchTerm = ref('')
function handleSearch() {
  const q = String(searchTerm.value || '').trim()
  if (!q) return
  try {
    if (hasRouter && router) {
      // If already on customer dashboard or customer pages, just update query
      const currentName = (route && route.name) ? String(route.name) : ''
      const currentPath = (route && route.path) ? String(route.path) : ''
      if (currentName === 'customer-dashboard' || currentName === 'category' || currentPath.includes('/customer') || currentPath.includes('/category')) {
        router.push({ path: route.path, query: { ...route.query, search: q } })
      } else {
      router.push({ name: 'customer-dashboard', query: { search: q } })
      }
      searchTerm.value = ''
      return
    }
  } catch (e) { }
  if (typeof window !== 'undefined') {
    window.location.href = `/customer-dashboard?search=${encodeURIComponent(q)}`
  }
}
</script>

<style scoped>
.customer-nav {
  position: sticky;
  top: 8px;
  z-index: 55;
  padding: 8px 12px
}

.nav-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  align-items: center;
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
  background-clip: text;
  -webkit-background-clip: text;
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
  color: #fff
}

.nav-btn {
  background: rgba(255, 255, 255, 0.98);
  border: 3px solid rgba(56, 187, 248, 0.94);
  border-radius: 999px;
  padding: 8px 12px;
  cursor: pointer;
  font-weight: 700;
  color: #0b0b0b;
  transition: transform .18s cubic-bezier(.2, .9, .3, 1), box-shadow .18s ease, background-color .18s ease;
  white-space: nowrap;
  position: relative;
  will-change: transform;
  text-decoration: none;
}

.nav-btn:hover {
  transform: translateY(-5px) scale(1.02);
  background: rgba(255, 255, 255, 1);
  box-shadow: 0 14px 30px rgba(6, 12, 22, 0.14);
}

.nav-btn::after {
  content: '';
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: 6px;
  height: 3px;
  border-radius: 999px;
  background: linear-gradient(90deg, rgba(72, 46, 239, 0.896), rgba(140, 62, 241, 0.874));
  transform: scaleX(0);
  transform-origin: left center;
  transition: transform .26s cubic-bezier(.2, .8, .25, 1), opacity .16s ease;
  opacity: 0;
}

.nav-btn:hover::after,
.nav-btn.selected::after {
  transform: scaleX(1);
  opacity: 1;
}

.nav-btn.selected {
  color: #020202;
  box-shadow: 0 8px 20px rgba(16, 24, 40, 0.08);
}

.nav-btn-cs {
  color: #020202;
  box-shadow: 0 8px 20px rgba(16, 24, 40, 0.08);
  border: 3px solid rgb(66, 190, 243);
  padding: 7px 10px;
  border-radius: 18px;
  cursor: pointer;
  font-weight: 700;
  transition: transform .16s ease, background-color .16s ease;
  white-space: nowrap;
  position: relative;
}

.nav-btn-cs::after {
  background: linear-gradient(90deg, rgba(244, 85, 85, 0.823), rgba(255, 255, 255, 0.725));
}

.nav-search {
  padding: 8px 12px;
  border-radius: 999px;
  border: 3px solid rgba(91, 230, 237, 0.823);
  background: rgba(255, 255, 255, 0.96);
  color: #222;
  min-width: 110px;
  flex: 0 1 220px;
  transition: box-shadow .16s ease, transform .12s ease;
}

.nav-search:focus {
  outline: none;
  box-shadow: 0 6px 20px rgba(34, 34, 34, 0.12);
  transform: translateY(-2px);
}

.icon {
  margin-right: 6px;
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
  background: radial-gradient(400px 80px at 10% 40%, rgba(255, 87, 87, 0.06), transparent 8%), radial-gradient(400px 80px at 90% 60%, rgba(88, 219, 139, 0.04), transparent 12%);
  filter: blur(14px) saturate(110%);
  pointer-events: none;
}


@keyframes brandFloat {
  0% {
    transform: translateY(0)
  }

  50% {
    transform: translateY(-3px)
  }

  100% {
    transform: translateY(0)
  }
}


@keyframes microPulse {
  0% {
    transform: scale(1);
    opacity: 1
  }

  50% {
    transform: scale(1.02);
    opacity: .96
  }

  100% {
    transform: scale(1);
    opacity: 1
  }
}

.right-actions .nav-btn,
.nav-btn {
  transition: transform .16s ease, box-shadow .16s ease
}

.right-actions .nav-btn:hover {
  animation: microPulse .42s ease-in-out 1
}


.profile-link {
  display: inline-flex;
  align-items: center;
  gap: 6px
}

.right-actions {
  display: flex;
  gap: 8px;
  align-items: center
}

.nav-btn {
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.98), rgba(250, 252, 255, 0.98));
  border: 2px solid rgba(56, 187, 248, 0.14);
  color: #071126;
}

.nav-btn:hover {
  transform: translateY(-6px) scale(1.02);
  box-shadow: 0 18px 44px rgba(8, 18, 36, 0.10);
}

.dropdown {
  position: relative;
  display: inline-block;
}

.dropdown .nav-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.dropdown .caret {
  margin-left: 8px;
  font-size: 0.82rem;
  opacity: 0.86;
  transition: transform .18s ease, opacity .18s ease
}

.dropdown-menu {
  position: absolute;
  top: calc(100% + 10px);
  left: 0;
  min-width: 180px;
  background: linear-gradient(180deg, #ffffff, #fbfdff);
  border-radius: 12px;
  box-shadow: 0 16px 40px rgba(8, 18, 36, 0.12);
  padding: 8px 6px;
  opacity: 0;
  transform: translateY(-6px) scale(.98);
  pointer-events: none;
  transition: opacity .18s ease, transform .18s cubic-bezier(.2, .9, .3, 1);
  z-index: 120;
}

.dropdown:focus-within .dropdown-menu,
.dropdown:hover .dropdown-menu {
  opacity: 1;
  transform: translateY(0) scale(1);
  pointer-events: auto;
}

.dropdown-menu li {
  list-style: none;
  margin: 0;
  padding: 0
}

.dropdown-menu li a {
  display: block;
  padding: 10px 14px;
  color: #072033;
  text-decoration: none;
  font-weight: 700;
  border-radius: 8px;
  transition: background .12s ease, transform .12s ease
}

.dropdown-menu li a:hover,
.dropdown-menu li a:focus {
  background: rgba(6, 12, 22, 0.04);
  transform: translateX(6px)
}

@media (prefers-reduced-motion: reduce) {
  .dropdown .caret {
    transition: none
  }

  .dropdown-menu {
    transition: none
  }
}

.router-link-active {
  color: #021025 !important;
  transform: translateY(-4px) scale(1.01);
  box-shadow: 0 20px 46px rgba(8, 18, 36, 0.12);
}

.nav-inner::after {
  content: '';
  position: absolute;
  inset: -18px -28px -36px -28px;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(ellipse at center, rgba(255, 255, 255, 0.02), transparent 40%);
  filter: blur(22px) saturate(110%);
  animation: haloPulse 6s ease-in-out infinite;
}

@keyframes haloPulse {
  0% {
    transform: scale(0.995);
    opacity: .9
  }

  50% {
    transform: scale(1.01);
    opacity: 1
  }

  100% {
    transform: scale(0.995);
    opacity: .9
  }
}

.nav-btn:focus-visible,
.nav-btn:focus {
  outline: 3px solid rgba(56, 187, 248, 0.14);
  outline-offset: 4px;
}

@media (prefers-reduced-motion: reduce) {

  .nav-inner,
  .nav-inner::before,
  .nav-inner::after,
  .nav-btn,
  .router-link-active {
    animation: none !important;
    transition: none !important;
  }
}

@media (max-width: 720px) {
  .nav-inner {
    padding: 8px 12px
  }

  .left-group {
    display: none
  }

  .right-actions {
    gap: 6px
  }

  .nav-search {
    min-width: 90px
  }
}
</style>
