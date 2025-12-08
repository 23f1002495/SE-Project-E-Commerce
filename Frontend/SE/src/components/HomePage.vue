<template>
  <div class="home-container">
    <div class="home-page">
      <ColorfulNavbar />

      <div class="page-inner">
    <section class="banner">
      <img :src="bannerImage" alt="Smart Products For Your Home" class="banner-img" @click="goLogin" />
    </section>
    <section class="products">
          <div v-if="loading" class="status">Loading products…</div>
          <div v-else-if="error" class="status error">{{ error }}</div>
          <div v-else-if="products.length === 0" class="status empty">Products will appear here once added by admin.</div>
          <div v-else class="product-list">
            <div
              v-for="(item, index) in products"
              :key="item.id || index"
              class="product-item"
              :style="{ animationDelay: (index * 90) + 'ms' }"
            >
          <ProductCard :product="item" :requireAuth="true" />
        </div>
      </div>
    </section>
      </div>
  </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import ColorfulNavbar from './NavBars/ColorfulNavbar.vue'
import ProductCard from './shared/ProductCard.vue'
import bannerImage from '../assets/1.3.png'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const router = useRouter()
const route = useRoute()
const products = ref([])
const loading = ref(false)
const error = ref('')
const FALLBACK_IMAGE = new URL('../assets/1.1.png', import.meta.url).href

function buildSpecs(product) {
  const specsList = Array.isArray(product.specifications)
    ? product.specifications
        .map((spec) => {
          if (!spec) return ''
          const title = spec.spec_title || ''
          const desc = spec.spec_desc || ''
          return [title, desc].filter(Boolean).join(': ').trim()
        })
        .filter(Boolean)
    : []
  const description = product.product_desc ? [product.product_desc] : []
  const combined = [...description, ...specsList].filter(Boolean)
  return combined.join('\n') || 'Specifications will appear here.'
}

function adaptProduct(product) {
  if (!product) {
    return null
  }
  const price = Number(product.price || product.priceNew || product.priceOld || 0)
  return {
    id: product.product_id ?? product.id ?? null,
    name: product.product_name || product.name || 'Product',
    priceNew: price || 0,
    image: product.images || product.image || FALLBACK_IMAGE,
    specs: buildSpecs(product),
    stockStatus: product.stock_status || 'In Stock',
    raw: product,
  }
}

function goLogin() {
  try {
    router.push({ name: 'login' })
  } catch (e) {
    // ignore navigation errors
  }
}

async function fetchProducts() {
  loading.value = true
  error.value = ''
  try {
    const search = route?.query?.search ? String(route.query.search) : ''
    const qs = search ? `?search=${encodeURIComponent(search)}` : ''
    const response = await fetch(`${API_BASE}/api/products${qs}`, {
      headers: { 'Content-Type': 'application/json' },
    })
    if (!response.ok) {
      throw new Error('Unable to load products right now.')
    }
    const data = await response.json()
    const list = Array.isArray(data)
      ? data
      : Array.isArray(data?.products)
        ? data.products
        : []
    products.value = list.map(adaptProduct).filter(Boolean)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Something went wrong while loading products.'
    products.value = []
  } finally {
    loading.value = false
  }
}

onMounted(fetchProducts)

// Watch for search query changes
watch(
  () => route.query.search,
  () => {
    fetchProducts()
  }
)
</script>

<style scoped>
body, html {
  margin: 0;
  padding: 0;
}

.home-page {
  position: relative;
  min-height: 100vh;
  font-family: Arial, Helvetica, sans-serif;
}

.banner {
  display: flex;
  justify-content: center;
  margin-top: 15px;
  height: max-content;
}
.banner-img {
  width: 100%;
  max-width: 1200px;
  height: auto;
  cursor: pointer;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(16,24,40,0.12);
  object-fit: cover;
  transform-origin: center;
  animation: floatBanner 8s ease-in-out infinite;
  border: 1px solid rgba(255,255,255,0.25);
}

.products {
  max-width: 1200px;
  margin: 54px auto 0 auto;
  padding: 0 20px;
}

.status {
  text-align: center;
  padding: 32px 0;
  font-size: 1.1rem;
  color: #1f2937;
}

.status.error {
  color: #b91c1c;
}

.status.empty {
  color: #475569;
}

.product-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 24px;
  margin-top: 32px;
  justify-items: stretch;
  align-items: stretch;
  width: 100%;
}

.product-item {
  width: 100%;
  display: flex;
  align-items: stretch;
  transition: transform .28s cubic-bezier(.2,.9,.3,1), box-shadow .28s ease, filter .28s ease;
  will-change: transform, opacity;
  animation: popIn .48s cubic-bezier(.22,.9,.3,1) both;
  min-height: 520px;
}

.product-item:hover {
  transform: translateY(-4px);
}

@keyframes popIn{
  0%{ transform: translateY(10px) scale(.98); opacity: 0; }
  60%{ transform: translateY(-6px) scale(1.02); opacity: 1; }
  100%{ transform: translateY(0) scale(1); opacity: 1; }
}


@keyframes blobMove{
  0%{ transform: translate3d(0,0,0) scale(1); }
  50%{ transform: translate3d(6%,4%,0) scale(1.08); }
  100%{ transform: translate3d(0,0,0) scale(1); }
}
@keyframes blobMoveReverse{
  0%{ transform: translate3d(0,0,0) scale(1); }
  50%{ transform: translate3d(-6%,-4%,0) scale(1.06); }
  100%{ transform: translate3d(0,0,0) scale(1); }
}

@keyframes floatBanner{
  0%{ transform: translateY(0) scale(1); }
  50%{ transform: translateY(-8px) scale(1.01); }
  100%{ transform: translateY(0) scale(1); }
}

@media (max-width: 850px){
  .product-list{ 
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 20px;
  }
  .page-inner{ padding: 28px 16px 56px; }
}

@media (max-width: 600px){
  .product-list{ 
    grid-template-columns: 1fr;
    gap: 20px;
  }
}
</style>
