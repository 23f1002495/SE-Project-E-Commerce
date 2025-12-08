<template>
    <div class="dashboard-page">
        <AdminNavbar style="margin-top:18px;" :links="adminLinks" brand="Shop Assist" />

        <div class="page-inner">
            <section class="products">
                <div v-if="loading" class="status">Loading products…</div>
                <div v-else-if="error" class="status error" role="alert">{{ error }}</div>
                <div v-else-if="!products.length" class="status">No products found.</div>
                <div v-else class="product-list">
                    <div v-for="(item, index) in products" :key="item.id || index" class="product-item"
                        :style="{ animationDelay: (index * 90) + 'ms' }">
                        <ProductCard :product="item" context="admin" @delete="onDeleteProduct" @edit="onEditProduct"
                            @view="onViewProduct" />
                    </div>
                </div>
            </section>

            <!-- Edit modal (reuses ProductDetail style) -->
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
                            <img :src="editForm.image" alt="preview"
                                style="max-width:120px;max-height:90px;border-radius:8px;object-fit:cover;border:1px solid rgba(0,0,0,0.06)" />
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
        </div>
    </div>
</template>

<script setup>
import AdminNavbar from '../NavBars/AdminNavbar.vue'
import ProductCard from '../shared/ProductCard.vue'
import { ref, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'

const API_BASE = import.meta.env.VITE_API_BASE || ''
const FALLBACK_IMAGE = new URL('../../assets/1.1.png', import.meta.url).href

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const products = ref([])
const loading = ref(false)
const error = ref('')
const saving = ref(false)

onMounted(() => {
    loadProducts()
})

// Watch for search query changes
watch(
    () => route.query.search,
    () => {
        loadProducts()
    }
)

const adminLinks = [
    { name: 'Add Product', to: '/admin/add-product' },
    { name: 'Summary', to: '/admin/summary' },
    { name: 'Agent Requests', to: '/admin/agent-requests' },
]

function buildSpecs(product) {
    const specsList = Array.isArray(product.specifications)
        ? product.specifications.map((spec) => {
            const parts = [spec.spec_title, spec.spec_desc].filter(Boolean)
            return parts.join(': ')
        })
        : []
    const desc = product.product_desc ? [product.product_desc] : []
    const combined = [...desc, ...specsList]
    return combined.join('\n') || 'Specifications will appear here.'
}

function adaptProduct(product) {
    const price = Number(product.price || 0)
    const newPrice = Number.isFinite(price) && price > 0 ? Math.round(price) : 0
    return {
        id: product.product_id,
        name: product.product_name,
        // Show only the current/correct price
        priceNew: newPrice,
        image: product.images || FALLBACK_IMAGE,
        specs: buildSpecs(product),
        stock: product.qty ?? 0,
        stockStatus: product.stock_status || 'In Stock',
        raw: product,
    }
}

async function loadProducts() {
    if (!auth.token || auth.user?.role !== 'admin') {
        products.value = []
        error.value = 'Please sign in as an administrator to manage products.'
        return
    }

    loading.value = true
    error.value = ''
    try {
        const search = route?.query?.search ? String(route.query.search) : ''
        const qs = search ? `?search=${encodeURIComponent(search)}` : ''
        const response = await fetch(`${API_BASE}/api/admin/products${qs}`, {
            headers: {
                'Content-Type': 'application/json',
                ...auth.authHeader,
            },
        })

        if (response.status === 401) {
            throw new Error('Session expired. Please sign in again.')
        }

        if (!response.ok) {
            const payload = await response.json().catch(() => ({}))
            throw new Error(payload.message || 'Unable to load products.')
        }

        const payload = await response.json()
        products.value = Array.isArray(payload) ? payload.map(adaptProduct) : []
    } catch (err) {
        products.value = []
        error.value = err instanceof Error ? err.message : 'Unable to load products.'
    } finally {
        loading.value = false
    }
}

const showEdit = ref(false)
const editForm = ref({
    id: null,
    name: '',
    priceNew: '',
    stock: '',
    description: '',
    specs: '',
    image: '',
})

function resetEditForm() {
    editForm.value = {
        id: null,
        name: '',
        priceNew: '',
        stock: '',
        description: '',
        specs: '',
        image: '',
    }
}

function onViewProduct(product) {
    const id = product.id || product.raw?.product_id
    if (!id) return
    router.push({ name: 'admin-product', params: { id: encodeURIComponent(id) } })
}

function onEditProduct(product) {
    const target = products.value.find((p) => (p.id && product.id && p.id === product.id) || p === product)
    if (!target) {
        window.alert('Product not found.')
        return
    }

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
    showEdit.value = true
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

function cancelModal() {
    showEdit.value = false
    resetEditForm()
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
        resetEditForm()
        await loadProducts()
    } catch (err) {
        window.alert(err instanceof Error ? err.message : 'Unable to update product.')
    } finally {
        saving.value = false
    }
}

async function onDeleteProduct(product) {
    const id = product.id || product.raw?.product_id
    if (!id) {
        window.alert('Product not found.')
        return
    }

    const title = product.name || product.raw?.product_name || 'this product'
    const ok = window.confirm(`Delete product "${title}"? This action cannot be undone.`)
    if (!ok) return

    try {
        const response = await fetch(`${API_BASE}/api/admin/products/${id}`, {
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
        await loadProducts()
    } catch (err) {
        window.alert(err instanceof Error ? err.message : 'Unable to delete product.')
    }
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

.status {
    margin-top: 24px;
    font-weight: 600;
    text-align: center;
    color: #374151;
}

.status.error {
    color: #b91c1c;
}

.product-item {
    width: 100%;
    display: flex;
    align-items: stretch;
    transition: transform .28s cubic-bezier(.2, .9, .3, 1), box-shadow .28s ease, filter .28s ease;
    border-radius: 14px;
    will-change: transform, opacity;
    animation: popIn .48s cubic-bezier(.22, .9, .3, 1) both;
    min-height: 520px;
}

.product-item:hover {
    transform: translateY(-4px);
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.12);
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

.admin-inline-nav {
    position: sticky;
    top: 8px;
    z-index: 55;
    padding: 8px 12px
}

.admin-inline-nav .nav-inner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 10px 16px;
    color: #070707;
    max-width: 1180px;
    margin: 6px auto;
    border-radius: 999px;
    --g1: rgba(104, 250, 247, 0.94);
    --g2: rgba(85, 160, 251, 0.92);
    --g3: rgba(165, 99, 251, 0.9);
    background: linear-gradient(90deg, var(--g1), var(--g2), var(--g3));
    background-size: 360% 360%;
    box-shadow: 0 12px 34px rgba(6, 12, 22, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.04);
    backdrop-filter: blur(8px);
    position: relative;
    overflow: visible;
    animation: gradientShift 12s linear infinite, navPop 560ms cubic-bezier(.2, .9, .3, 1) 1;
    flex-wrap: nowrap;
}

.admin-inline-nav .brand {
    font-weight: 800;
    font-size: 1rem;
    margin-right: 10px;
    flex: 0 0 auto;
    color: #ebd10d;
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
    background: linear-gradient(90deg, rgba(255, 255, 255, 0.98), rgba(245, 243, 200, 0.9));
    text-shadow: 0 6px 18px rgba(6, 12, 22, 0.36);
    animation: brandFloat 4.5s ease-in-out infinite;
}

.admin-inline-nav .left-group,
.admin-inline-nav .right-actions {
    display: flex;
    gap: 10px;
    align-items: center;
    flex: 0 1 auto;
    white-space: nowrap
}

.admin-inline-nav .nav-btn {
    background: rgba(255, 255, 255, 0.98);
    border: 0;
    border-radius: 999px;
    padding: 8px 12px;
    cursor: pointer;
    font-weight: 700;
    color: #0b0b0b;
    transition: transform .18s cubic-bezier(.2, .9, .3, 1), box-shadow .18s ease, background-color .18s ease;
    white-space: nowrap;
    position: relative;
}

.admin-inline-nav .nav-btn:hover {
    transform: translateY(-5px) scale(1.02);
    box-shadow: 0 14px 30px rgba(6, 12, 22, 0.14);
}

.admin-inline-nav .nav-btn.selected {
    color: #020202;
    box-shadow: 0 8px 20px rgba(16, 24, 40, 0.08)
}

.admin-inline-nav .nav-search {
    padding: 8px 12px;
    border-radius: 999px;
    border: 1px solid rgba(8, 8, 4, 0.12);
    background: rgba(255, 255, 255, 0.96);
    color: #222;
    min-width: 110px;
    flex: 0 1 220px;
    transition: box-shadow .16s ease, transform .12s ease;
}

.admin-inline-nav .nav-search:focus {
    outline: none;
    box-shadow: 0 6px 20px rgba(34, 34, 34, 0.12);
    transform: translateY(-2px);
}

.admin-inline-nav::before {
    content: '';
    position: absolute;
    inset: -6px -10px -14px -10px;
    z-index: 1;
    background: radial-gradient(400px 80px at 10% 40%, rgba(255, 87, 87, 0.06), transparent 8%), radial-gradient(400px 80px at 90% 60%, rgba(88, 219, 139, 0.04), transparent 12%);
    filter: blur(14px) saturate(110%);
    pointer-events: none;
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

@media (max-width: 900px) {
    .product-list {
        grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
        gap: 20px;
    }
    .product-item {
        width: 100%;
        max-width: 100%;
    }
}

@media (max-width: 720px) {
    .admin-inline-nav .nav-inner {
        padding: 8px 12px
    }

    .admin-inline-nav .left-group {
        display: none
    }

    .admin-inline-nav .right-actions {
        gap: 6px
    }

    .admin-inline-nav .nav-search {
        min-width: 90px
    }
    
    .product-list {
        grid-template-columns: 1fr;
        gap: 20px;
    }
}


.modal-backdrop {
    position: fixed;
    inset: 0;
    background: linear-gradient(rgba(2, 6, 23, 0.55), rgba(2, 6, 23, 0.55));
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 80
}

.modal {
    width: 560px;
    background: linear-gradient(180deg, #fff, #fbfdff);
    border-radius: 12px;
    padding: 18px;
    box-shadow: 0 30px 80px rgba(6, 12, 22, 0.36);
    border: 1px solid rgba(6, 12, 22, 0.04)
}

.modal h3 {
    margin: 0 0 10px;
    font-size: 1.1rem
}

.modal .row {
    display: flex;
    gap: 10px;
    margin-bottom: 10px
}

.modal input,
.modal textarea {
    width: 100%;
    padding: 10px;
    border-radius: 8px;
    border: 1px solid rgba(6, 12, 22, 0.06);
    background: #fbfeff
}

.modal .actions {
    display: flex;
    gap: 10px;
    justify-content: flex-end
}

.btn-primary {
    background: linear-gradient(90deg, #2fb1ff, #42d5b6);
    color: #042033;
    border: none;
    padding: 10px 14px;
    border-radius: 8px;
    font-weight: 800
}

.btn-primary[disabled] {
    opacity: 0.6;
    cursor: not-allowed
}

.btn-cancel {
    background: transparent;
    border: 1px solid rgba(6, 12, 22, 0.06);
    padding: 10px 14px;
    border-radius: 8px
}
</style>
