<template>
  <nav class="colorful-nav" role="navigation" aria-label="Main navigation">
    <div class="nav-inner">
      <template v-if="hasRouter">
        <router-link :to="brandHref" class="brand" aria-label="Shop Assist home">
          <span class="logo" aria-hidden>
            <!-- tiny inline SVG mark (shopping bag + spark) -->
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img">
              <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g)" />
              <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"/>
              <defs>
                <linearGradient id="g" x1="0" x2="1">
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
            <rect x="3" y="6" width="18" height="14" rx="2" fill="url(#g2)" />
            <path d="M7 6a5 5 0 0 1 10 0" stroke="#fff" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"/>
            <defs>
              <linearGradient id="g2" x1="0" x2="1">
                <stop offset="0" stop-color="#6FA1F9" />
                <stop offset="1" stop-color="#C36BF8" />
              </linearGradient>
            </defs>
          </svg></span>
          <span class="brand-text">Shop Assist</span>
        </div>
      </template>

      <div class="actions">
        <router-link :to="{ name: 'login' }" class="btn ghost" aria-label="Login">Login</router-link>
        <router-link :to="{ name: 'register' }" class="btn primary" aria-label="Register">Register</router-link>
      </div>
    </div>
  </nav>
</template>

<script setup>
  import { computed, getCurrentInstance } from 'vue'
  import { useRouter, useRoute } from 'vue-router'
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
    }catch(__){
      hasRouter = false
    }
  }

const brandHref = computed(() => {
  const rn = (route && route.name) ? String(route.name).toLowerCase() : ''
  if(rn) {
    if(rn.includes('admin')) return { name: 'admin-dashboard' }
    if(rn === 'product-info' || rn === 'productinfo') return { name: 'customer-dashboard' }
    if(rn.startsWith('customer') || rn === 'customer-dashboard' || rn === 'customer-service') return { name: 'customer-dashboard' }
    if(rn.includes('agent')) return { name: 'agent-dashboard' }
  }
  const p = (route && route.path) ? String(route.path) : '/'
  const lower = p.toLowerCase()
  if(lower.includes('/admin')) return { name: 'admin-dashboard' }
  if(lower.includes('/product-info') || lower.includes('/productinfo') || lower.match(/\/product(?!-info)/)) return { name: 'customer-dashboard' }
  if(lower.includes('/customer')) return { name: 'customer-dashboard' }
  return '/'
})

</script>

<style scoped>
.colorful-nav{
  position: sticky;
  top: 12px;
  z-index: 80;
  padding: 6px 12px;
  pointer-events: auto;
}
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
.brand-text{ font-weight:900; margin-left:4px; color: #fadf19 }

.actions{
  display:flex;
  gap:10px;
  align-items:center;
}
.btn{
  padding:8px 14px;
  border-radius:999px;
  font-weight:700;
  border:0;
  cursor:pointer;
  text-decoration:none;
  display:inline-flex;
  align-items:center;
  justify-content:center;
  transition: transform .14s ease, box-shadow .12s ease, opacity .12s ease;
}
.btn.ghost{
  background: rgb(240, 146, 235);
  color: rgba(4, 16, 18, 0.96);
  border: 1px solid rgba(255,255,255,0.08);
  backdrop-filter: blur(4px);
}
.btn.primary{
  background: linear-gradient(90deg,#fb9bed,#fba2eb);
  color:#072033;
  box-shadow: 0 12px 30px rgba(12,20,40,0.12);
  padding:9px 16px;
}
.btn:hover{ transform: translateY(-3px); opacity: .98 }

.btn:focus{ outline: 3px solid rgba(99,102,241,0.18); outline-offset: 3px }

@media (max-width: 640px){
  .nav-inner{ padding: 10px 12px; }
  .brand{ font-size: 1rem }
  .actions{ gap:8px }
  .btn{ padding:8px 10px; font-size:0.92rem }
}

</style>
