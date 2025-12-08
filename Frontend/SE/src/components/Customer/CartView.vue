<template>
  <div class="cart-page" :key="$route.fullPath">
    <CustomerNavbar />
    <main class="cart-inner">
      <section class="cart-list">
        <h2 class="title">Shopping Cart</h2>
        <template v-if="loading">
          <div class="status-message">Loading cart...</div>
        </template>
        <template v-else-if="error">
          <div class="status-message error">{{ error }}</div>
        </template>
        <template v-else-if="items.length===0">
          <div class="empty">Your cart is empty.</div>
        </template>
        <ul v-else class="items">
          <li v-for="(it, idx) in items" :key="it.id" class="cart-row">
            <div class="thumb"><img :src="getImage(it) || placeholder" alt="product" @error="onImgError"/></div>
            <div class="meta">
              <div class="name">{{ it.name }}</div>
              <div class="price">₹{{ formatPrice(it.price) }}</div>
            </div>
            <div class="qty">
              <button @click="changeQty(idx, it.qty-1)" aria-label="Decrease">−</button>
              <input type="number" v-model.number="it.qty" @change="onQtyInput(idx)" min="1" />
              <button @click="changeQty(idx, it.qty+1)" aria-label="Increase">+</button>
            </div>
            <div class="line-total">₹{{ formatPrice(it.price * it.qty) }}</div>
            <div class="actions"><button class="delete" @click="remove(idx)">Delete</button></div>
          </li>
        </ul>
      </section>

      <aside class="cart-side">
        <div class="summary">
          <h3>Order summary</h3>
          <div v-if="loading" class="status-message">Calculating...</div>
          <template v-else>
            <div class="row"><span>Items</span><span>₹{{ formatPrice(subtotal) }}</span></div>
            <div class="row"><span>Shipping</span><span>₹{{ formatPrice(shipping) }}</span></div>
            <div class="row tax"><span>Tax</span><span>₹{{ formatPrice(tax) }}</span></div>
            <div class="row total"><strong>Total</strong><strong>₹{{ formatPrice(total) }}</strong></div>
          </template>
        </div>

        <form class="address" @submit.prevent="checkout">
          <h4>Delivery address</h4>
          <input v-model="address.name" placeholder="Full name" required />
          <input v-model="address.line1" placeholder="Address line 1" required />
          <input v-model="address.city" placeholder="City" required />
          <div class="row small">
            <input v-model="address.state" placeholder="State" />
            <input v-model="address.zip" placeholder="ZIP" />
          </div>
          <button class="checkout" :disabled="items.length===0 || loading">Checkout</button>
        </form>
      </aside>
    </main>

    <transition name="fade">
      <div v-if="showPaymentModal" class="payment-modal" tabindex="-1">
        <div class="modal-backdrop" @click="closePaymentModal"></div>
        <div class="modal-card">
          <button class="close-btn" @click="closePaymentModal" aria-label="Close payment window">×</button>
          <h3>Confirm &amp; Pay</h3>

          <div class="order-preview">
            <div class="preview-row">
              <span>Total payable</span>
              <strong>₹{{ formatPrice(total) }}</strong>
            </div>
            <div class="preview-row">
              <span>Shipping to</span>
              <p>{{ buildShippingAddress() }}</p>
            </div>
            <ul class="preview-items">
              <li v-for="it in items" :key="`preview-${it.id}`">
                <span>{{ it.name }}</span>
                <span>x{{ it.qty }}</span>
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
  </div>
</template>

<script>
import CustomerNavbar from '../NavBars/CustomerNavbar.vue'
import { useAuthStore } from '../../stores/auth'
import hpImg from '../../assets/hp.jpeg'

const API_BASE = import.meta.env.VITE_API_BASE || ''

export default {
  components: { CustomerNavbar },
  data() {
    const authStore = useAuthStore()
    return {
      authStore,
      items: [],
      address: {
        name: authStore.user?.fullname || '',
        line1: authStore.user?.address || '',
        city: '',
        state: '',
        zip: ''
      },
      placeholder: hpImg,
      loading: true, // Start with loading true to show loading state immediately
      error: '',
      showPaymentModal: false,
      paymentMethod: 'upi',
      paymentDetails: {
        upiId: '',
        bank: 'HDFC Bank',
        accountNumber: ''
      },
      paymentLoading: false,
      paymentError: '',
      banks: ['HDFC Bank', 'ICICI Bank', 'State Bank of India', 'Axis Bank', 'Kotak Mahindra Bank'],
      shouldAutoCheckout: false
    }
  },
  computed: {
    subtotal() { return this.items.reduce((s,i)=>s + (i.price * (i.qty||1)), 0) },
    shipping() { return this.items.length ? 99 : 0 },
    tax() { return +(this.subtotal * 0.12).toFixed(2) },
    total() { return +(this.subtotal + this.shipping + this.tax).toFixed(2) }
  },
  beforeRouteEnter(to, from, next) {
    next(vm => {
      // Set loading state and fetch cart when entering the route
      vm.loading = true
      vm.shouldAutoCheckout = to.query.checkout === '1'
      vm.fetchCart()
    })
  },
  beforeRouteUpdate(to, from, next) {
    // Fetch cart when route updates (if already on cart page)
    if (to.name === 'cart') {
      this.loading = true
      this.fetchCart()
    }
    this.shouldAutoCheckout = to.query.checkout === '1'
    next()
  },
  created() {
    // Watch authentication state so we fetch cart when the user becomes authenticated
    try {
      this._unwatchAuth = this.$watch(
        () => this.authStore.isAuthenticated,
        (isAuth) => {
          console.debug('[CartView] auth changed ->', isAuth)
          if (isAuth) {
            this.loading = true
            this.fetchCart()
          } else {
            this.items = []
          }
        },
      )
    } catch (e) {
      console.debug('[CartView] failed to setup auth watcher', e)
    }
  },
  beforeUnmount() {
    try {
      if (typeof this._unwatchAuth === 'function') this._unwatchAuth()
    } catch (e) { /* ignore */ }
  },
  mounted() {
    // Ensure cart is fetched on mount if not already loading
    if (this.$route.name === 'cart' && !this.loading) {
      this.fetchCart()
    }
  },
  activated() {
    // Re-fetch cart when component is activated (for keep-alive)
    if (this.$route.name === 'cart') {
      this.loading = true
      this.fetchCart()
    }
  },
  methods: {
    async fetchCart() {
      if (!this.authStore.isAuthenticated) {
        this.items = []
        this.loading = false
        return
      }
      
      // Set loading state immediately
      this.loading = true
      this.error = ''
      
      console.debug('[CartView] fetchCart start', {
        route: this.$route.fullPath,
        isAuthenticated: !!this.authStore.isAuthenticated,
        authHeaderKeys: Object.keys(this.authStore.authHeader || {})
      })
      
      // Use nextTick to ensure DOM is ready
      await this.$nextTick()
      try {
        const response = await fetch(`${API_BASE}/api/customer/cart`, {
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          }
        })
        console.debug('[CartView] fetch response status', response.status)
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          throw new Error(payload.message || 'Unable to load cart')
        }
        const payload = await response.json()
        console.debug('[CartView] fetched payload', { cartLength: Array.isArray(payload.cart) ? payload.cart.length : undefined })
        this.items = (payload.cart || []).map(item => ({
          id: item.cart_id,
          cart_id: item.cart_id,
          product_id: item.product_id,
          name: item.name,
          price: item.price,
          qty: item.qty,
          image: item.image || this.placeholder
        }))
      } catch (err) {
        this.error = err instanceof Error ? err.message : 'Failed to load cart'
        this.items = []
      } finally {
        console.debug('[CartView] fetchCart finished', { itemsLength: this.items.length, error: this.error })
        this.loading = false
        if (this.shouldAutoCheckout) {
          this.$nextTick(() => this.maybeAutoCheckout())
        }
      }
    },
    getImage(item){
      try{
        if(item && item.image) return item.image
      }catch(e){
        console.warn('getImage error', e)
      }
      return this.placeholder
    },
    onImgError(e){
      try{ e.target.src = this.placeholder }catch(_){ }
    },
    formatPrice(v){ return Number(v).toFixed(2) },
    async changeQty(i, value){
      if(value < 1) return
      const item = this.items[i]
      if (!item.cart_id) return
      
      try {
        const response = await fetch(`${API_BASE}/api/customer/cart/${item.cart_id}`, {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          },
          body: JSON.stringify({ qty: value })
        })
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          throw new Error(payload.message || 'Unable to update quantity')
        }
        item.qty = value
      } catch (err) {
        this.error = err instanceof Error ? err.message : 'Failed to update quantity'
        await this.fetchCart()
      }
    },
    async onQtyInput(i){
      if(this.items[i].qty < 1) {
        this.items[i].qty = 1
        await this.changeQty(i, 1)
      } else {
        await this.changeQty(i, this.items[i].qty)
      }
    },
    async remove(i){
      const item = this.items[i]
      if (!item.cart_id) {
        this.items.splice(i, 1)
        return
      }
      
      try {
        const response = await fetch(`${API_BASE}/api/customer/cart/${item.cart_id}`, {
          method: 'DELETE',
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          }
        })
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          throw new Error(payload.message || 'Unable to remove item')
        }
        this.items.splice(i, 1)
      } catch (err) {
        this.error = err instanceof Error ? err.message : 'Failed to remove item'
        await this.fetchCart()
      }
    },
    checkout(){
      if (this.items.length === 0) {
        this.error = 'Cart is empty'
        return
      }
      const normalizedName = this.address.name?.split(' ').join('') || (this.authStore.user?.fullname?.split(' ').join('') || 'user')
      this.paymentDetails.upiId = `${normalizedName}@upi`
      this.paymentDetails.accountNumber = ''
      this.paymentMethod = 'upi'
      this.paymentError = ''
      this.showPaymentModal = true
      if (this.$route.query.checkout) {
        const { checkout, ...rest } = this.$route.query
        try {
          const resolved = this.$router.resolve({
            path: this.$route.path,
            params: this.$route.params,
            query: rest,
            hash: this.$route.hash
          })
          if (typeof window !== 'undefined') {
            window.history.replaceState({}, '', resolved.href)
          } else {
            this.$router.replace({ query: rest }).catch(() => {})
          }
        } catch (e) {
          this.$router.replace({ query: rest }).catch(() => {})
        }
      }
    },
    maybeAutoCheckout(){
      if (!this.shouldAutoCheckout) return
      if (!this.items.length) return
      this.shouldAutoCheckout = false
      this.checkout()
    },
    buildShippingAddress(){
      return [
        this.address.name,
        this.address.line1,
        this.address.city,
        this.address.state,
        this.address.zip
      ].filter(Boolean).join(', ')
    },
    closePaymentModal(){
      if (this.paymentLoading) return
      this.showPaymentModal = false
      this.paymentMethod = 'upi'
      this.paymentDetails.upiId = ''
      this.paymentDetails.accountNumber = ''
      this.paymentError = ''
    },
    async confirmPayment(){
      if (this.paymentMethod === 'upi' && !this.paymentDetails.upiId.trim()) {
        this.paymentError = 'Enter a valid UPI ID'
        return
      }
      if (this.paymentMethod === 'netbanking' && !this.paymentDetails.accountNumber.trim()) {
        this.paymentError = 'Enter your account number / reference'
        return
      }
      const shippingAddress = this.buildShippingAddress()
      if (!shippingAddress) {
        this.paymentError = 'Please fill in the delivery address before paying.'
        return
      }
      this.paymentLoading = true
      this.paymentError = ''
      try {
        await new Promise(resolve => setTimeout(resolve, 600)) // simulate gateway wait
        const payload = {
          items: this.items.map(item => ({
            product_id: item.product_id,
            qty: item.qty
          })),
          shipping_address: shippingAddress
        }
        await this.placeOrder(payload)
        this.closePaymentModal()
      } catch (err) {
        this.paymentError = err instanceof Error ? err.message : 'Payment failed'
      } finally {
        this.paymentLoading = false
      }
    },
    async placeOrder(payload){
      this.loading = true
      this.error = ''
      try {
        const response = await fetch(`${API_BASE}/api/orders`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          },
          body: JSON.stringify(payload)
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(data.message || 'Unable to place order')
        }
        for (const item of this.items) {
          if (item.cart_id) {
            try {
              await fetch(`${API_BASE}/api/customer/cart/${item.cart_id}`, {
                method: 'DELETE',
                headers: {
                  'Content-Type': 'application/json',
                  ...this.authStore.authHeader
                }
              })
            } catch (e) {
              console.warn('Failed to remove cart item:', e)
            }
          }
        }
        this.items = []
        this.$router.push({ name: 'customer-orders' })
      } finally {
        this.loading = false
      }
    }
  }
}
</script>

<style scoped>
.cart-inner{ 
    display:flex; 
    gap:24px; 
    max-width:1200px; 
    margin:28px auto; 
    padding:12px 
}
.cart-list{ 
    flex:1 
}
.cart-side{ 
    width:340px 
}
.title{ 
    font-size:1.6rem; 
    margin-bottom:12px 
}
.empty{ 
    padding:40px; 
    color:#6a6a6a; 
    background:rgba(255,255,255,0.5); 
    border-radius:8px 
}
.items{ 
    list-style:none; 
    padding:0; 
    margin:0; 
    display:flex; 
    flex-direction:column; 
    gap:12px 
}
.cart-row{ 
    display:grid; 
    grid-template-columns:84px 1fr 120px 90px 70px; 
    gap:12px; 
    align-items:center; 
    padding:12px; 
    background:linear-gradient(180deg, rgba(255,255,255,0.96), rgba(250,252,255,0.96)); 
    border-radius:12px; 
    box-shadow:0 10px 30px rgba(6,12,22,0.06); 
    transition:transform .18s ease, box-shadow .18s ease 
}
.cart-row:hover{ 
    transform:translateY(-4px); box-shadow:0 18px 46px rgba(6,12,22,0.08) 
}
.thumb img{ 
    width:72px; 
    height:72px; 
    object-fit:cover; 
    border-radius:8px; 
    border:1px solid rgba(0,0,0,0.04) 
}
.meta .name{ 
    font-weight:700; 
    display:block; 
    max-width:360px; 
    white-space:nowrap; 
    overflow:hidden; 
    text-overflow:ellipsis 
}
.meta .price{ 
    color:#2b6b45; 
    margin-top:6px 
}
.qty{ display:flex; 
    align-items:center; 
    gap:8px }
.qty button{
    width:36px; 
    height:36px; 
    border-radius:6px; 
    border:1px solid rgba(12,24,44,0.06); 
    background:linear-gradient(180deg,#fff,#f2f8ff); 
    cursor:pointer 
}
.qty button:active{ 
    transform:translateY(1px) 
}
.qty input{ 
    width:56px; 
    text-align:center; 
    padding:6px; 
    border-radius:6px; 
    border:1px solid rgba(12,24,44,0.06) 
}
.line-total{ 
    font-weight:800; 
    color:#1e8838 
}
.actions .delete{ 
    background:transparent; 
    border:1px solid rgba(192,57,43,0.12); 
    color:#c0392b; 
    padding:6px 10px; 
    border-radius:8px; 
    cursor:pointer 
}

.summary{ 
    background:linear-gradient(180deg,#fff,#fbfdff); 
    padding:16px; 
    border-radius:12px; 
    box-shadow:0 12px 30px rgba(6,12,22,0.06) 
}
.summary .row{ 
    display:flex; 
    justify-content:space-between; 
    padding:6px 0 
}
.summary .total{ 
    border-top:1px dashed rgba(6,12,22,0.06); 
    margin-top:8px; 
    padding-top:8px 
}
  .address{ 
    margin-top:16px; 
    display:flex; 
    flex-direction:column; 
    gap:8px 
}
  .address input{ 
    padding:10px; 
    border-radius:8px; 
    border:1px solid rgba(12,24,44,0.06) 
}

  .address .row{ 
    display:flex; 
    gap:12px; 
    width:100%; 
}
  .address .row.small{ 
    display:flex; 
    flex-direction:column; 
    gap:8px; 
    width:100%; 
}
  .address .row.small input{ 
    flex: none; 
    width:100%; 
    max-width:100%; 
}

  
  @media (min-width:900px){
    .address .row.small{ flex-direction:row; gap:10px; width:100%; }
    .address .row.small input{ flex:1; width:auto; }
    .address .row.small input:first-child{ max-width:65%; }
    .address .row.small input:last-child{ max-width:35%; }
  }
.checkout{ 
    margin-top:8px; 
    background:linear-gradient(90deg,#3aa7ff,#39d7b6); 
    border:none; 
    padding:12px; 
    border-radius:10px; 
    font-weight:700; 
    cursor:pointer; 
    color:#042033 
}
.checkout:disabled{ 
    opacity:0.6; 
    cursor:not-allowed 
}

.fade-enter-active,
.fade-leave-active{
  transition:opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to{
  opacity:0;
}
.payment-modal{
  position:fixed;
  inset:0;
  display:flex;
  align-items:center;
  justify-content:center;
  z-index:2000;
}
.modal-backdrop{
  position:absolute;
  inset:0;
  background:rgba(7,17,33,0.55);
}
.modal-card{
  position:relative;
  width:min(520px,92vw);
  background:#fff;
  border-radius:18px;
  padding:26px;
  box-shadow:0 25px 60px rgba(4,16,34,0.25);
  z-index:2010;
  max-height:90vh;
  overflow:auto;
}
.close-btn{
  position:absolute;
  top:12px;
  right:12px;
  border:none;
  background:transparent;
  font-size:1.5rem;
  cursor:pointer;
}
.order-preview{
  background:#f9fbff;
  border-radius:14px;
  padding:16px;
  margin:14px 0 18px;
}
.order-preview .preview-row{
  display:flex;
  justify-content:space-between;
  align-items:flex-start;
  gap:12px;
  margin-bottom:10px;
  font-size:0.95rem;
}
.order-preview .preview-row p{
  margin:0;
  color:#4b5563;
  max-width:60%;
}
.preview-items{
  list-style:none;
  padding:8px 0 0;
  margin:0;
  border-top:1px solid rgba(0,0,0,0.06);
}
.preview-items li{
  display:flex;
  justify-content:space-between;
  font-size:0.9rem;
  padding:4px 0;
}
.payment-options .option{
  display:flex;
  gap:10px;
  align-items:flex-start;
  padding:12px 0;
  border-bottom:1px solid rgba(0,0,0,0.07);
  cursor:pointer;
}
.payment-options input[type="radio"]{
  margin-top:4px;
}
.payment-options strong{
  display:block;
}
.option-body{
  padding:10px 0 14px 32px;
  display:flex;
  flex-direction:column;
  gap:10px;
}
.option-body input,
.option-body select{
  padding:10px 12px;
  border-radius:10px;
  border:1px solid rgba(0,0,0,0.12);
}
.payment-error{
  color:#c0392b;
  margin-top:6px;
  font-size:0.9rem;
}
.modal-actions{
  margin-top:20px;
  display:flex;
  justify-content:flex-end;
  gap:12px;
}
.modal-actions button{
  border-radius:10px;
  padding:10px 20px;
  border:none;
  cursor:pointer;
}
.modal-actions .secondary{
  background:#edf1f7;
  color:#1f2a37;
}
.modal-actions .primary{
  background:linear-gradient(90deg,#ff7a18,#ffb347);
  color:#fff;
}
.modal-actions button:disabled{
  opacity:0.6;
  cursor:not-allowed;
}

.status-message {
  margin-top: 1rem;
  color: #4b5563;
  padding: 12px;
  background: rgba(255, 255, 255, 0.5);
  border-radius: 8px;
}

.status-message.error {
  color: #dc2626;
}

@media (max-width:900px){ 
    .cart-inner{ flex-direction:column; padding:16px } 
    .cart-side{ width:100% } 
    .cart-row{ grid-template-columns:72px 1fr 110px 90px 60px } 
    }
</style>
