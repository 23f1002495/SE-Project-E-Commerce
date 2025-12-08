<template>
  <div class="page-container" :style="pageBackground">
    <CustomerNavbar />
    <main class="main-content">
      <div class="profile-form-container">
        <div class="profile-header">
          <div class="profile-icon">
            <img :src="avatarUrl" alt="profile avatar" />
          </div>
        </div>
        <div v-if="loading" class="status-message">Loading profile information...</div>
        <div v-else-if="error" class="status-message error">{{ error }}</div>
        <div v-else-if="successMessage" class="status-message success">{{ successMessage }}</div>
        
        <form v-if="!loading" @submit.prevent="updateProfile">
          <div class="form-grid">
            <div class="form-group">
              <label for="fullname">Full Name</label>
              <input type="text" id="fullname" v-model="user.fullname" required />
            </div>
            
            <div class="form-group-inline">
              <div class="form-group">
                <label for="age">Age</label>
                <input type="number" id="age" v-model.number="user.age" min="1" max="120" />
              </div>
              <div class="form-group">
                <label for="gender">Gender</label>
                <select id="gender" v-model="user.gender" @change="updateAvatar">
                  <option value="">Select Gender</option>
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                </select>
              </div>
            </div>
            
            <div class="form-group">
              <label for="email">Email</label>
              <input type="email" id="email" v-model="user.email" readonly />
            </div>
            
            <div class="form-group">
              <label for="address">Address</label>
              <textarea id="address" v-model="user.address" rows="3"></textarea>
            </div>
            
            <div class="form-group">
              <label for="role">Role</label>
              <input type="text" id="role" v-model="user.role" readonly />
            </div>
            
            <div v-if="user.created_at" class="form-group">
              <label>Member Since</label>
              <input type="text" :value="formatDate(user.created_at)" readonly />
            </div>
          </div>
          
          <div class="form-actions">
            <button type="submit" class="btn btn-update" :disabled="saving">
              {{ saving ? 'Updating...' : 'Update Profile' }}
            </button>
            <button type="button" class="btn btn-cancel" @click="cancel">Cancel</button>
          </div>
        </form>
      </div>
    </main>
  </div>
</template>

<script>
import CustomerNavbar from './NavBars/CustomerNavbar.vue'
import { useAuthStore } from '../stores/auth'
import bgImage from '../assets/bg-login.jpg'

const API_BASE = import.meta.env.VITE_API_BASE || ''

export default {
  components: { CustomerNavbar },
  data() {
    return {
      authStore: useAuthStore(),
      bgImage,
      avatarUrl: '',
      user: {
        fullname: '',
        age: null,
        gender: '',
        email: '',
        address: '',
        role: '',
        created_at: null
      },
      saving: false,
      loading: false,
      error: '',
      successMessage: ''
    }
  },
  computed: {
    pageBackground() {
      return {
        backgroundImage: `linear-gradient(rgba(255,255,255,0.18), rgba(250,252,255,0.18)), url(${this.bgImage})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundRepeat: 'no-repeat'
      }
    }
  },
  mounted() {
    this.fetchProfile()
  },
  watch: {
    'user.gender'() {
      this.updateAvatar()
    },
    'user.fullname'() {
      this.updateAvatar()
    }
  },
  methods: {
    async fetchProfile() {
      if (!this.authStore.isAuthenticated) {
        this.error = 'Please sign in to view your profile'
        return
      }

      this.loading = true
      this.error = ''
      try {
        const response = await fetch(`${API_BASE}/api/auth/profile`, {
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          }
        })
        
        if (response.status === 401) {
          throw new Error('Your session expired. Please sign in again.')
        }
        
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          throw new Error(payload.message || 'Unable to load profile')
        }
        
        const userData = await response.json()
        this.user = {
          fullname: userData.fullname || '',
          age: userData.age || null,
          gender: userData.gender || '',
          email: userData.email || '',
          address: userData.address || '',
          role: userData.role || '',
          created_at: userData.created_at || null
        }
        this.updateAvatar()
      } catch (err) {
        this.error = err instanceof Error ? err.message : 'Failed to load profile'
      } finally {
        this.loading = false
      }
    },
    async updateProfile() {
      if (!this.authStore.isAuthenticated) {
        this.error = 'Please sign in to update your profile'
        return
      }

      this.saving = true
      this.error = ''
      this.successMessage = ''
      
      try {
        const response = await fetch(`${API_BASE}/api/auth/profile`, {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            ...this.authStore.authHeader
          },
          body: JSON.stringify({
            fullname: this.user.fullname,
            address: this.user.address,
            age: this.user.age,
            gender: this.user.gender
          })
        })
        
        if (response.status === 401) {
          throw new Error('Your session expired. Please sign in again.')
        }
        
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          throw new Error(payload.message || 'Unable to update profile')
        }
        
        const payload = await response.json()
        this.successMessage = payload.message || 'Profile updated successfully!'
        
        // Update auth store with new user data
        if (this.authStore.user) {
          this.authStore.setUser({
            ...this.authStore.user,
            fullname: this.user.fullname,
            address: this.user.address,
            age: this.user.age,
            gender: this.user.gender
          })
        }
        
        // Update avatar after profile update
        this.updateAvatar()
        
        setTimeout(() => {
          this.successMessage = ''
        }, 3000)
      } catch (err) {
        this.error = err instanceof Error ? err.message : 'Failed to update profile'
      } finally {
        this.saving = false
      }
    },
    cancel() {
      this.$router.push({ name: 'customer-dashboard' })
    },
    formatDate(dateStr) {
      if (!dateStr) return 'N/A'
      try {
        const date = new Date(dateStr)
        return date.toLocaleDateString('en-IN', { year: 'numeric', month: 'long', day: 'numeric' })
      } catch {
        return dateStr
      }
    },
    updateAvatar() {
      // Get first letter of full name, or fallback to email first letter, or 'U' for user
      const fullname = this.user.fullname || this.authStore.user?.fullname || ''
      const firstLetter = fullname.trim().charAt(0).toUpperCase() || 
                         (this.user.email || this.authStore.user?.email || 'U').charAt(0).toUpperCase()
      
      // Use the first letter as seed for consistent avatar generation
      // Using initials style which creates a nice letter-based avatar
      const seed = firstLetter || 'U'
      this.avatarUrl = `https://api.dicebear.com/7.x/initials/svg?seed=${encodeURIComponent(seed)}`
    }
  }
}
</script>

<style scoped>
.page-container {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  width: 100%;
  background: linear-gradient(180deg, #b69cf9 0%, #dd91fb 50%);
  -webkit-font-smoothing:antialiased;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 2rem;
  background-color: transparent;
  border-bottom: none;
  height: 0;
}

.header-left, .header-right, .nav {
  display: flex;
  align-items: center;
}

.logo {
  font-weight: bold;
  font-size: 1.2rem;
  margin-right: 2rem;
}

.nav-link {
  margin: 0 1rem;
  text-decoration: none;
  color: #333;
}

.nav-link.active {
  font-weight: bold;
  border-bottom: 2px solid #000;
}

.search-bar input {
  padding: 0.5rem;
  border-radius: 20px;
  border: 1px solid #ccc;
  min-width: 200px;
}

.profile-link {
  font-weight: bold;
}

.main-content {
  flex-grow: 1;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 3.2rem 1.4rem;
  animation: contentEntrance 520ms cubic-bezier(.2,.9,.3,1);
}

.profile-form-container {
  width: 100%;
  max-width: 720px;
  background: linear-gradient(180deg, rgba(124, 194, 252, 0.9), rgba(121, 154, 244, 0.86));
  border-radius: 14px;
  padding: 28px;
  box-shadow: 0 20px 50px rgba(11,24,45,0.08);
  transform-origin: top center;
  animation: cardPop 420ms cubic-bezier(.2,.85,.24,1);
}

.profile-header {
  display: flex;
  justify-content: center;
  margin-bottom: 1.4rem;
}

.profile-icon img {
  width: 110px;
  height: 110px;
  border-radius: 50%;
  background: radial-gradient(circle at 30% 20%, #fff, #eef5ff 40%);
  border: 6px solid rgba(255,255,255,0.6);
  box-shadow: 0 16px 38px rgba(12,28,56,0.12), inset 0 -6px 18px rgba(12,28,56,0.02);
  transition: transform .36s cubic-bezier(.2,.9,.3,1), box-shadow .36s ease;
}

.form-grid {
  display: grid;
  gap: 1.5rem;
}

.form-group {
  display: flex;
  flex-direction: column;
}

.form-group-inline {
  display: flex;
  gap: 1rem;
}

.form-group-inline .form-group {
  flex: 1;
}

label {
  margin-bottom: 0.5rem;
  color: #555;
  font-weight: bold;
}

input, textarea {
  padding: 0.9rem;
  border: 1px solid rgba(15,30,60,0.08);
  border-radius: 10px;
  background: linear-gradient(180deg, #ffffff, #fbfdff);
  transition: box-shadow .18s ease, transform .12s ease;
}

textarea {
  min-height: 100px;
  resize: vertical;
}

.form-actions {
  display: flex;
  justify-content: center;
  gap: 1rem;
  margin-top: 1.8rem;
}

.btn {
  padding: 0.8rem 2rem;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 1rem;
}

.btn-update {
  background: linear-gradient(90deg, #6cc1ff, #6ef1c6);
  color: #05263a;
  box-shadow: 0 12px 34px rgba(7,20,38,0.08);
  border: none;
  padding: 0.9rem 1.6rem;
  border-radius: 10px;
  font-weight: 700;
}

.btn-cancel {
  background: transparent;
  color: #274156;
  border: 1px solid rgba(39,65,86,0.06);
  padding: 0.8rem 1.4rem;
  border-radius: 10px;
}

.btn-cancel:hover{
  background: rgba(39,65,86,0.06);
  transform: translateY(-3px);
  box-shadow: 0 10px 26px rgba(10,22,38,0.06);
}

.btn-cancel:focus{
  outline: 3px solid rgba(39,65,86,0.08);
  outline-offset: 3px;
}

.btn-logout {
  background: #ff6b6b;
  color: white;
  margin-left: 1rem;
  padding: 0.6rem 1rem;
  border-radius: 8px;
}

@keyframes cardPop{
  from{ transform: translateY(8px) scale(.996); opacity:0 }
  to{ transform: translateY(0) scale(1); opacity:1 }
}

@keyframes contentEntrance{
  from{ transform: translateY(6px); opacity:0 }
  to{ transform: translateY(0); opacity:1 }
}

.profile-icon img:hover{ transform: translateY(-6px) scale(1.02) }

.status-message {
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 1rem;
  text-align: center;
  font-weight: 600;
}

.status-message.error {
  background: #fee2e2;
  color: #dc2626;
  border: 1px solid #fecaca;
}

.status-message.success {
  background: #d1fae5;
  color: #059669;
  border: 1px solid #a7f3d0;
}

input[readonly], textarea[readonly] {
  background: #f3f4f6;
  cursor: not-allowed;
  opacity: 0.8;
}

select {
  padding: 0.9rem;
  border: 1px solid rgba(15,30,60,0.08);
  border-radius: 10px;
  background: linear-gradient(180deg, #ffffff, #fbfdff);
  transition: box-shadow .18s ease, transform .12s ease;
  font-size: 1rem;
  cursor: pointer;
}

select:hover {
  box-shadow: 0 4px 12px rgba(15,30,60,0.08);
}

select:focus {
  outline: 2px solid rgba(108, 193, 255, 0.4);
  outline-offset: 2px;
}

.btn-update:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

@media (prefers-reduced-motion: reduce){
  .main-content, .profile-form-container, .profile-icon img{ animation:none !important; transition:none !important }
}
</style>
