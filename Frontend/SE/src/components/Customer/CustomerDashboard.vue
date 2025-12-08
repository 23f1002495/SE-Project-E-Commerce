<template>
  <div class="dashboard-page">
    <CustomerNavbar />

    <div class="page-inner">
      <section class="products">
        <div v-if="!isLoggedIn" class="login-prompt" style="padding:28px; text-align:center;">
          <h3 style="margin:0 0 8px">Please sign in to view products</h3>
          <p style="margin:0 0 12px; color:#666">Products are only visible to signed-in customers.</p>
          <router-link class="nav-btn" :to="{ name: 'login' }">Sign in</router-link>
        </div>

        <div v-else>
          <div v-if="loading" class="status">Loading products…</div>
          <div v-else-if="error" class="status error">{{ error }}</div>
          <div v-if="addToCartMessage && !loading" class="status success">{{ addToCartMessage }}</div>
          <div v-if="!loading && !error">
          <div class="product-list">
            <div v-for="(item, index) in displayedProducts" :key="item.id ?? index" class="product-item"
              :style="{ animationDelay: (index * 90) + 'ms' }">
              <ProductCard :product="item" :productIndex="index" @add-to-cart="handleAddToCart" @buy="handleBuyNow" />
            </div>
          </div>
          <p v-if="Array.isArray(displayedProducts) && displayedProducts.length === 0"
            style="margin-top:18px; color:#666; font-weight:700">No products found for this category.</p>
          </div>
        </div>
      </section>
    </div>
  </div>

<!-- Address modal and Payment modal -->
<transition name="fade">
  <div v-if="showAddressModal" class="payment-modal" tabindex="-1">
    <div class="modal-backdrop" @click="showAddressModal = false"></div>
    <div class="modal-card">
      <button class="close-btn" @click="showAddressModal = false" aria-label="Close">×</button>
      <h3>Enter delivery address</h3>
      <div class="order-preview address-form">
        <input v-model="addressForm.name" placeholder="Full name" class="form-input" />
        <input v-model="addressForm.line1" placeholder="Address line 1" class="form-input" />
        <input v-model="addressForm.city" placeholder="City" class="form-input" />
        <div class="form-row">
          <input v-model="addressForm.state" placeholder="State" class="form-input" />
          <input v-model="addressForm.zip" placeholder="ZIP" class="form-input" />
        </div>
      </div>
      <div class="modal-actions">
        <button class="secondary" @click="showAddressModal = false">Cancel</button>
        <button class="primary" @click="submitAddressAndPay">Continue to Pay</button>
      </div>
    </div>
  </div>
</transition>

<transition name="fade">
  <div v-if="showPaymentModal" class="payment-modal" tabindex="-1">
    <div class="modal-backdrop" @click="closePaymentModal"></div>
    <div class="modal-card">
      <button class="close-btn" @click="closePaymentModal" aria-label="Close payment window">×</button>
      <h3>Confirm &amp; Pay</h3>

      <div class="order-preview">
        <div class="preview-row">
          <span>Total payable</span>
          <strong>₹{{ selectedProduct?.priceNew ?? selectedProduct?.price ?? '0.00' }}</strong>
        </div>
        <div class="preview-row">
          <span>Shipping to</span>
          <p>{{ [addressForm.name, addressForm.line1, addressForm.city, addressForm.state, addressForm.zip].filter(Boolean).join(', ') }}</p>
        </div>
        <ul class="preview-items">
          <li :key="`preview-${selectedProduct?.id || 'single'}`">
            <span>{{ selectedProduct?.name || 'Product' }}</span>
            <span>x1</span>
          </li>
        </ul>
      </div>

      <div class="payment-options">
        <label class="option">
          <input type="radio" value="upi" v-model="paymentMethod" />
          <div>
            <strong>UPI</strong>
            <small>Pay via BHIM, PhonePe, Google Pay etc.</small>
          </div>
        </label>
        <div v-if="paymentMethod==='upi'" class="option-body">
          <input
            v-model="paymentDetails.upiId"
            placeholder="Enter UPI ID (e.g. name@bank)"
          />
        </div>

        <label class="option">
          <input type="radio" value="netbanking" v-model="paymentMethod" />
          <div>
            <strong>Net Banking</strong>
            <small>Pay using your bank account</small>
          </div>
        </label>
        <div v-if="paymentMethod==='netbanking'" class="option-body">
          <select v-model="paymentDetails.bank">
            <option v-for="bank in banks" :key="bank" :value="bank">{{ bank }}</option>
          </select>
          <input
            v-model="paymentDetails.accountNumber"
            placeholder="Account / reference number"
          />
        </div>
      </div>

      <div v-if="paymentError" class="payment-error">{{ paymentError }}</div>

      <div class="modal-actions">
        <button class="secondary" @click="closePaymentModal" :disabled="paymentLoading">Cancel</button>
        <button class="primary" @click="confirmPayment" :disabled="paymentLoading">
          {{ paymentLoading ? 'Processing...' : 'Pay & Place Order' }}
        </button>
      </div>
    </div>
  </div>
</transition>

</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import CustomerNavbar from '../NavBars/CustomerNavbar.vue'
import ProductCard from '../shared/ProductCard.vue'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:5050'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const products = ref([])
const loading = ref(false)
const error = ref('')
const addToCartMessage = ref('')

const isLoggedIn = computed(() => !!auth.isAuthenticated)

// Category keyword mapping for intelligent filtering based on product names
const categoryKeywords = {
  'laptops': ['laptop', 'notebook', 'macbook', 'thinkpad', 'dell', 'hp', 'lenovo', 'asus', 'acer', 'msi', 'gaming laptop', 'ultrabook', 'chromebook'],
  'mobiles': ['mobile', 'phone', 'smartphone', 'iphone', 'android', 'samsung', 'xiaomi', 'oneplus', 'oppo', 'vivo', 'realme', 'nokia', 'redmi', 'poco'],
  'headphones': ['headphone', 'earphone', 'earbud', 'airpod', 'headset', 'earpiece', 'wireless', 'bluetooth', 'sony', 'jbl', 'bose', 'sennheiser', 'audio', 'sound']
}

/**
 * Check if a product matches a category based on keywords in name, description, or specs
 */
function matchesCategory(product, categorySlug) {
  if (!categorySlug || !product) return false
  
  const slug = categorySlug.toLowerCase()
  const keywords = categoryKeywords[slug] || [slug] // Fallback to slug itself if no keywords defined
  
  // Get all searchable text from product
  const searchableText = [
    product.name || '',
    product.specs || '',
    product.description || '',
    product.category || ''
  ].join(' ').toLowerCase()
  
  // Check exact category match first
  const productCategory = (product.category || '').toLowerCase()
  if (productCategory === slug) return true
  
  // Check if any keyword appears in the searchable text
  for (const keyword of keywords) {
    if (searchableText.includes(keyword.toLowerCase())) {
      return true
    }
  }
  
  // Also check if slug itself appears (for backward compatibility)
  if (searchableText.includes(slug)) {
    return true
  }
  
  return false
}

const displayedProducts = computed(() => {
  const slug = (route?.params?.slug ? String(route.params.slug) : '').toLowerCase()
  const list = Array.isArray(products.value) ? products.value : []
  if (!slug) return list
  
  // Use intelligent category matching
  return list.filter((p) => matchesCategory(p, slug))
})

function mapProduct(record) {
  const price = Number(record.price ?? record.priceNew ?? 0)
  return {
    id: record.product_id ?? record.id ?? crypto.randomUUID(),
    name: record.product_name ?? record.name ?? 'Product',
    specs: record.product_desc ?? record.specs ?? 'Specifications will appear here.',
    image: record.image || record.images || new URL('../../assets/1.1.png', import.meta.url).href,
    category: record.category ?? record.stock_status ?? 'general',
    priceNew: price,
    qty: record.qty ?? 0,
    stock_status: record.stock_status ?? '',
  }
}

async function fetchProducts() {
  if (!isLoggedIn.value) {
    products.value = []
    error.value = ''
    return
  }

  loading.value = true
  error.value = ''
  try {
    const search = route?.query?.search ? String(route.query.search) : ''
    const qs = search ? `?search=${encodeURIComponent(search)}` : ''
    const response = await fetch(`${API_BASE}/api/products${qs}`)
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load products')
    }
    const payload = await response.json()
    products.value = Array.isArray(payload) ? payload.map(mapProduct) : []
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unable to load products'
    products.value = []
  } finally {
    loading.value = false
  }
}

onMounted(fetchProducts)

watch(
  () => [route.fullPath, auth.token],
  () => {
    fetchProducts()
  },
  { immediate: false },
)

async function handleAddToCart(product) {
  if (!auth.isAuthenticated) {
    error.value = 'Please sign in to add items to cart'
    return
  }
  
  try {
    const response = await fetch(`${API_BASE}/api/customer/cart`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader
      },
      body: JSON.stringify({ product_id: product.id, qty: 1 })
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to add to cart')
    }
    addToCartMessage.value = 'Product added to cart!'
    setTimeout(() => { addToCartMessage.value = '' }, 3000)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Failed to add to cart'
    setTimeout(() => { error.value = '' }, 3000)
  }
}

// --- Buy now flow: show address modal if needed, then payment modal ---
const showAddressModal = ref(false)
const showPaymentModal = ref(false)
const selectedProduct = ref(null)
const paymentMethod = ref('upi')
const paymentDetails = ref({ upiId: '', accountNumber: '', bank: 'HDFC Bank' })
const addressForm = ref({ name: '', line1: '', city: '', state: '', zip: '' })
const paymentLoading = ref(false)
const paymentError = ref('')
const banks = ['HDFC Bank', 'ICICI Bank', 'State Bank of India', 'Axis Bank', 'Kotak Mahindra Bank']

function _openPaymentForProduct(product, shippingAddress) {
  selectedProduct.value = product
  // prefill address from auth user if available
  if (shippingAddress) {
    const parts = shippingAddress.split(',').map(s => s.trim())
    addressForm.value.name = auth.user?.fullname || parts[0] || ''
    addressForm.value.line1 = parts[1] || parts[0] || ''
    addressForm.value.city = parts[2] || ''
    addressForm.value.state = parts[3] || ''
    addressForm.value.zip = parts[4] || ''
  } else {
    addressForm.value.name = auth.user?.fullname || ''
    addressForm.value.line1 = auth.user?.address || ''
    addressForm.value.city = ''
    addressForm.value.state = ''
    addressForm.value.zip = ''
  }
  showPaymentModal.value = true
}

async function handleBuyNow(product) {
  error.value = ''
  if (!auth.isAuthenticated) {
    error.value = 'Please sign in to purchase'
    return
  }
  if (!product || !product.id) {
    error.value = 'Product information not available'
    return
  }

  // If user has a shipping address on profile, open payment directly
  const userAddress = auth.user?.address || ''
  if (!userAddress) {
    selectedProduct.value = product
    // show address modal to collect shipping address
    showAddressModal.value = true
    return
  }

  _openPaymentForProduct(product, userAddress)
}

async function submitAddressAndPay() {
  // validate minimal address
  const addr = addressForm.value
  if (!addr.name || !addr.line1) {
    error.value = 'Please provide name and address line 1'
    return
  }
  showAddressModal.value = false
  // open payment modal
  showPaymentModal.value = true
}

async function confirmPayment() {
  if (!selectedProduct.value) return
  // validate payment fields
  paymentError.value = ''
  if (paymentMethod.value === 'upi' && !(paymentDetails.value.upiId || '').trim()) {
    paymentError.value = 'Enter a valid UPI ID'
    return
  }
  if (paymentMethod.value === 'netbanking' && !(paymentDetails.value.accountNumber || '').trim()) {
    paymentError.value = 'Enter your account number / reference'
    return
  }

  showPaymentModal.value = false
  paymentLoading.value = true
  loading.value = true
  try {
    const shippingAddress = [addressForm.value.name, addressForm.value.line1, addressForm.value.city, addressForm.value.state, addressForm.value.zip].filter(Boolean).join(', ')
    const response = await fetch(`${API_BASE}/api/orders`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader
      },
      body: JSON.stringify({
        items: [{ product_id: selectedProduct.value.id, qty: 1 }],
        shipping_address: shippingAddress
      })
    })
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(payload.message || 'Unable to place order')
    }
    addToCartMessage.value = 'Order placed successfully! Redirecting...'
    setTimeout(() => {
      addToCartMessage.value = ''
      router.push({ name: 'customer-orders' })
    }, 1200)
  } catch (err) {
    paymentError.value = err instanceof Error ? err.message : 'Failed to place order'
    setTimeout(() => { paymentError.value = '' }, 3000)
  } finally {
    paymentLoading.value = false
    loading.value = false
    selectedProduct.value = null
  }
}

function closePaymentModal() {
  if (paymentLoading.value) return
  showPaymentModal.value = false
  paymentMethod.value = 'upi'
  paymentDetails.value = { upiId: '', accountNumber: '', bank: 'HDFC Bank' }
  paymentError.value = ''
}
</script>

<style scoped>
.dashboard-page {
  position: relative;
  min-height: 100vh;
  font-family: Arial, sans-serif;
}

.page-inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 48px 20px 84px;
  box-sizing: border-box;
  position: relative;
  z-index: 2;
}

.products {
  margin-top: 12px;
}

.product-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 24px;
  justify-items: stretch;
  align-items: stretch;
  margin-top: 32px;
  width: 100%;
}

.product-item {
  width: 100%;
  display: flex;
  align-items: stretch;
  animation: popIn .48s cubic-bezier(.22, .9, .3, 1) both;
  min-height: 520px;
}

.status {
  margin-top: 24px;
  font-weight: 600;
  text-align: center;
  color: #374151;
}

::v-deep(.price, .price-old, .line-total){
  font-weight:800;
  color:#0b6f4a;
}

.status.error {
  color: #b91c1c;
}

.status.success {
  color: #059669;
  background: #d1fae5;
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 12px;
}

@keyframes popIn {
  0% {
    transform: translateY(10px) scale(.98);
    opacity: 0;
  }

  60% {
    transform: translateY(-6px) scale(1.02);
    opacity: 1;
  }

  100% {
    transform: translateY(0) scale(1);
    opacity: 1;
  }
}

/* Minimal modal styles reused from CartView for consistency */
.payment-modal{
  position:fixed;
  inset:0;
  display:flex;
  align-items:center;
  justify-content:center;
  z-index:2000;
}
.modal-backdrop{ position:absolute; inset:0; background:rgba(7,17,33,0.55); }
.modal-card{
  position:relative;
  width:min(520px,92vw);
  background:#fff;
  border-radius:18px;
  padding:26px 28px;
  box-shadow:0 25px 60px rgba(4,16,34,0.25);
  z-index:2010;
  max-height:90vh;
  overflow-y:auto;
  overflow-x:hidden;
  box-sizing:border-box;
  display:flex;
  flex-direction:column;
  align-items:stretch;
  gap:16px;
  margin:auto;
}
.close-btn{ 
  position:absolute; 
  top:12px; 
  right:12px; 
  border:none; 
  background:transparent; 
  font-size:1.5rem; 
  cursor:pointer;
  line-height:1;
  width:32px;
  height:32px;
  display:flex;
  align-items:center;
  justify-content:center;
  border-radius:50%;
  transition:background-color 0.2s ease;
}
.close-btn:hover{
  background:rgba(0,0,0,0.05);
}
.modal-card h3{
  margin:0 0 8px 0;
  font-size:1.4rem;
  font-weight:700;
  color:#0f172a;
  text-align:left;
}
.modal-card input:not(.form-input){ 
  width:100%; 
  padding:10px 12px; 
  margin:0;
  border-radius:8px; 
  border:1px solid rgba(12,24,44,0.12);
  font-size:0.95rem;
  box-sizing:border-box;
  transition:border-color 0.2s ease;
}
.modal-card input:not(.form-input):focus{
  outline:none;
  border-color:#7c3aed;
  box-shadow:0 0 0 3px rgba(124,58,237,0.1);
}
.modal-card .secondary{ 
  background:#edf1f7; 
  color:#1f2a37; 
  padding:10px 18px; 
  border-radius:8px; 
  border:none;
  font-weight:600;
  cursor:pointer;
  transition:background-color 0.2s ease;
}
.modal-card .secondary:hover:not(:disabled){
  background:#d1d9e6;
}
.modal-card .primary{ 
  background:linear-gradient(90deg,#ff7a18,#ffb347); 
  color:#fff; 
  padding:10px 22px; 
  border-radius:8px; 
  border:none;
  font-weight:700;
  cursor:pointer;
  transition:opacity 0.2s ease, transform 0.2s ease;
}
.modal-card .primary:hover:not(:disabled){
  opacity:0.9;
  transform:translateY(-1px);
}
.modal-card .primary:disabled,
.modal-card .secondary:disabled{
  opacity:0.6;
  cursor:not-allowed;
}

.modal-actions{ 
  display:flex; 
  justify-content:flex-end; 
  align-items:center;
  gap:12px; 
  margin-top:8px;
  padding-top:16px;
  border-top:1px solid rgba(0,0,0,0.08);
}
.modal-actions button{ 
  display:inline-block;
  flex-shrink:0;
}

.fade-enter-active,.fade-leave-active{ transition:opacity 0.18s ease; }
.fade-enter-from,.fade-leave-to{ opacity:0 }

/* CartView payment modal styles copied to ensure identical look */
.order-preview{ 
  background:#f9fbff; 
  border-radius:14px; 
  padding:18px 20px; 
  margin:0;
  box-sizing:border-box;
  width:100%;
  display:flex;
  flex-direction:column;
  gap:0;
}
.order-preview .preview-row{ 
  display:flex; 
  justify-content:space-between; 
  align-items:flex-start; 
  gap:16px; 
  margin-bottom:14px; 
  font-size:0.95rem;
  width:100%;
  box-sizing:border-box;
  min-height:24px;
}
.order-preview .preview-row:last-of-type{
  margin-bottom:0;
}
.order-preview .preview-row > span:first-child{ 
  color:#374151; 
  font-weight:600;
  flex-shrink:0;
  min-width:100px;
  text-align:left;
}
.order-preview .preview-row strong{ 
  color:#0b6f4a; 
  font-size:1.05rem;
  font-weight:700;
  text-align:right;
  flex-shrink:0;
}
.order-preview .preview-row p{ 
  margin:0; 
  color:#4b5563; 
  max-width:none;
  flex:1;
  text-align:right;
  word-break:break-word;
  line-height:1.4;
  min-width:0;
}
.preview-items{ 
  list-style:none; 
  padding:14px 0 0; 
  margin:14px 0 0 0; 
  border-top:1px solid rgba(0,0,0,0.08);
  width:100%;
  box-sizing:border-box;
}
.preview-items li{ 
  display:flex; 
  justify-content:space-between; 
  align-items:center;
  font-size:0.9rem; 
  padding:8px 0;
  width:100%;
  box-sizing:border-box;
  gap:12px;
}
.preview-items li span:first-child{
  flex:1;
  text-align:left;
  color:#1f2937;
  font-weight:500;
  min-width:0;
  word-break:break-word;
}
.preview-items li span:last-child{
  flex-shrink:0;
  color:#6b7280;
  font-weight:500;
}
.payment-options{ 
  width:100%;
  box-sizing:border-box;
  margin:0;
  padding:0;
}
.payment-options .option{ 
  display:flex; 
  gap:12px; 
  align-items:flex-start; 
  padding:16px 0; 
  border-bottom:1px solid rgba(0,0,0,0.08); 
  cursor:pointer;
  width:100%;
  box-sizing:border-box;
  margin:0;
}
.payment-options .option:last-child{
  border-bottom:none;
  padding-bottom:0;
}
.payment-options input[type="radio"]{ 
  margin-top:2px;
  flex-shrink:0;
  cursor:pointer;
  width:18px;
  height:18px;
  accent-color:#7c3aed;
}
.payment-options .option > div{
  flex:1;
  display:flex;
  flex-direction:column;
  gap:4px;
  min-width:0;
}
.payment-options strong{ 
  display:block;
  font-size:1rem;
  color:#0f172a;
  font-weight:600;
  line-height:1.3;
}
.payment-options small{
  font-size:0.85rem;
  color:#6b7280;
  line-height:1.4;
}
.option-body{ 
  padding:12px 0 16px 30px; 
  display:flex; 
  flex-direction:column; 
  gap:12px;
  width:100%;
  box-sizing:border-box;
  margin:0;
}
.option-body input, .option-body select{ 
  padding:10px 12px; 
  border-radius:10px; 
  border:1px solid rgba(0,0,0,0.12);
  width:100%;
  box-sizing:border-box;
  font-size:0.95rem;
  background:#fff;
  transition:border-color 0.2s ease, box-shadow 0.2s ease;
  font-family:inherit;
}
.option-body input:focus,
.option-body select:focus{
  outline:none;
  border-color:#7c3aed;
  box-shadow:0 0 0 3px rgba(124,58,237,0.1);
}
.option-body select{
  cursor:pointer;
  appearance:none;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23374151' d='M6 9L1 4h10z'/%3E%3C/svg%3E");
  background-repeat:no-repeat;
  background-position:right 12px center;
  padding-right:36px;
}
.payment-error{ 
  color:#c0392b; 
  margin-top:8px; 
  font-size:0.9rem;
  padding:8px 12px;
  background:#fee2e2;
  border-radius:8px;
  border-left:3px solid #c0392b;
  width:100%;
  box-sizing:border-box;
}

/* Enhance Confirm & Pay visuals - removed duplicate styles, consolidated above */

.address-form{
  display:flex;
  flex-direction:column;
  gap:12px;
  width:100%;
  box-sizing:border-box;
}
.form-input{
  width:100%;
  padding:10px 12px;
  border-radius:8px;
  border:1px solid rgba(12,24,44,0.12);
  font-size:0.95rem;
  box-sizing:border-box;
  transition:border-color 0.2s ease;
}
.form-input:focus{
  outline:none;
  border-color:#7c3aed;
  box-shadow:0 0 0 3px rgba(124,58,237,0.1);
}
.form-row{
  display:flex;
  gap:12px;
  width:100%;
  box-sizing:border-box;
}
.form-row .form-input{
  flex:1;
}

@media (max-width:900px){
  .product-list{ 
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 20px;
  }
  .product-item{ 
    width: 100%;
    max-width: 100%;
  }
  .modal-card{ width:92vw; padding:20px 24px; }
  .modal-actions{ flex-direction:column-reverse; align-items:stretch }
  .modal-actions button{ width:100% }
  .form-row{ flex-direction:column; gap:12px; }
}

@media (max-width:600px){
  .product-list{ 
    grid-template-columns: 1fr;
    gap: 20px;
  }
}
</style>