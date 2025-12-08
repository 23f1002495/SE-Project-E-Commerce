<template>
  <div class="product-detail-page">
    <AdminNavbar style="margin-top:18px;" :links="adminLinks" brand="Shop Assist" />

    <div class="page-inner">
      <div v-if="loading" class="status">Loading product…</div>
      <div v-else-if="error" class="status error" role="alert">{{ error }}</div>
      <div v-else-if="!product" class="status">Product not found.</div>
      <div class="product-detail-content" v-else>
            <div class="product-image-section">
              <img :src="product.image" alt="product image" class="product-image" />
            </div>

            <div class="product-info-section">
              <h2 class="product-detail-name">{{ product.name }}</h2>
              <p class="product-detail-stock">Stock: <strong>{{ product.stock ?? 'N/A' }}</strong></p>

              <div class="product-prices">
                <span class="new price-new">₹{{ product.priceNew }}</span>
              </div>

              <div class="product-details">
                <h3 class="detail-section-title">Product Description</h3>
                <p class="detail-content">{{ product.description }}</p>
              </div>

              <div class="product-specs">
                <h3 class="detail-section-title">Specifications</h3>
                <p class="detail-content" v-if="product.specs">{{ product.specs }}</p>
                <p class="detail-content" v-else style="color: #94a3b8; font-style: italic;">No specifications available.</p>
              </div>

              <div class="product-actions">
                <button class="btn-action btn-edit" @click="openEdit">Edit Product</button>
                <button class="btn-action btn-delete" @click="openDelete">Delete Product</button>
              </div>
            </div>
      </div>
    </div>
    
    <!-- Edit modal -->
    <div v-if="showEdit" class="modal-backdrop" @click.self="cancelModal">
      <div class="modal">
        <h3>Edit product</h3>
        <div class="row">
          <input v-model="editForm.name" placeholder="Product name" />
        </div>
        <div class="row">
          <input v-model="editForm.priceNew" placeholder="Price" />
        </div>
        <div class="row">
          <input v-model="editForm.stock" placeholder="Stock" />
        </div>
        <div class="row">
          <textarea v-model="editForm.description" placeholder="Description"></textarea>
        </div>
        <div class="row">
          <textarea v-model="editForm.specs" placeholder="Specifications (one per line)"></textarea>
        </div>
        <div class="row">
          <input type="file" accept="image/*" @change="onFileChange" />
        </div>
        <div class="row" v-if="editForm.image">
          <div style="display:flex;align-items:center;gap:10px">
            <img :src="editForm.image" alt="preview" style="max-width:120px;max-height:90px;border-radius:8px;object-fit:cover;border:1px solid rgba(0,0,0,0.06)" />
            <button class="btn-cancel" @click="removeImage">Remove</button>
          </div>
        </div>
        <div class="actions">
          <button class="btn-cancel" @click="cancelModal">Cancel</button>
          <button class="btn-primary" :disabled="saving" @click="saveEdit">
            <span v-if="saving">Saving…</span>
            <span v-else>Save</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Delete modal -->
    <div v-if="showDelete" class="modal-backdrop" @click.self="cancelModal">
      <div class="modal">
        <h3>Confirm delete</h3>
        <p>Are you sure you want to delete <strong>{{ product?.name }}</strong>?</p>
        <div class="actions">
          <button class="btn-cancel" @click="cancelModal">Cancel</button>
          <button class="btn-primary" :disabled="saving" @click="confirmDelete">
            <span v-if="saving">Deleting…</span>
            <span v-else>Delete</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminNavbar from '../NavBars/AdminNavbar.vue'
import { useAuthStore } from '../../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const API_BASE = import.meta.env.VITE_API_BASE || ''
const FALLBACK_IMAGE = new URL('../../assets/1.1.png', import.meta.url).href

const product = ref(null)
const loading = ref(false)
const error = ref('')
const showEdit = ref(false)
const showDelete = ref(false)
const saving = ref(false)
const editForm = ref({
  id: null,
  name: '',
  priceNew: '',
  stock: '',
  description: '',
  specs: '',
  image: '',
})

const adminLinks = [
  { name: 'Add Product', to: '/admin/add-product' },
  { name: 'Summary', to: '/admin/summary' },
    { name: 'Agent Requests', to: '/admin/agent-requests' },
]

function buildSpecs(raw) {
  if (!raw || !raw.specifications) {
    return ''
  }
  const specs = Array.isArray(raw.specifications)
    ? raw.specifications.map((spec) => {
        const parts = [spec.spec_title, spec.spec_desc].filter(Boolean)
        return parts.join(': ')
      }).filter(Boolean)
    : []
  return specs.join('\n')
}

function adaptProduct(raw) {
  const price = Number(raw.price || 0)
  const newPrice = Number.isFinite(price) && price > 0 ? Math.round(price) : 0
  return {
    id: raw.product_id,
    name: raw.product_name,
    // Show only the current/correct price
    priceNew: newPrice,
    image: raw.images || FALLBACK_IMAGE,
    description: raw.product_desc || 'Description not provided.',
    specs: buildSpecs(raw),
    stock: raw.qty ?? 0,
    stockStatus: raw.stock_status || 'In Stock',
    raw,
  }
}

async function loadProduct() {
  const id = route.params.id
  if (!id) {
    error.value = 'Invalid product ID.'
    return
  }

  if (!auth.token || auth.user?.role !== 'admin') {
    error.value = 'Please sign in as an administrator to view this page.'
    return
  }

  loading.value = true
  error.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/admin/products/${encodeURIComponent(id)}`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })

    if (response.status === 404) {
      product.value = null
      error.value = 'Product not found.'
      return
    }

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load product details.')
    }

    const payload = await response.json()
    product.value = adaptProduct(payload)
  } catch (err) {
    product.value = null
    error.value = err instanceof Error ? err.message : 'Unable to load product details.'
  } finally {
    loading.value = false
  }
}

function prepareEditForm(target) {
  const raw = target.raw || {}
  const specs = Array.isArray(raw.specifications)
    ? raw.specifications.map((spec) => {
        const parts = [spec.spec_title, spec.spec_desc].filter(Boolean)
        return parts.join(': ')
      }).join('\n')
    : ''

  editForm.value = {
    id: target.id,
    name: raw.product_name || target.name,
    priceNew: raw.price ?? target.priceNew ?? '',
    stock: raw.qty ?? target.stock ?? '',
    description: raw.product_desc || '',
    specs,
    image: raw.images || '',
  }
}

function openEdit() {
  if (!product.value) return
  prepareEditForm(product.value)
  showEdit.value = true
}

function openDelete() {
  showDelete.value = true
}

function cancelModal() {
  showEdit.value = false
  showDelete.value = false
}

function onFileChange(e) {
  const file = e?.target?.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => {
    editForm.value.image = reader.result
  }
  reader.readAsDataURL(file)
}

function removeImage() {
  editForm.value.image = ''
}

async function saveEdit() {
  if (!editForm.value.id) return
  if (!editForm.value.name?.trim()) {
    window.alert('Product name is required.')
    return
  }

  const price = Number(editForm.value.priceNew || 0)
  const qty = Number(editForm.value.stock || 0)

  const payload = {
    product_name: editForm.value.name.trim(),
    product_desc: (editForm.value.description || '').trim(),
    price,
    qty,
    stock_status: qty > 0 ? 'In Stock' : 'Out of Stock',
    images: editForm.value.image || null,
  }

  saving.value = true
  try {
    const response = await fetch(`${API_BASE}/api/admin/products/${editForm.value.id}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      const payloadJson = await response.json().catch(() => ({}))
      throw new Error(payloadJson.message || 'Unable to update product.')
    }

    const specs = (editForm.value.specs || '')
  .split('\n')
  .map(line => line.trim())
  .filter(line => line.length > 0)
  .map(line => {
    let key = ''
    let value = ''

    if (line.includes(':')) {
      const idx = line.indexOf(':')
      key = line.slice(0, idx).trim()
      value = line.slice(idx + 1).trim()
    } else if (line.includes('\t')) {
      const parts = line.split('\t').map(p => p.trim()).filter(Boolean)
      key = parts[0] || ''
      value = parts.slice(1).join(' ') || ''
    } else {
      const parts = line.split(/\s{2,}/).map(p => p.trim()).filter(Boolean)
      if (parts.length > 1) {
        key = parts[0]
        value = parts.slice(1).join(' ')
      } else {
        value = line
      }
    }

    return {
      spec_title: key,
      spec_desc: value,
    }
  })
  .filter(s => s.spec_desc && s.spec_desc.length > 0)


    if (specs.length) {
      await fetch(`${API_BASE}/api/admin/products/${editForm.value.id}/specifications`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          ...auth.authHeader,
        },
        body: JSON.stringify({ specifications: specs }),
      }).catch(() => null)
    }

    window.alert('Product updated successfully.')
    showEdit.value = false
    await loadProduct()
  } catch (err) {
    window.alert(err instanceof Error ? err.message : 'Unable to update product.')
  } finally {
    saving.value = false
  }
}

async function confirmDelete() {
  if (!product.value?.id) return
  saving.value = true
  try {
    const response = await fetch(`${API_BASE}/api/admin/products/${product.value.id}`, {
      method: 'DELETE',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to delete product.')
    }

    window.alert('Product deleted successfully.')
    router.push({ name: 'admin-dashboard' })
  } catch (err) {
    window.alert(err instanceof Error ? err.message : 'Unable to delete product.')
  } finally {
    saving.value = false
    showDelete.value = false
  }
}

onMounted(loadProduct)

watch(() => route.params.id, () => {
  loadProduct()
})
</script>

<style scoped>
:root{
  --surface: #ffffff;
  --muted: #6b7280;
  --accent-1: #60b8ff;
  --accent-2: #5fe6b4;
  --glass: rgba(255,255,255,0.7);
}
.product-detail-page{
  min-height:100vh;
  padding-bottom:48px;
}
.page-inner{
  max-width:1200px; margin:32px auto; padding:28px; box-sizing:border-box;
}
.status{
  font-weight:600;
  color:#374151;
}
.status.error{ color:#b91c1c; }
.product-detail-content{
  display:grid;
  grid-template-columns: 420px 1fr;
  gap:28px;
  align-items:start;
}
.product-image-section{
  position:relative; display:flex; align-items:center; justify-content:center;
  background: linear-gradient(180deg, rgba(233, 238, 241, 0.06), rgba(95,230,180,0.04));
  padding:18px; border-radius:14px; box-shadow: 0 12px 40px rgba(12,20,40,0.06);
}
.product-image{
  width:100%; max-width:380px; height:320px; object-fit:cover; border-radius:12px;
  border: 6px solid rgba(255,255,255,0.8); box-shadow: 0 18px 48px rgba(8,18,36,0.12);
  transition: transform .45s cubic-bezier(.2,.9,.3,1);
}
.product-image:hover{ transform: translateY(-6px) scale(1.02) }

.product-info-section{
  display:flex; flex-direction:column; gap:14px; padding:18px 8px; 
  background: linear-gradient(180deg, rgba(194, 207, 214, 0.6), rgba(227, 236, 205, 0.4));
  border-radius:14px; box-shadow: 0 12px 40px rgba(12,20,40,0.06);
}
.product-detail-name{ font-size:2.25rem; font-weight:800; color:#0b2440; letter-spacing:0.2px }
.product-detail-stock{ color:var(--muted); font-weight:600 }
.product-prices{ display:flex; gap:12px; align-items:center }
.product-prices .new{ background: linear-gradient(90deg,var(--accent-1),var(--accent-2)); color:#042033; padding:8px 14px; border-radius:999px; font-weight:900 }

.product-details, .product-specs{ background: linear-gradient(180deg,#ffffff, var(--glass)); padding:16px; border-radius:10px; box-shadow: 0 6px 24px rgba(6,12,22,0.04) }
.detail-section-title{ font-size:1.05rem; font-weight:700; margin-bottom:8px; color:#102a43 }
.detail-content{ color:#334155; line-height:1.6 }

.product-specs .spec-grid{ display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:8px }
.product-specs .spec-item{ background: rgba(8,12,20,0.02); padding:8px 10px; border-radius:8px; font-size:0.95rem }

.product-actions{ display:flex; gap:12px; margin-top:6px }
.btn-action{ padding:12px 16px; border-radius:10px; font-weight:800; cursor:pointer; border:none; transition: transform .12s ease, box-shadow .12s ease }
.btn-edit{ background: linear-gradient(90deg,#7dd3fc,#86efac); color:#042033; box-shadow: 0 10px 30px rgba(55,125,255,0.06) }
.btn-edit:hover{ transform: translateY(-3px) }
.btn-delete{ background: linear-gradient(90deg,#ffd1d1,#ffd6a5); color:#5b1d1d; box-shadow: 0 10px 30px rgba(255,90,90,0.06) }
.btn-delete:hover{ transform: translateY(-3px) }

/* sticky action bar on larger screens */
@media(min-width:1000px){
  .product-actions{ position:sticky; top:24px }
}

/* modal */
.modal-backdrop{ position:fixed; inset:0; background: linear-gradient(rgba(2,6,23,0.55), rgba(2,6,23,0.55)); display:flex; align-items:center; justify-content:center; z-index:80 }
.modal{ width:560px; background: linear-gradient(180deg,#fbfbff,#f7f9fc); border-radius:12px; padding:18px; box-shadow: 0 30px 80px rgba(6,12,22,0.28); border:1px solid rgba(6,12,22,0.03) }
.modal h3{ margin:0 0 10px; font-size:1.1rem }
.modal .row{ display:flex; gap:10px; margin-bottom:10px }
.modal input, .modal textarea{ width:100%; padding:10px; border-radius:8px; border:1px solid rgba(6,12,22,0.06); background: #fbfeff }
.modal .actions{ display:flex; gap:10px; justify-content:flex-end }
.btn-primary{ background: linear-gradient(90deg,#2fb1ff,#42d5b6); color:#042033; border:none; padding:10px 14px; border-radius:8px; font-weight:800 }
.btn-primary[disabled]{ opacity:0.6; cursor:not-allowed }
.btn-cancel{ background:transparent; border:1px solid rgba(6,12,22,0.06); padding:10px 14px; border-radius:8px }

/* responsive */
@media(max-width:960px){
  .product-detail-content{ grid-template-columns: 1fr; }
  .product-image{ height:260px }
  .product-info-section{ text-align:left }
  .product-prices{ justify-content:flex-start }
}

</style>
