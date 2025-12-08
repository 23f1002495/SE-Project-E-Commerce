<template>
  <template v-if="context !== 'admin'">
  <div v-if="!requireAuth" class="card-link">
    <router-link :to="{ name: 'product-info', params: { id: product.id } }" class="card-content">
      <div class="product-card">
        <div class="img-bar">
          <img :src="product.image" alt="product" class="laptop-img" />
        </div>
        <div class="info">
          <h4 class="title">{{ product.name }}</h4>
          <div class="specs">
            <span v-for="line in product.specs.split('\n')" :key="line">{{ line }}</span>
          </div>
          <div class="prices">
            <span class="new-price price-new">₹{{ displayPrices.new }}</span>
          </div>
        </div>
      </div>
    </router-link>
    <div class="action-btns">
      <button class="buy" @click.stop="handleBuy">Buy Now</button>
      <button class="cart" @click.stop="handleAddToCart">Add to Cart</button>
    </div>
  </div>

    <div v-else class="card-link">
      <div class="product-card" @click="goLogin">
        <div class="img-bar">
          <img :src="product.image" alt="product" class="laptop-img" />
        </div>
        <div class="info">
          <h4 class="title">{{ product.name }}</h4>
          <div class="specs">
            <span v-for="line in product.specs.split('\n')" :key="line">{{ line }}</span>
          </div>
          <div class="prices">
            <span class="new-price price-new">₹{{ displayPrices.new }}</span>
          </div>
        </div>
      </div>
      <div class="action-btns">
        <button class="buy" @click.stop="goLogin">Buy Now</button>
        <button class="cart" @click.stop="goLogin">Add to Cart</button>
      </div>
    </div>
  </template>
  <template v-else>
    <div class="card-link">
      <div class="product-card" @click="$emit('view', product)">
        <div class="img-bar">
          <img :src="product.image" alt="product" class="laptop-img" />
        </div>
        <div class="info">
          <h4 class="title">{{ product.name }}</h4>
          <div class="specs">
            <span v-for="line in product.specs.split('\n')" :key="line">{{ line }}</span>
          </div>
          <div class="prices">
            <span class="new-price price-new">₹{{ displayPrices.new }}</span>
          </div>
          <div class="action-btns">
            <button class="edit" @click.stop="$emit('edit', product)">Edit</button>
            <button class="delete" @click.stop="$emit('delete', product)">Delete</button>
          </div>
        </div>
      </div>
    </div>
  </template>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps({
  product: { type: Object, required: true },
  context: { type: String, default: 'shop' },
  requireAuth: { type: Boolean, default: false }
})

const emit = defineEmits(['buy','add-to-cart','edit','delete','view'])

const router = useRouter()

function parsePrice(v){
  if (v === null || v === undefined) return NaN
  try{
    const n = Number(String(v).replace(/[₹,\s]/g, ''))
    return Number.isFinite(n) ? n : NaN
  }catch{ return NaN }
}

const displayPrices = computed(() => {
  // Show only the current/correct price
  let baseNew = parsePrice(props.product.priceNew ?? props.product.price ?? NaN)
  if (!Number.isFinite(baseNew) || baseNew <= 0) {
    // If no explicit new price, try to derive from provided old price by reversing 10% upcount
    const possibleOld = parsePrice(props.product.priceOld)
    if (Number.isFinite(possibleOld) && possibleOld > 0) {
      baseNew = Math.round(possibleOld / 1.10)
    } else {
      baseNew = 0
    }
  }

  const fmt = (n) => Number(n).toLocaleString('en-IN')
  return { new: fmt(baseNew) }
})

function goLogin(){
  try{ router.push({ name: 'login' }) }catch(e){ }
}

function handleBuy(evt){
  if(props.requireAuth){ goLogin(); return }
  emit('buy', props.product)
}

function handleAddToCart(evt){
  if(props.requireAuth){ goLogin(); return }
  emit('add-to-cart', props.product)
}
</script>

<style scoped>
.card-link {
  text-decoration: none;
  color: inherit;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow: hidden;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.08);
  border: 1px solid rgba(0, 0, 0, 0.05);
  transition: transform .28s cubic-bezier(.2,.9,.3,1), box-shadow 0.28s ease;
  min-height: 520px;
}

.card-link:hover {
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.12);
  transform: translateY(-4px);
}

.product-card {
  width: 100%;
  flex: 1;
  background: transparent;
  border-radius: 0;
  margin: 0;
  box-shadow: none;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  overflow: hidden;
  position: relative;
  padding: 0;
  box-sizing: border-box;
  text-decoration: none !important;
  text-align: left;
  border: none;
  min-height: 0;
}

.product-card > * {
  width: 100%;
  box-sizing: border-box;
}

.product-card * {
  text-decoration: none !important;
  border-bottom: none !important;
}

.img-bar {
  width: 100%;
  background: #f8f9fa;
  padding: 20px;
  display: flex;
  justify-content: center;
  align-items: center;
  box-sizing: border-box;
  margin: 0;
  border-radius: 0;
  height: 240px;
  min-height: 240px;
  max-height: 240px;
  position: relative;
  text-align: center;
  flex-shrink: 0;
  overflow: hidden;
}

.laptop-img {
  width: 100%;
  max-width: 280px;
  height: 200px;
  object-fit: contain;
  object-position: center center;
  display: block;
  margin: 0;
  flex-shrink: 0;
  position: relative;
  vertical-align: middle;
}

.info {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  text-decoration: none !important;
  padding: 20px;
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  min-height: 200px;
  justify-content: space-between;
  overflow: hidden;
}

.info * {
  text-decoration: none !important;
  border-bottom: none !important;
}

.title {
  font-weight: 600;
  font-size: 1.1rem;
  color: #1a1a1a;
  margin: 0 0 12px 0;
  text-align: left;
  line-height: 1.4;
  text-decoration: none !important;
  border-bottom: none !important;
  outline: none !important;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-overflow: ellipsis;
  min-height: 2.8em;
  max-height: 2.8em;
}

.specs {
  color: #666;
  font-size: 0.875rem;
  margin-bottom: 16px;
  text-align: left;
  line-height: 1.5;
  text-decoration: none !important;
  height: 72px;
  min-height: 72px;
  max-height: 72px;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  text-overflow: ellipsis;
}

.specs span {
  text-decoration: none !important;
  border-bottom: none !important;
  display: block;
  margin-bottom: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.specs span:last-child {
  margin-bottom: 0;
}

.prices {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  flex-shrink: 0;
}

.new-price {
  color: #16a34a;
  font-weight: 600;
  font-size: 1.2rem;
  background: #f0fdf4;
  padding: 8px 16px;
  border-radius: 8px;
  text-decoration: none !important;
  border-bottom: none !important;
  outline: none !important;
  display: inline-block;
  flex-shrink: 0;
}

.action-btns {
  margin: 0;
  padding: 0;
  display: flex;
  gap: 12px;
  justify-content: center;
  align-items: center;
  width: 100%;
  box-sizing: border-box;
  flex-shrink: 0;
  margin-top: auto;
}

/* Admin context - buttons inside info section */
.product-card .info > .action-btns {
  margin-top: 16px;
  padding: 16px 0 0 0;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
  width: 100%;
}

/* Customer context - buttons outside card */
.card-link > .action-btns {
  margin: 0;
  padding: 16px 20px 20px 20px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
  background: #fafafa;
  width: 100%;
  box-sizing: border-box;
  border-radius: 0 0 16px 16px;
  flex-shrink: 0;
  display: flex;
  gap: 12px;
  justify-content: center;
  align-items: center;
}
.buy {
  background: #3b82f6;
  border: none;
  border-radius: 8px;
  color: #ffffff;
  padding: 12px 16px;
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  flex: 1 1 0;
  min-height: 44px;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.buy:hover {
  background: #2563eb;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.3);
}
.buy:active {
  transform: translateY(0);
}

.cart {
  background: #f97316;
  border: none;
  border-radius: 8px;
  color: #ffffff;
  padding: 12px 16px;
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  flex: 1 1 0;
  min-height: 44px;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.cart:hover {
  background: #ea580c;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(249, 115, 22, 0.3);
}
.cart:active {
  transform: translateY(0);
}

.action-btns .edit{
  background: linear-gradient(90deg, #60b8ff, #5fe6b4);
  color: #042033;
  border: none;
  padding: 12px 16px;
  border-radius: 8px;
  font-weight: 700;
  font-size: 0.95rem;
  cursor: pointer;
  transition: transform .16s ease, box-shadow .16s ease, opacity .12s ease;
  box-shadow: 0 12px 30px rgba(7,18,36,0.08);
  flex: 1 1 0;
  min-height: 44px;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.action-btns .edit:hover{
  transform: translateY(-2px);
  box-shadow: 0 20px 46px rgba(7,18,36,0.12);
}
.action-btns .edit:active{
  transform: translateY(0);
}
.action-btns .edit:focus{
  outline: 3px solid rgba(96,197,255,0.18);
  outline-offset: 3px;
}

.action-btns .delete{
  background: transparent;
  color: #c0392b;
  border: 1px solid rgba(192,57,43,0.12);
  padding: 12px 16px;
  border-radius: 8px;
  font-weight: 700;
  font-size: 0.95rem;
  cursor: pointer;
  transition: background .12s ease, transform .12s ease, color .12s ease;
  flex: 1 1 0;
  min-height: 44px;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.action-btns .delete:hover{
  background: rgba(192,57,43,0.06);
  transform: translateY(-2px);
}
.action-btns .delete:active{
  transform: translateY(0);
}
.action-btns .delete:focus{
  outline: 3px solid rgba(192,57,43,0.12);
  outline-offset: 3px;
}

.card-content {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  text-align: left;
  flex: 1;
}

.card-content .product-card {
  text-align: left;
  flex: 1;
  display: flex;
  flex-direction: column;
}

.card-content .img-bar {
  text-align: center;
}

.card-link *,
.card-link a,
.card-link h4,
.card-link .title,
.card-link .specs,
.card-link .specs span,
.card-link .prices,
.card-link .prices span {
  text-decoration: none !important;
  border-bottom: none !important;
  outline: none !important;
}

@keyframes accentShift{
  0%{ background-position:0% 50%; }
  50%{ background-position:100% 50%; }
  100%{ background-position:0% 50%; }
}

@keyframes floatSmall{ 0%{ transform: translateY(0) } 100%{ transform: translateY(-6px) } }


</style>
