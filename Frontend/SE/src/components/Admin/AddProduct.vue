<template>
  <div class="add-product-page" :style="{ backgroundImage: 'linear-gradient(rgba(255,255,255,0.78), rgba(250,250,255,0.6)), url(' + bgLogin + ')', backgroundSize: 'cover', backgroundPosition: 'center' }">
  <AdminNavbar style="margin-top:18px;" :links="adminLinks" brand="Shop Assist" />

    <div class="page-inner">
      <section class="form-section">
        <h2 class="section-title">Add Product</h2>
        <div class="form-content">
          <div class="product-form-section">
            <div class="form-group">
              <label class="form-label">Product Name:</label>
              <input 
                type="text" 
                class="form-input" 
                v-model="form.name"
                placeholder="Enter product name"
              >
            </div>
            
            <div class="form-row">
              <div class="form-group">
                <label class="form-label">Stock:</label>
                <input 
                  type="number" 
                  class="form-input" 
                  v-model="form.stock"
                  placeholder="Enter stock quantity"
                >
              </div>
              <div class="form-group">
                <label class="form-label">Price:</label>
                <input 
                  type="number" 
                  class="form-input" 
                  v-model="form.price"
                  placeholder="Enter price"
                >
              </div>
            </div>

            <div class="form-group">
              <label class="form-label">Description:</label>
              <textarea 
                class="form-textarea" 
                v-model="form.description"
                placeholder="Enter product description"
              ></textarea>
            </div>

            <div class="form-group">
              <label class="form-label">Specifications:</label>
              <textarea 
                class="form-textarea" 
                v-model="form.specifications"
                placeholder="Enter product specifications"
              ></textarea>
            </div>

            <button class="btn-submit" :disabled="submitting" @click="submitProduct">
              <span v-if="submitting">Submitting…</span>
              <span v-else>Submit Product</span>
            </button>
          </div>

          <div class="image-upload-section">
            <label class="upload-label">
              <input 
                type="file" 
                accept="image/*" 
                @change="handleImageUpload"
                class="file-input"
              >
              <div class="upload-circle" :class="{ 'has-image': productImage }">
                <svg class="upload-icon" viewBox="0 0 16 16" fill="currentColor">
                  <path d="M8 15A7 7 0 1 1 8 1a7 7 0 0 1 0 14zm0 1A8 8 0 1 0 8 0a8 8 0 0 0 0 16z"/>
                  <path d="M7.646 11.854a.5.5 0 0 0 .708 0l3-3a.5.5 0 0 0-.708-.708L8.5 10.293V4.5a.5.5 0 0 0-1 0v5.793L5.354 8.146a.5.5 0 1 0-.708.708l3 3z"/>
                </svg>
                <span class="upload-text">Product photo</span>
                <img v-if="productImage" :src="productImage" class="uploaded-image">
              </div>
            </label>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import AdminNavbar from '../NavBars/AdminNavbar.vue'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import bgLogin from '../../assets/bg-login.jpg'

const adminLinks = [
  { name: 'Add Product', to: '/admin/add-product' },
  { name: 'Summary', to: '/admin/summary' },
  { name: 'Agent Requests', to: '/admin/agent-requests' },
]

const API_BASE = import.meta.env.VITE_API_BASE || ''
const form = ref({
  name: '',
  stock: '',
  price: '',
  description: '',
  specifications: ''
})

const productImage = ref('')
const submitting = ref(false)
const auth = useAuthStore()
const router = useRouter()

const handleImageUpload = (event) => {
  const file = event.target.files[0]
  if (file) {
    const reader = new FileReader()
    reader.onload = (e) => {
      productImage.value = e.target.result
    }
    reader.readAsDataURL(file)
  }
}

const resetForm = () => {
  form.value = {
    name: '',
    stock: '',
    price: '',
    description: '',
    specifications: ''
  }
  productImage.value = ''
}

const submitProduct = async () => {
  if (!auth.token || auth.user?.role !== 'admin') {
    window.alert('Only administrators can add products. Please sign in as an admin.')
    return
  }

  if (!form.value.name.trim()) {
    window.alert('Product name is required.')
    return
  }

  const price = Number(form.value.price)
  if (Number.isNaN(price) || price <= 0) {
    window.alert('Enter a valid price.')
    return
  }

  const qty = Number(form.value.stock || 0)
  const description = form.value.description.trim()
  const specsText = form.value.specifications.trim()

    if (!description) {
    window.alert('Product description is required.')
    return
  }

  if (!productImage.value) {
    window.alert('Product image is required.')
    return
  }

  if (!specsText) {
    window.alert('Specifications cannot be empty.')
    return
  }

  const payload = {
    product_name: form.value.name.trim() || null,
    product_desc: description || null,
    price,
    qty,
    stock_status: qty > 0 ? 'In Stock' : 'Out of Stock',
    images: productImage.value || null,
  }

  submitting.value = true
  try {
    const response = await fetch(`${API_BASE}/api/admin/products`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      const payloadJson = await response.json().catch(() => ({}))
      throw new Error(payloadJson.message || 'Unable to add product.')
    }

    const created = await response.json()
    const productId = created.product_id || created?.product?.product_id

    const specs = specsText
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
        key = ''
        value = line
      }
    }

    return {
      spec_title: key,   // backend expects spec_title
      spec_desc: value,  // backend expects spec_desc
    }
  })
  .filter(s => s.spec_desc && s.spec_desc.length > 0)


    if (productId && specs.length) {
      await fetch(`${API_BASE}/api/admin/products/${productId}/specifications`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          ...auth.authHeader,
        },
        body: JSON.stringify({ specifications: specs }),
      }).catch(() => null)
    }

    window.alert('Product added successfully!')
    resetForm()

    if (productId) {
      router.push({ name: 'admin-product', params: { id: encodeURIComponent(productId) } })
    }
  } catch (err) {
    window.alert(err instanceof Error ? err.message : 'Unable to add product.')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.add-product-page { 
  position: relative; 
  min-height: 100vh; 
  font-family: Inter, Arial, sans-serif; 
  background: linear-gradient(180deg, #fbfbff 0%, #f6f8ff 100%);
  padding-bottom: 48px;
}
.page-inner{ 
  max-width: 1200px; 
  margin: 12px auto; 
  padding: 36px 20px 84px; 
  box-sizing: border-box; 
  position: relative; 
  z-index: 2; 
  background: transparent;
}

.section-title {
  font-size: 1.9rem;
  font-weight: 700;
  color: #1f2937;
  margin-bottom: 1.6rem;
  text-align: center;
}

.form-content {
  display: grid;
  grid-template-columns: 1fr 400px;
  gap: 3rem;
  align-items: start;
}

.product-form-section {
  background: linear-gradient(180deg,#ffffff,#fbfdff);
  border-radius: 0.75rem;
  padding: 2rem;
  box-shadow: 0 14px 40px rgba(6,12,28,0.06);
  border: 1px solid rgba(8,12,20,0.04);
}

.form-group {
  margin-bottom: 1.5rem;
}

.form-label {
  display: block;
  font-weight: 500;
  color: #2d3748;
  margin-bottom: 0.5rem;
  font-size: 1rem;
}

.form-input {
  width: 100%;
  padding: 0.85rem;
  border: 1px solid rgba(8,12,20,0.06);
  border-radius: 0.6rem;
  font-size: 1rem;
  transition: border-color 0.18s ease, box-shadow .18s ease, transform .12s ease;
  background: #ffffff;
  box-shadow: 0 8px 24px rgba(12,20,40,0.04);
}

.form-input:focus {
  outline: none;
  border-color: rgba(124,58,237,0.9);
  box-shadow: 0 12px 36px rgba(124,58,237,0.06);
  transform: translateY(-1px);
}

.form-textarea {
  width: 100%;
  padding: 0.85rem;
  border: 1px solid rgba(8,12,20,0.06);
  border-radius: 0.6rem;
  font-size: 1rem;
  min-height: 120px;
  resize: vertical;
  font-family: inherit;
  transition: border-color 0.18s ease, box-shadow .18s ease, transform .12s ease;
  background: #ffffff;
  box-shadow: 0 8px 24px rgba(12,20,40,0.04);
}

.form-textarea:focus {
  outline: none;
  border-color: rgba(124,58,237,0.9);
  box-shadow: 0 12px 36px rgba(124,58,237,0.06);
  transform: translateY(-1px);
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
}

.btn-submit {
  width: 100%;
  padding: 0.9rem 1.5rem;
  background: linear-gradient(90deg,#7c3aed,#a78bfa);
  color: white;
  border: none;
  border-radius: 0.6rem;
  font-size: 1.05rem;
  font-weight: 700;
  cursor: pointer;
  transition: transform .12s ease, box-shadow .12s ease;
  margin-top: 1.2rem;
  box-shadow: 0 12px 30px rgba(124,58,237,0.12);
}
.btn-submit[disabled]{
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.btn-submit:hover { transform: translateY(-3px); box-shadow: 0 20px 48px rgba(124,58,237,0.14) }

.image-upload-section {
  display: flex;
  justify-content: center;
  align-items: start;
}

.upload-label {
  cursor: pointer;
  display: block;
}

.file-input {
  display: none;
}

.upload-circle {
  width: 300px;
  height: 300px;
  border-radius: 50%;
  background: linear-gradient(180deg,#ffffff,#f3f6ff);
  border: 2px dashed rgba(124,58,237,0.18);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1rem;
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
  position: relative;
  overflow: hidden;
  box-shadow: 0 8px 30px rgba(6,12,28,0.06);
}

.upload-circle:hover { transform: translateY(-6px); border-color: rgba(124,58,237,0.32); box-shadow: 0 20px 48px rgba(124,58,237,0.08) }

.upload-icon {
  width: 3.5rem;
  height: 3.5rem;
  color: #a0aec0;
}

.upload-text {
  font-size: 1.1rem;
  color: #718096;
  font-weight: 500;
}

.upload-circle.has-image .upload-icon,
.upload-circle.has-image .upload-text {
  display: none;
}

.uploaded-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
  position: absolute;
  top: 0;
  left: 0;
}

.upload-hint {
  font-size: 0.95rem;
  color: #475569;
}

@media (max-width: 768px) {
  .form-content {
    grid-template-columns: 1fr;
    gap: 2rem;
  }

  .upload-circle {
    width: 250px;
    height: 250px;
  }

  .upload-icon {
  width: 3.5rem;
  height: 3.5rem;
  color: #9ca3af;
}
  .form-row {
    grid-template-columns: 1fr;
  }
}
</style>
