import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'

import App from './App.vue'
import HomePage from './components/HomePage.vue'
import LoginPage from './components/LoginPage.vue'
import RegisterPage from './components/RegisterPage.vue'
// Customer Pages
import CustomerDashboard from './components/Customer/CustomerDashboard.vue'
import CustomerService from './components/Customer/CustomerService.vue'
import CartView from './components/Customer/CartView.vue'
import ProfileView from './components/ProfileView.vue'
import CustomerOrders from './components/Customer/CustomerOrders.vue'
import ProductInfo from './components/Customer/ProductInfo.vue'
// Agent pages
import AgentDashboard from './components/Agent/AgentDashboard.vue'
import AdminDashboard from './components/Admin/AdminDashboard.vue'
import AgentChat from './components/Agent/AgentChat.vue'
import AcceptChat from './components/Agent/AcceptChat.vue'
import CustomerInfo from './components/Agent/Customer-info.vue'
//Admin pages
import AdminSummary from './components/Admin/AdminSummary.vue'
import AddProduct from './components/Admin/AddProduct.vue'
import ProductDetail from './components/Admin/ProductDetail.vue'
import AdminAgentRequests from './components/Admin/AdminAgentRequests.vue'
import { useAuthStore } from './stores/auth'


const routes = [
  { name: 'home', path: '/', component: HomePage, meta: { requireAuth: false } },
  { name: 'login', path: '/login', component: LoginPage, meta: { requireAuth: false } },
  { name: 'register', path: '/register', component: RegisterPage, meta: { requireAuth: false } },

  // Customer routes - require customer role
  { name: 'customer-dashboard', path: '/customer-dashboard', component: CustomerDashboard, meta: { requireAuth: true, role: 'customer' } },
  { name: 'customer-service', path: '/customer/service', component: CustomerService, meta: { requireAuth: true, role: 'customer' } },
  { name: 'customer-profile', path: '/customer/profile', component: ProfileView, meta: { requireAuth: true, role: 'customer' } },
  { name: 'cart', path: '/customer/cart', component: CartView, meta: { requireAuth: true, role: 'customer' } },
  { name: 'customer-orders', path: '/customer/orders', component: CustomerOrders, meta: { requireAuth: true, role: 'customer' } },
  { name: 'product-info', path: '/product-info/:id', component: ProductInfo, meta: { requireAuth: true, role: 'customer' }, alias: ['/productinfo/:id', '/customer/product/:id'] },

  { name: 'category', path: '/category/:slug', component: CustomerDashboard, meta: { requireAuth: true, role: 'customer' } },

  // Admin routes - require admin role
  { name: 'admin-dashboard', path: '/admin-dashboard', component: AdminDashboard, meta: { requireAuth: true, role: 'admin' } },
  { name: 'admin-summary', path: '/admin/summary', component: AdminSummary, meta: { requireAuth: true, role: 'admin' } },
  { name: 'admin-add-product', path: '/admin/add-product', component: AddProduct, meta: { requireAuth: true, role: 'admin' } },
  { name: 'admin-product', path: '/admin/product/:id', component: ProductDetail, meta: { requireAuth: true, role: 'admin' } },
  { name: 'admin-agent-requests', path: '/admin/agent-requests', component: AdminAgentRequests, meta: { requireAuth: true, role: 'admin' } },

  // Agent routes - require agent role
  { name: 'agent-dashboard', path: '/agent-dashboard', component: AgentDashboard, meta: { requireAuth: true, role: 'agent' } },
  { name: 'agent-chat', path: '/agent-dashboard/agent-chat', component: AgentChat, meta: { requireAuth: true, role: 'agent' } },
  { name: 'incoming-chat', path: '/agent-dashboard/incoming-chat', component: AcceptChat, meta: { requireAuth: true, role: 'agent' } },

  { name: 'agent-ticket', path: '/agent-dashboard/tickets/:id', component: AgentChat, meta: { requireAuth: true, role: 'agent' } },
  { name: 'customer-info', path: '/agent-dashboard/customer-info/:id', component: CustomerInfo, meta: { requireAuth: true, role: 'agent' }, props: true },
  { name: 'customer-info-lookup', path: '/agent-dashboard/customer-info', component: CustomerInfo, meta: { requireAuth: true, role: 'agent' }, props: (route) => ({ id: route.query.id }) },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

const pinia = createPinia()

router.beforeEach((to, from, next) => {
  const authStore = useAuthStore(pinia)
  const meta = to.meta || {}
  const requireAuth = meta.requireAuth === true
  const requiredRole = meta.role
  const userRole = authStore.userRole

  // Public routes (no auth required) - only home, login, register
  if (!requireAuth) {
    // Redirect authenticated users away from login/register
    if ((to.name === 'login' || to.name === 'register') && authStore.isAuthenticated) {
      // Redirect based on actual user role
      const redirectMap = {
        'customer': '/customer-dashboard',
        'agent': '/agent-dashboard',
        'admin': '/admin-dashboard'
      }
      return next(redirectMap[userRole] || '/')
    }
    return next()
  }

  // Protected routes - require authentication
  if (!authStore.isAuthenticated) {
    // Not authenticated - redirect to login with return URL
    return next({
      name: 'login',
      query: { redirect: to.fullPath }
    })
  }

  // Check role match - user must have the correct role for the route
  if (requiredRole && userRole !== requiredRole) {
    // Role mismatch - redirect to appropriate dashboard based on user's actual role
    const redirectMap = {
      'customer': '/customer-dashboard',
      'agent': '/agent-dashboard',
      'admin': '/admin-dashboard'
    }
    // If user has a valid role, redirect to their dashboard
    if (userRole && redirectMap[userRole]) {
      return next(redirectMap[userRole])
    }
    // If user has no valid role or unknown role, redirect to home
    return next('/')
  }

  // All checks passed - allow navigation
  next()
})

const app = createApp(App)
app.use(pinia)
app.use(router)
app.mount('#app')
