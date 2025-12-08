<template>
  <div class="orders-page">
    <CustomerNavbar />

    <main class="orders-inner">
      <section class="orders-main">
        <h2>Your Orders</h2>
        <p class="muted">A history of your purchases and delivery status.</p>

        <div v-if="!isLoggedIn" class="empty">
          Please sign in to view your orders.
          <router-link class="btn small" style="margin-left:12px" :to="{ name: 'login' }">Sign in</router-link>
        </div>

        <template v-else>
          <div v-if="loading" class="empty">Loading orders…</div>
          <div v-else-if="error" class="empty error">{{ error }}</div>
          <div v-else-if="orders.length === 0" class="empty">You have no orders yet.</div>
        <div v-else class="orders-list">
          <article
            v-for="o in orders"
            :key="o.id"
            class="order-card"
            :class="{ expanded: expandedOrderId === o.id }"
            tabindex="0"
            role="button"
            @click="toggleOrder(o.id)"
            @keydown.enter.prevent="toggleOrder(o.id)"
            @keydown.space.prevent="toggleOrder(o.id)"
          >
            <div class="order-head">
              <div class="order-id-block">
                <div class="order-id">{{ o.id }}</div>
                <div class="order-date">{{ formatDate(o.createdAt) }}</div>
              </div>
              <div class="order-status" :data-status="o.status">{{ o.status }}</div>
              <div class="order-chevron" :class="{ open: expandedOrderId === o.id }"></div>
            </div>

            <div class="order-body">
              <div class="delivery-info" v-if="o.deliveryDate && o.statusRaw && o.statusRaw.toLowerCase() !== 'cancelled' && o.statusRaw.toLowerCase() !== 'returned' && o.statusRaw.toLowerCase() !== 'refunded' && o.statusRaw.toLowerCase() !== 'partially delivered' && o.statusRaw.toLowerCase() !== 'delivered'">
                <p class="label">Expected delivery</p>
                <strong>{{ formatFullDate(o.deliveryDate) }}</strong>
                <span v-if="deliveryMessage(o.deliveryDate, o.statusRaw)" class="delivery-status">
                  {{ deliveryMessage(o.deliveryDate, o.statusRaw) }}
                </span>
              </div>
              <div class="order-status-info" v-else-if="o.statusRaw && (o.statusRaw.toLowerCase() === 'cancelled' || o.statusRaw.toLowerCase() === 'returned' || o.statusRaw.toLowerCase() === 'refunded' || o.statusRaw.toLowerCase() === 'partially delivered' || o.statusRaw.toLowerCase() === 'delivered')">
                <p class="label">Order status</p>
                <strong class="status-text" :class="o.statusRaw.toLowerCase().replace(/\s+/g, '-')">{{ o.status }}</strong>
                <span v-if="o.refundAmount > 0" class="refund-info">
                  Refund: ₹{{ format(o.refundAmount) }}
                </span>
                <span v-else-if="o.statusRaw.toLowerCase() === 'partially delivered'" class="status-note">
                  Some items have been delivered
                </span>
                <span v-else class="status-note">
                  {{ o.statusRaw.toLowerCase() === 'cancelled' ? 'Order was cancelled' : o.statusRaw.toLowerCase() === 'returned' ? 'Order was returned' : o.statusRaw.toLowerCase() === 'delivered' ? 'Order has been delivered' : 'Refund processed' }}
                </span>
              </div>
              <div class="order-meta">
                <p class="label">Total paid</p>
                <div class="total">₹{{ format(o.total || orderTotal(o.items)) }}</div>
                <div class="breakdown">
                  <span>Subtotal ₹{{ format(o.subtotal || orderTotal(o.items)) }}</span>
                  <span>Shipping ₹{{ format(o.shippingFee || 0) }}</span>
                  <span>Tax ₹{{ format(o.taxAmount || 0) }}</span>
                </div>
              </div>
            </div>

            <transition name="order-expand">
              <div
                v-if="expandedOrderId === o.id"
                class="order-detail-panel"
                @click.stop
              >
                <p class="payment-info">
                  Payment reference: <strong>{{ o.paymentId || 'Not available' }}</strong>
                </p>
                <p v-if="o.refundAmount > 0" class="refund-summary">
                  Refund in progress/issued: <strong>₹{{ format(o.refundAmount) }}</strong>
                </p>
                <ul class="order-items">
                  <li v-for="item in o.items" :key="item.lineId || item.name" class="order-item-row">
                    <img 
                      :src="item.image || placeholderImage" 
                      :alt="item.name || 'Product image'" 
                      class="item-image"
                      @error="(e) => { e.target.src = placeholderImage }"
                      loading="lazy"
                    />
                    <div class="item-info">
                      <p class="item-name">{{ item.name }} <span class="muted">×{{ item.qty }}</span></p>
                      <p class="item-line">Line ID: {{ item.lineId || 'N/A' }}</p>
                      <p class="item-status">Status: <strong>{{ item.statusLabel }}</strong></p>
                      <p class="item-price">Line total: ₹{{ format(item.price * (item.qty || 1)) }}</p>
                      <p v-if="item.refundStatus" class="item-refund">
                        Refund: <strong>{{ item.refundStatusLabel }}</strong>
                        <span v-if="item.refundDate">• {{ formatFullDate(item.refundDate) }}</span>
                        <span v-if="item.refundAmount">• ₹{{ format(item.refundAmount) }}</span>
                      </p>
                    </div>
                    <div class="item-actions">
                      <button
                        class="btn ghost"
                        v-if="canCancelItem(item, o)"
                        :disabled="isActionLoading(itemActionKey(o, item, 'cancel'))"
                        @click.stop="cancelItem(o, item)"
                      >
                        {{ isActionLoading(itemActionKey(o, item, 'cancel')) ? 'Cancelling…' : 'Cancel item' }}
                      </button>
                      <button
                        class="btn ghost"
                        v-if="canReturnItem(item, o)"
                        :disabled="isActionLoading(itemActionKey(o, item, 'return'))"
                        @click.stop="returnItem(o, item)"
                      >
                        {{ isActionLoading(itemActionKey(o, item, 'return')) ? 'Requesting…' : 'Return item' }}
                      </button>
                    </div>
                  </li>
                </ul>
                <div class="order-actions">
                  <button
                    class="btn danger"
                    v-if="canCancelOrder(o)"
                    :disabled="isActionLoading(orderActionKey(o, 'cancel'))"
                    @click.stop="cancelOrder(o)"
                  >
                    {{ isActionLoading(orderActionKey(o, 'cancel')) ? 'Cancelling…' : 'Cancel full order' }}
                  </button>
                  <button
                    class="btn secondary"
                    v-if="canReturnOrder(o)"
                    :disabled="isActionLoading(orderActionKey(o, 'return'))"
                    @click.stop="returnOrder(o)"
                  >
                    {{ isActionLoading(orderActionKey(o, 'return')) ? 'Requesting…' : 'Return full order' }}
                  </button>
                </div>
                <p v-if="actionError && expandedOrderId === o.id" class="action-error">{{ actionError }}</p>
                <p v-if="actionSuccess && expandedOrderId === o.id" class="action-success">{{ actionSuccess }}</p>
              </div>
            </transition>
          </article>
        </div>
        </template>
      </section>

      <aside class="orders-side">
        <div class="help-card">
          <h3>Need help?</h3>
          <p class="muted">Contact support or check your tickets from Customer Service.</p>
          <router-link to="/customer/service" class="btn small">Open Customer Service</router-link>
        </div>
      </aside>
    </main>
  </div>
</template>

<script setup>
import CustomerNavbar from '../NavBars/CustomerNavbar.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '../../stores/auth'

const API_BASE = import.meta.env.VITE_API_BASE || ''

// Placeholder image used when product image is not available
const placeholderImage = new URL('../../assets/1.1.png', import.meta.url).href

// Cache for product images keyed by product_id
const productImages = ref({})

async function fetchProductImage(id) {
  if (!id) return placeholderImage
  const key = String(id)
  if (productImages.value[key]) return productImages.value[key]
  try {
    const res = await fetch(`${API_BASE}/api/products/${encodeURIComponent(key)}`)
    if (!res.ok) throw new Error('not-found')
    const data = await res.json().catch(() => null)
    // Handle different image formats: URL string, base64, or array
    let img = placeholderImage
    if (data) {
      if (data.images) {
        // If images is a string (URL or base64), use it directly
        if (typeof data.images === 'string' && data.images.trim()) {
          img = data.images.trim()
        }
        // If images is an array, use the first one
        else if (Array.isArray(data.images) && data.images.length > 0) {
          img = data.images[0]
        }
      } else if (data.image && typeof data.image === 'string' && data.image.trim()) {
        img = data.image.trim()
      }
    }
    // Store the image (could be URL or base64 data URI)
    productImages.value[key] = img
    return img
  } catch (e) {
    console.warn(`Failed to fetch product image for ID ${id}:`, e)
    productImages.value[key] = placeholderImage
    return placeholderImage
  }
}

const orders = ref([])
const loading = ref(false)
const error = ref('')
const expandedOrderId = ref(null)
const actionLoading = ref('')
const actionError = ref('')
const actionSuccess = ref('')

const auth = useAuthStore()
const isLoggedIn = computed(() => !!auth.isAuthenticated)

const formatStatusLabel = (status) => {
  const normalized = (status || '').replace(/[_-]+/g, ' ').trim()
  if (!normalized) return 'Pending'
  return normalized
    .split(' ')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

const mapOrder = (order, detail) => {
  const orderData = detail || order
  const created = orderData?.order_date
    ? new Date(orderData.order_date).toISOString()
    : (orderData?.orderDate || new Date().toISOString())
  const statusRaw = (orderData?.status || 'pending').toLowerCase()
  // canonicalize order status so it can be reused for item-level status when needed
  const canonicalOrderStatus = (statusRaw || '').toString().replace(/[_\s-]+/g, '_').replace(/^_+|_+$/g, '') || 'pending'
  const status = formatStatusLabel(statusRaw)
  const deliveryEta = orderData?.delivery_date ? new Date(orderData.delivery_date).toISOString() : null

  const subtotal = Number(orderData?.subtotal ?? orderData?.amount ?? 0)
  const shippingFee = Number(orderData?.shipping_fee ?? 0)
  const taxAmount = Number(orderData?.tax_amount ?? 0)
  const grandTotal = Number(orderData?.amount ?? subtotal + shippingFee + taxAmount)

  const items = Array.isArray(orderData?.products) && orderData.products.length > 0
    ? orderData.products.map((item) => {
      // Normalize status strings into canonical tokens (lowercase, underscores)
      // Get the raw line status - backend always sends this for each item
      const rawLineStatus = item.line_status != null ? String(item.line_status).toLowerCase() : null
      let canonicalLineStatus = rawLineStatus ? rawLineStatus.replace(/[_\s-]+/g, '_').replace(/^_+|_+$/g, '') : null
      
      // Only fall back to order status if line_status is truly missing/null/undefined
      // If line_status is explicitly 'pending', keep it as 'pending' (don't override with order status)
      // This ensures items with different statuses show their actual status
      if (!canonicalLineStatus) {
        canonicalLineStatus = canonicalOrderStatus
      }
      
      // Special case: If order is delivered but item status is still pending, show delivered for that item
      // This handles the case where delivery date has passed but item status hasn't been updated yet
      const isOrderDelivered = deliveryEta && new Date(deliveryEta) <= new Date()
      if (isOrderDelivered && canonicalLineStatus === 'pending' && canonicalOrderStatus !== 'cancelled' && canonicalOrderStatus !== 'returned') {
        canonicalLineStatus = 'delivered'
      }

      // Normalize refund/status fields as well
      const resolvedRefundStatusRaw = item.refund_status != null ? String(item.refund_status).toLowerCase() : null
      const resolvedRefundStatus = resolvedRefundStatusRaw
        ? resolvedRefundStatusRaw.replace(/[_\s-]+/g, '_')
        : (['cancelled', 'return_pending', 'returned'].includes(canonicalLineStatus) ? 'pending' : null)

      const expectsRefund = ['cancelled', 'return_pending', 'returned'].includes(canonicalLineStatus)
      const resolvedRefundAmount = item.refund_amount != null
        ? Number(item.refund_amount)
        : expectsRefund
          ? Number(item.total_amount || item.unit_price || 0)
          : null

      // Get product image from backend response (product_image field)
      // Handle different image formats: URL string, base64, or array
      let productImage = null
      if (item.product_image) {
        if (typeof item.product_image === 'string' && item.product_image.trim()) {
          productImage = item.product_image.trim()
        } else if (Array.isArray(item.product_image) && item.product_image.length > 0) {
          productImage = item.product_image[0]
        }
      }

      return {
        name: item.product_name || `Product #${item.product_id}`,
        qty: item.qty || 1,
        price: Number(item.unit_price || item.total_amount || 0),
        lineId: item.order_product_id,
        product_id: item.product_id,  // Include product_id for image fetching fallback
        image: productImage,  // Use image from backend response
        // `status` is a canonical token used for logic; `statusLabel` is user-friendly
        status: canonicalLineStatus || 'pending',
        statusLabel: formatStatusLabel(canonicalLineStatus || 'pending'),
        refundStatus: resolvedRefundStatus,
        refundStatusLabel: resolvedRefundStatus ? formatStatusLabel(resolvedRefundStatus) : '',
        refundDate: item.refund_date || null,
        refundRequestedAt: item.refund_requested_at || null,
        refundAmount: resolvedRefundAmount,
      }
    })
    : [{
      name: 'Order total',
      qty: 1,
      price: Number(grandTotal || 0),
      lineId: null,
      // For single-line/summarized orders, show order-level canonical status and label
      status: canonicalOrderStatus,
      statusLabel: status,
    }]

  // Compute accurate order-level status based on item statuses
  let computedStatusRaw = statusRaw
  let computedStatus = status
  
  if (items.length > 0) {
    const itemStatuses = items.map(item => item.status)
    const uniqueStatuses = [...new Set(itemStatuses)]
    const isOrderDelivered = deliveryEta && new Date(deliveryEta) <= new Date()
    
    // If all items are cancelled, order is cancelled (only for non-delivered orders)
    if (uniqueStatuses.length === 1 && uniqueStatuses[0] === 'cancelled' && !isOrderDelivered) {
      computedStatusRaw = 'cancelled'
      computedStatus = formatStatusLabel('cancelled')
    }
    // If all items are returned, order is returned
    else if (uniqueStatuses.length === 1 && uniqueStatuses[0] === 'returned') {
      computedStatusRaw = 'returned'
      computedStatus = formatStatusLabel('returned')
    }
    // If any items are return_pending, order is return requested
    else if (itemStatuses.some(s => s === 'return_pending')) {
      computedStatusRaw = 'return requested'
      computedStatus = formatStatusLabel('return requested')
    }
    // If all items are delivered, order is delivered
    else if (uniqueStatuses.length === 1 && uniqueStatuses[0] === 'delivered') {
      computedStatusRaw = 'delivered'
      computedStatus = formatStatusLabel('delivered')
    }
    // If some items are delivered and others are cancelled/returned, show "Partially Delivered"
    else if (itemStatuses.some(s => s === 'delivered') && 
             (itemStatuses.some(s => s === 'cancelled') || itemStatuses.some(s => s === 'returned'))) {
      computedStatusRaw = 'partially delivered'
      computedStatus = formatStatusLabel('partially delivered')
    }
    // If order delivery date has passed and some items are delivered, show "Delivered" instead of "Out For Delivery"
    else if (isOrderDelivered && itemStatuses.some(s => s === 'delivered')) {
      computedStatusRaw = 'delivered'
      computedStatus = formatStatusLabel('delivered')
    }
    // If all items are cancelled/returned (mixed), show the most appropriate status
    else if (uniqueStatuses.every(s => s === 'cancelled' || s === 'returned')) {
      if (itemStatuses.some(s => s === 'returned')) {
        computedStatusRaw = 'returned'
        computedStatus = formatStatusLabel('returned')
      } else {
        computedStatusRaw = 'cancelled'
        computedStatus = formatStatusLabel('cancelled')
      }
    }
  }

  return {
    rawId: orderData?.order_id,
    id: `ORD-${String(orderData?.order_id || '').padStart(6, '0')}`,
    createdAt: created,
    status: computedStatus,
    statusRaw: computedStatusRaw,
    deliveryDate: deliveryEta,
    items,
    subtotal,
    shippingFee,
    taxAmount,
    total: grandTotal,
    paymentId: orderData?.payment_id || null,
    refundAmount: items.reduce((sum, item) => sum + (item.refundAmount || 0), 0),
  }
}

const loadOrders = async () => {
  if (!isLoggedIn.value) {
    orders.value = []
    return
  }

  loading.value = true
  error.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/orders`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (response.status === 401) {
      throw new Error('Your session expired. Please sign in again.')
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load orders.')
    }
    const list = await response.json()
    
    // Fetch details for each order to get products
    const detailed = await Promise.all(
      (Array.isArray(list) ? list : []).map(async (order) => {
        try {
          const detailResp = await fetch(`${API_BASE}/api/orders/${order.order_id}`, {
            headers: {
              'Content-Type': 'application/json',
              ...auth.authHeader,
            },
          })
          if (detailResp.ok) {
            const detail = await detailResp.json()
            return mapOrder(order, detail)
          }
          // If detail fetch fails, use order data directly
          return mapOrder(order, null)
        } catch (err) {
          console.warn('Failed to fetch order details:', err)
          return mapOrder(order, null)
        }
      }),
    )
    orders.value = detailed
    // Ensure all items have images - use backend image if available, otherwise fetch or use placeholder
    try {
      const idsToFetch = new Set()
      for (const o of orders.value || []) {
        for (const it of (o.items || [])) {
          const pid = it && (it.product_id || it.productId)
          // If item doesn't have an image from backend, mark it for fetching
          if (pid && !it.image) {
            idsToFetch.add(String(pid))
          }
          // If no image at all, set placeholder
          if (!it.image) {
            it.image = placeholderImage
          }
        }
      }
      // Fetch missing product images in parallel
      if (idsToFetch.size > 0) {
        await Promise.all(Array.from(idsToFetch).map((id) => fetchProductImage(id)))
        // Assign fetched images to items that don't have images
      for (const o of orders.value || []) {
        for (const it of (o.items || [])) {
          const pid = it && (it.product_id || it.productId)
            // Only use fetched image if item doesn't already have one from backend
            if (pid && !it.image && productImages.value[String(pid)]) {
              it.image = productImages.value[String(pid)]
            }
            // Final fallback to placeholder
            if (!it.image) {
            it.image = placeholderImage
            }
          }
        }
      }
    } catch (e) { 
      console.warn('Error preloading product images:', e)
      // Ensure all items have at least placeholder image
      for (const o of orders.value || []) {
        for (const it of (o.items || [])) {
          if (!it.image) {
            it.image = placeholderImage
          }
        }
      }
    }

    if (expandedOrderId.value && !orders.value.some((o) => o.id === expandedOrderId.value)) {
      expandedOrderId.value = null
    }
  } catch (err) {
    orders.value = []
    error.value = err instanceof Error ? err.message : 'Unable to load orders.'
  } finally {
    loading.value = false
  }
}

onMounted(loadOrders)

watch(
  () => auth.token,
  () => {
    loadOrders()
  },
  { immediate: false },
)

const format = (v) => Number(v).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const orderTotal = (items) => items.reduce((s, i) => s + (i.price * (i.qty || 1)), 0)
const formatDate = (dateStr) => {
  if (!dateStr) return 'N/A'
  try {
    const date = new Date(dateStr)
    // Format in IST timezone (Asia/Kolkata)
    return date.toLocaleDateString('en-IN', { 
      year: 'numeric', 
      month: 'short', 
      day: 'numeric',
      timeZone: 'Asia/Kolkata'
    })
  } catch {
    return dateStr
  }
}

const formatFullDate = (dateStr) => {
  if (!dateStr) return 'Not scheduled'
  try {
    const date = new Date(dateStr)
    // Format in IST timezone (Asia/Kolkata)
    return date.toLocaleDateString('en-IN', {
      weekday: 'short',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      timeZone: 'Asia/Kolkata'
    })
  } catch {
    return dateStr
  }
}

// Helper to get current time in IST
// Since backend sends ISO strings with IST timezone (e.g., "2025-11-30T16:59:23+05:30"),
// we need to compare UTC timestamps. The backend delivery_date is in IST, so we parse it
// and compare with current UTC time (which represents the same moment).
const getISTNow = () => {
  // Get current UTC time - JavaScript Date objects are always in UTC internally
  // When backend sends "2025-11-30T16:59:23+05:30", JavaScript parses it correctly
  // and getTime() gives UTC milliseconds. So we just need current UTC time.
  return new Date()
}

const deliveryMessage = (deliveryDate, status) => {
  if (!deliveryDate) return ''
  const normalized = (status || '').toLowerCase()
  
  // Don't show delivery message for cancelled or returned orders
  if (normalized === 'cancelled' || normalized === 'returned' || normalized === 'refunded') {
    return ''
  }
  
  // Get current UTC time (JavaScript Date is always UTC internally)
  const now = getISTNow()
  
  // Parse delivery date (backend sends IST timezone in ISO format like "2025-11-30T16:59:23+05:30")
  // JavaScript will parse this correctly and getTime() gives UTC milliseconds
  const eta = new Date(deliveryDate)
  
  // Calculate difference in milliseconds (both are UTC timestamps)
  const diffMs = eta.getTime() - now.getTime()
  const diffMinutes = Math.ceil(diffMs / (1000 * 60))

  if (normalized === 'delivered') return 'Delivered'
  if (diffMinutes <= 0) return 'Delivered'
  if (diffMinutes === 1) return 'Arriving in 1 minute'
  if (diffMinutes < 60) return `Arriving in ${diffMinutes} minutes`
  const diffHours = Math.floor(diffMinutes / 60)
  if (diffHours === 1) return 'Arriving in 1 hour'
  return `Arriving in ${diffHours} hours`
}

const daysSinceDelivery = (order) => {
  if (!order.deliveryDate) return Infinity
  const now = getISTNow()
  const delivered = new Date(order.deliveryDate)
  return Math.floor((now.getTime() - delivered.getTime()) / (1000 * 60 * 60 * 24))
}

const toggleOrder = (orderId) => {
  if (expandedOrderId.value === orderId) {
    expandedOrderId.value = null
    actionError.value = ''
    actionSuccess.value = ''
  } else {
    expandedOrderId.value = orderId
    actionError.value = ''
    actionSuccess.value = ''
  }
}

const hasCancelableItems = (order) =>
  order.items.some((item) => canCancelItem(item, order))

const hasReturnableItems = (order) =>
  order.items.some((item) => canReturnItem(item, order))

const canCancelOrder = (order) => {
  if (!order) return false
  const status = (order.statusRaw || '').toLowerCase()
  // Can't cancel if already cancelled
  if (status === 'cancelled') return false
  // Can't cancel if order is delivered (must use return instead)
  const isDelivered = order.deliveryDate && new Date(order.deliveryDate) <= getISTNow()
  if (isDelivered) return false
  // Can't cancel if order has return requests
  if (['return requested', 'return pending', 'returned', 'refunded'].includes(status)) return false
  return hasCancelableItems(order)
}

const canReturnOrder = (order) => {
  if (!order) return false
  const status = (order.statusRaw || '').toLowerCase()
  // Returns are ONLY allowed for delivered orders
  const isDelivered = order.deliveryDate && new Date(order.deliveryDate) <= getISTNow()
  if (!isDelivered) return false
  // Can't return if order is already cancelled
  if (status === 'cancelled') return false
  // Check return window (7 days)
  if (daysSinceDelivery(order) > 7) return false
  return hasReturnableItems(order)
}

const canCancelItem = (item, order) => {
  if (!item || !order) return false
  const status = (order.statusRaw || '').toLowerCase()
  // Can't cancel if order is already cancelled
  if (status === 'cancelled') return false
  // Can't cancel if order is delivered (must use return instead)
  const isDelivered = order.deliveryDate && new Date(order.deliveryDate) <= getISTNow()
  if (isDelivered) return false
  // Can't cancel if order has return requests
  if (['return requested', 'return pending', 'returned', 'refunded'].includes(status)) return false
  // Can't cancel if item is already cancelled, returned, or return_pending
  return !['cancelled', 'returned', 'return_pending'].includes(item.status)
}

const canReturnItem = (item, order) => {
  if (!item || !order) return false
  const status = (order.statusRaw || '').toLowerCase()
  // Can't return if order is cancelled
  if (status === 'cancelled') return false
  // Returns are ONLY allowed for delivered orders
  const isDelivered = order.deliveryDate && new Date(order.deliveryDate) <= getISTNow()
  if (!isDelivered) return false
  // Can't return if item is already cancelled, returned, or return_pending
  if (['cancelled', 'returned', 'return_pending'].includes(item.status)) return false
  // Check return window (7 days)
  if (daysSinceDelivery(order) > 7) return false
  return true
}

const isActionLoading = (key) => actionLoading.value === key
const orderActionKey = (order, action) => `order-${order.rawId}-${action}`
const itemActionKey = (order, item, action) => `order-${order.rawId}-item-${item.lineId}-${action}`

const performAction = async (key, url, method = 'POST', body = {}) => {
  actionLoading.value = key
  actionError.value = ''
  actionSuccess.value = ''
  try {
    const response = await fetch(url, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: Object.keys(body).length ? JSON.stringify(body) : undefined,
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to process request.')
    }
    actionSuccess.value = payload.message || 'Request submitted.'
    await loadOrders()
  } catch (err) {
    actionError.value = err instanceof Error ? err.message : 'Unable to process request.'
  } finally {
    actionLoading.value = ''
  }
}

const cancelOrder = (order) => {
  if (!order) return
  performAction(
    orderActionKey(order, 'cancel'),
    `${API_BASE}/api/orders/${order.rawId}/cancel`,
    'PUT',
    { reason: 'Customer cancelled order' },
  )
}

const returnOrder = (order) => {
  if (!order) return
  performAction(
    orderActionKey(order, 'return'),
    `${API_BASE}/api/orders/${order.rawId}/return`,
    'POST',
    { reason: 'Customer return request' },
  )
}

const cancelItem = (order, item) => {
  if (!order || !item?.lineId) return
  performAction(
    itemActionKey(order, item, 'cancel'),
    `${API_BASE}/api/orders/${order.rawId}/items/${item.lineId}/cancel`,
    'POST',
    { reason: `Cancelled ${item.name}` },
  )
}

const returnItem = (order, item) => {
  if (!order || !item?.lineId) return
  performAction(
    itemActionKey(order, item, 'return'),
    `${API_BASE}/api/orders/${order.rawId}/items/${item.lineId}/return`,
    'POST',
    { reason: `Return requested for ${item.name}` },
  )
}
</script>

<style scoped>
.orders-inner{
  max-width:1200px;
  margin:20px auto;
  display:grid;
  grid-template-columns:1fr 320px;
  gap:20px;
  padding:12px;
}
.orders-main h2{
  margin:0 0 6px;
}
.muted{
  color:#556;
}
.orders-list{
  display:flex;
  flex-direction:column;
  gap:16px;
  margin-top:12px;
}
.order-card{
  background:linear-gradient(180deg,#fff,#f7fbff);
  padding:18px;
  border-radius:16px;
  box-shadow:0 16px 40px rgba(8,18,36,0.08);
  border:1px solid rgba(15,23,42,0.05);
  cursor:pointer;
  transition:box-shadow .2s ease,border-color .2s ease,transform .2s ease;
  outline:none;
}
.order-card:hover{
  box-shadow:0 20px 48px rgba(8,18,36,0.12);
  border-color:rgba(37,99,235,0.2);
  transform:translateY(-2px);
}
.order-card:focus-visible{
  border-color:#2563eb;
  box-shadow:0 0 0 3px rgba(37,99,235,0.18);
}
.order-card.expanded{
  border-color:rgba(16,185,129,0.35);
}
.order-head{
  display:flex;
  justify-content:space-between;
  align-items:center;
  gap:12px;
}
.order-id-block{
  flex:1;
}
.order-id{
  font-weight:800;
}
.order-date{
  color:#667;
  font-size:0.9rem;
}
.order-status{
  font-weight:800;
  padding:8px 12px;
  border-radius:999px;
  background:linear-gradient(90deg,#eef6ff,#f7fbff);
  color:#0b4b66;
  text-transform:capitalize;
}
.order-status[data-status="pending"]{
  background:linear-gradient(90deg,#fff4c4,#fff9e0);
  color:#8c6d00;
}
.order-status[data-status="cancelled"]{
  background:linear-gradient(90deg,#ffe0e0,#fff0f0);
  color:#c0392b;
}
.order-status[data-status="delivered"]{
  background:linear-gradient(90deg,#d1ffe0,#e8faf0);
  color:#0b6b2a;
}
.order-status[data-status="partially delivered"]{
  background:linear-gradient(90deg,#dbeafe,#e0e7ff);
  color:#1e40af;
}
.order-status[data-status="out for delivery"]{
  background:linear-gradient(90deg,#c7d2fe,#dbeafe);
  color:#3730a3;
}
.order-chevron{
  width:32px;
  height:32px;
  border-radius:999px;
  border:1px solid rgba(15,23,42,0.1);
  position:relative;
  flex-shrink:0;
}
.order-chevron::after{
  content:'';
  position:absolute;
  top:50%;
  left:50%;
  width:10px;
  height:10px;
  border-bottom:2px solid #0f172a;
  border-right:2px solid #0f172a;
  transform:translate(-50%,-60%) rotate(45deg);
  transition:transform .2s ease;
}
.order-chevron.open::after{
  transform:translate(-50%,-40%) rotate(-135deg);
}
.order-body{
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:24px;
  margin-top:16px;
  align-items:flex-start;
}
.order-meta{
  text-align:right;
  display:flex;
  flex-direction:column;
  align-items:flex-end;
}
.order-meta .label,
.delivery-info .label,
.order-status-info .label{
  font-size:0.75rem;
  text-transform:uppercase;
  letter-spacing:0.08em;
  color:#64748b;
  margin-bottom:6px;
  font-weight:600;
}
.order-meta .total{
  font-weight:800;
  font-size:1.5rem;
  color:#059669;
  margin-bottom:6px;
  line-height:1.2;
}
.order-meta .breakdown{
  margin-top:4px;
  font-size:0.85rem;
  color:#64748b;
  display:flex;
  flex-direction:column;
  gap:3px;
  align-items:flex-end;
}
.delivery-info,
.order-status-info{
  display:flex;
  flex-direction:column;
  gap:6px;
}
.delivery-info strong,
.order-status-info strong{
  font-size:1.1rem;
  color:#0f172a;
  font-weight:700;
  line-height:1.3;
}
.delivery-info .delivery-status{
  color:#2563eb;
  font-weight:600;
  font-size:0.9rem;
}
.order-status-info .status-text{
  text-transform:capitalize;
}
.order-status-info .status-text.cancelled{
  color:#c0392b;
}
.order-status-info .status-text.returned{
  color:#0d9488;
}
.order-status-info .status-text.refunded{
  color:#059669;
}
.order-status-info .status-text.delivered{
  color:#059669;
}
.order-status-info .status-text.partially-delivered{
  color:#2563eb;
}
.order-status-info .refund-info{
  color:#059669;
  font-weight:600;
  font-size:0.9rem;
  margin-top:2px;
}
.order-status-info .status-note{
  color:#64748b;
  font-size:0.85rem;
  margin-top:2px;
}
.order-detail-panel{
  margin-top:16px;
  padding-top:16px;
  border-top:1px solid rgba(0,0,0,0.08);
  cursor:default;
  background:linear-gradient(180deg,transparent,rgba(247,250,252,0.5));
  border-radius:0 0 12px 12px;
  padding-bottom:4px;
}
.payment-info{
  font-size:0.9rem;
  margin-bottom:8px;
}
.refund-summary{
  font-size:0.9rem;
  margin-bottom:12px;
  color:#0f172a;
}
.refund-summary strong{
  color:#0d9488;
}
.order-items{
  list-style:none;
  padding:0;
  margin:0;
  display:flex;
  flex-direction:column;
  gap:16px;
  margin-top:16px;
}
.order-item-row{
  display:flex;
  justify-content:space-between;
  align-items:center;
  gap:20px;
  background:#ffffff;
  padding:18px 20px;
  border-radius:12px;
  border:1px solid rgba(0,0,0,0.08);
  box-shadow:0 2px 8px rgba(0,0,0,0.04);
  transition:box-shadow 0.2s ease, transform 0.2s ease;
}
.order-item-row:hover{
  box-shadow:0 4px 12px rgba(0,0,0,0.08);
  transform:translateY(-1px);
}
.item-image{
  width:90px;
  height:90px;
  object-fit:contain;
  border-radius:8px;
  background:#f8f9fa;
  border:1px solid rgba(0,0,0,0.06);
  padding:6px;
  flex-shrink:0;
  box-shadow:0 1px 3px rgba(0,0,0,0.05);
}
.item-info{
  flex:1;
  min-width:0;
  display:flex;
  flex-direction:column;
  gap:8px;
  padding-right:12px;
}
.item-name{
  font-weight:700;
  font-size:1.05rem;
  color:#0f172a;
  line-height:1.5;
  margin:0;
}
.item-line,
.item-status,
.item-price{
  font-size:0.9rem;
  color:#475569;
  line-height:1.5;
  margin:0;
}
.item-status{
  margin-top:2px;
}
.item-status strong{
  color:#0f172a;
  font-weight:600;
}
.item-price{
  font-weight:600;
  color:#059669;
  font-size:0.95rem;
  margin-top:4px;
}
.item-refund{
  margin-top:8px;
  font-size:0.85rem;
  color:#0f172a;
}
.item-refund strong{
  color:#047857;
}
.item-actions{
  display:flex;
  flex-direction:column;
  gap:8px;
  flex-shrink:0;
  align-items:flex-end;
  min-width:120px;
}
.btn.ghost{
  background:#fff;
  border:1px solid rgba(9,25,44,0.2);
}
.btn.secondary{
  background:linear-gradient(90deg,#a0c4ff,#c7d2fe);
  color:#042033;
}
.btn.danger{
  background:linear-gradient(90deg,#ff9a9e,#f94d6a);
  color:#fff;
}
.order-actions{
  display:flex;
  gap:10px;
  flex-wrap:wrap;
  margin-top:12px;
}
.note{
  margin-top:6px;
}
.action-error{
  color:#b91c1c;
  margin-top:6px;
}
.action-success{
  color:#0d9488;
  margin-top:6px;
}
.order-expand-enter-active,
.order-expand-leave-active{
  transition:all .2s ease;
}
.order-expand-enter-from,
.order-expand-leave-to{
  opacity:0;
  transform:translateY(-4px);
}
.btn{
  background:linear-gradient(90deg,#6cc1ff,#6ef1c6);
  border:none;
  padding:8px 12px;
  border-radius:8px;
  color:#042033;
  font-weight:700;
  cursor:pointer;
}
.btn.small{
  padding:8px 10px;
  font-size:0.9rem;
}
.help-card{
  background:linear-gradient(180deg,#fff,#fbfdff);
  padding:14px;
  border-radius:12px;
  box-shadow:0 12px 30px rgba(8,18,36,0.06);
}
.orders-side{
  align-self:start;
  padding-top:80px;
}
.empty.error{
  color:#b91c1c;
}
@media (max-width:900px){
  .orders-inner{grid-template-columns:1fr;padding:12px;}
  .orders-side{order:2;padding-top:0;}
  .order-body{
    grid-template-columns:1fr;
    gap:20px;
  }
  .order-meta{
    text-align:left;
    align-items:flex-start;
  }
  .order-meta .breakdown{
    align-items:flex-start;
  }
  .order-item-row{
    flex-direction:row;
    flex-wrap:wrap;
    gap:16px;
    padding:16px;
  }
  .item-image{
    width:80px;
    height:80px;
    order:1;
  }
  .item-info{
    flex:1;
    min-width:200px;
    order:2;
    padding-right:0;
  }
  .item-actions{
    width:100%;
    flex-direction:row;
    justify-content:flex-end;
    order:3;
    margin-top:8px;
    min-width:auto;
  }
}
@media (max-width:600px){
  .order-item-row{
    padding:14px;
    gap:12px;
  }
  .item-image{
    width:70px;
    height:70px;
  }
  .item-info{
    min-width:0;
  }
  .item-actions{
    flex-direction:column;
    width:100%;
  }
  .item-actions .btn{
    width:100%;
  }
}
</style>
