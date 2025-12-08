<template>
  <nav class="colorful-nav admin-nav" role="navigation" aria-label="Admin navigation">
    <div class="nav-inner">
      
        <template v-if="hasRouter">
          <router-link :to="brandHref" class="brand" aria-label="Go to dashboard">
            <span class="logo" aria-hidden>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
                <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-admin)" />
                <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"/>
                <defs>
                  <linearGradient id="g-admin" x1="0" x2="1">
                    <stop offset="0" stop-color="#6FA1F9" />
                    <stop offset="1" stop-color="#C36BF8" />
                  </linearGradient>
                </defs>
              </svg>
            </span>
            <span class="brand-text">{{ brand }}</span>
          </router-link>
        </template>
        <template v-else>
          <div class="brand"><span class="logo" aria-hidden>
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
              <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g-admin2)" />
              <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"/>
              <defs>
                <linearGradient id="g-admin2" x1="0" x2="1">
                  <stop offset="0" stop-color="#6FA1F9" />
                  <stop offset="1" stop-color="#C36BF8" />
                </linearGradient>
              </defs>
            </svg></span>
            <span class="brand-text">{{ brand }}</span>
          </div>
        </template>
        <div class="left-group">
          <template v-for="(link, idx) in filteredLinks" :key="idx">
            <router-link v-if="hasRouter && !link.external" :to="link.to" class="nav-btn" :class="{ selected: isActive(link) }">{{ link.name }}</router-link>
            <a v-else :href="link.to" class="nav-btn" :target="link.external ? '_blank' : '_self'">{{ link.name }}</a>
          </template>
        </div>
      

      
        <input v-model="searchTerm" @keyup.enter="handleSearch" placeholder="Quick search" class="nav-search" aria-label="Admin quick search" />
        <div class="right-actions">
          <button class="nav-btn ghost" @click="handleLogout">Logout</button>
        </div>
      
    </div>
  </nav>
</template>

<script setup>
import { getCurrentInstance, computed, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()

let router = null
let route = { path: (typeof window !== 'undefined' && window.location && window.location.pathname) ? window.location.pathname : '/' }
let hasRouter = false
try{
  router = useRouter()
  route = useRoute()
  hasRouter = !!router
}catch(e){
  try{
    const inst = getCurrentInstance()
    if(inst && inst.appContext && inst.appContext.config.globalProperties && inst.appContext.config.globalProperties.$router){
      hasRouter = true
      router = inst.appContext.config.globalProperties.$router
      route = inst.appContext.config.globalProperties.$route || route
    }
  }catch(__){ hasRouter = false }
}

const props = defineProps({
  links: {
    type: Array,
    default: () => ([
      { name: 'Add Product', to: '/admin/add-product' },
      { name: 'Summary', to: '/admin/summary' },
      { name: 'Agent Requests', to: '/admin/agent-requests' },
    ])
  },
  brand: { type: String, default: 'Shop Assist' }
})

const filteredLinks = computed(() => {
  const arr = (props && props.links) ? props.links : []
  return arr.filter(l => {
    const name = String((l && l.name) || '').toLowerCase()
    const to = String((l && l.to) || '').toLowerCase()
    if(name.includes('dashboard')) return false
    if(to.includes('dashboard')) return false
    return true
  })
})

const brandHref = computed(() => {
  const p = (route && route.path) ? route.path : String(route || '/')
  const lower = String(p).toLowerCase()
  if(lower.includes('/admin')) return '/admin-dashboard'
  if(lower.includes('/customer')) return '/customer-dashboard'
  if(lower.includes('/agent')) return '/agent-dashboard'
  return '/'
})

const searchTerm = ref('')
function handleSearch() {
  const q = String(searchTerm.value || '').trim()
  if (!q) return
  if (hasRouter && router) {
    try {
      // Search on admin dashboard if we're on an admin page
      const currentPath = (route && route.path) ? String(route.path) : ''
      if (currentPath.includes('/admin')) {
        router.push({ name: 'admin-dashboard', query: { search: q } })
      } else {
        // Fallback to customer dashboard for product search
      router.push({ name: 'customer-dashboard', query: { search: q } })
      }
      searchTerm.value = ''
      return
    } catch (e) { }
  }
  if (typeof window !== 'undefined') {
    const currentPath = window.location.pathname
    if (currentPath.includes('/admin')) {
      window.location.href = `/admin-dashboard?search=${encodeURIComponent(q)}`
    } else {
    window.location.href = `/customer-dashboard?search=${encodeURIComponent(q)}`
    }
  }
}

const isActive = (link) => {
  if(!hasRouter || !link.to) return false
  return route.path === link.to
}

function handleLogout(){
  auth.logout()
  if(hasRouter && router){
    try{
      router.push({ name: 'login' })
    }catch{
      router.push('/login')
    }
  }else if(typeof window !== 'undefined'){
    window.location.href = '/login'
  }
}
</script>

<style scoped>
.customer-nav{ 
  position: sticky; 
  top: 8px; 
  z-index: 55; 
  padding: 8px 12px }
.nav-inner{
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
  border: 1px solid rgba(255,255,255,0.06);
  box-shadow: 0 10px 30px rgba(6,12,28,0.12);
}
.brand{
  font-weight:900;
  font-size:1.12rem;
  letter-spacing:0.4px;
  color: #fff;
  display:inline-flex;
  align-items:center;
  gap:10px;
  
  text-decoration:none;
  padding:6px 10px;
  border-radius:10px;
  background: linear-gradient(90deg, rgba(255,255,255,0.06), rgba(255,255,255,0.02));
  -webkit-background-clip: text;
  background-clip: text;
}
 .brand:hover{ transform: translateY(-2px); }

.logo{ display:inline-flex; align-items:center; justify-content:center; width:36px; height:36px; border-radius:9px; box-shadow: 0 6px 18px rgba(12,20,40,0.12); overflow:hidden; }
.brand-text{ font-weight:900; margin-left:4px; color: #fff }

.nav-btn{
  background: rgba(255,255,255,0.98);
  border:3px solid rgba(56, 187, 248, 0.94);
  border-radius:999px;
  padding:8px 12px;
  cursor:pointer;
  font-weight:700;
  color:#0b0b0b;
  text-decoration: none;
  transition: transform .18s cubic-bezier(.2,.9,.3,1), box-shadow .18s ease, background-color .18s ease;
  white-space:nowrap;
  position:relative;
  will-change: transform;
}
.nav-btn:hover{
  transform: translateY(-5px) scale(1.02);
  background: rgba(255,255,255,1);
  box-shadow: 0 14px 30px rgba(6,12,22,0.14);
}
.nav-btn.selected{
  color:#020202;
  box-shadow: 0 8px 20px rgba(16,24,40,0.08);
}
.nav-btn-cs{
  color:#020202;
  box-shadow: 0 8px 20px rgba(16,24,40,0.08);
  border: 3px solid rgba(66, 190, 243, 0.93);
  padding:7px 10px;
  border-radius: 18px;
  cursor:pointer;
  font-weight:700;
  transition: transform .16s ease, background-color .16s ease;
  white-space:nowrap;
  position:relative;
}
.nav-search{
  padding:8px 12px;
  border-radius:999px;
  border:3px solid rgba(91, 230, 237, 0.823);
  background: rgba(255,255,255,0.96);
  color:#222;
  min-width:110px;
  flex: 0 1 220px;
  transition: box-shadow .16s ease, transform .12s ease;
}
.nav-search:focus{
  outline: none;
  box-shadow: 0 6px 20px rgba(34,34,34,0.12);
  transform: translateY(-2px);
}
.icon{ 
  margin-right:8px ;
  
}

@keyframes gradientShift{
  0%{ background-position:0% 50%; }
  50%{ background-position:100% 50%; }
  100%{ background-position:0% 50%; }
}

@keyframes navPop{
  from{ transform: translateY(8px) scale(.995); opacity:0 }
  to{ transform: translateY(0) scale(1); opacity:1 }
}

.nav-inner::before{
  content: '';
  position: absolute;
  inset: -6px -10px -14px -10px;
  z-index:1;
  background: radial-gradient(400px 80px at 10% 40%, rgba(255,87,87,0.06), transparent 8%), radial-gradient(400px 80px at 90% 60%, rgba(88,219,139,0.04), transparent 12%);
  filter: blur(14px) saturate(110%);
  pointer-events: none;
}


@keyframes brandFloat{
  0%{ transform: translateY(0) }
  50%{ transform: translateY(-3px) }
  100%{ transform: translateY(0) }
}


@keyframes microPulse{
  0%{ transform: scale(1); opacity:1 }
  50%{ transform: scale(1.02); opacity:.96 }
  100%{ transform: scale(1); opacity:1 }
}

.right-actions{ display:flex; gap:16px; align-items:center }
.right-actions .nav-btn, .nav-btn{ 
  transition: transform .16s ease, box-shadow .16s ease 
}
.right-actions .nav-btn:hover{ 
  animation: microPulse .42s ease-in-out 1 
}

/* Ensure left-group links show no underline */
.left-group a, .left-group .nav-btn, .left-group router-link {
  text-decoration: none !important;
}

@media (max-width: 720px){
  .nav-inner{ padding:8px 12px }
  .left-group{ display:none }
  .right-actions{ gap:6px }
  .nav-search{ min-width: 90px }
}

</style>
