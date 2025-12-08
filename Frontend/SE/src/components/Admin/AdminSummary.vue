<template>
  <div class="admin-summary">
    <AdminNavbar />
    <div class="summary-inner">
      <section class="main">
        <h2>Admin Summary</h2>

        <p v-if="summaryLoading" class="summary-status">Loading summary…</p>
        <p v-else-if="summaryError" class="summary-status error">{{ summaryError }}</p>

        <div class="metrics">
          <div class="metric">
            <div class="num">{{ answeredChats }}</div>
            <div class="label">Answered chats</div>
          </div>
          <div class="metric">
            <div class="num pending">{{ pendingChats }}</div>
            <div class="label">Pending chats</div>
          </div>
          <div class="metric">
            <div class="num small">{{ avgWaiting }}s</div>
            <div class="label">Avg waiting time</div>
          </div>
          <div class="metric">
            <div class="num small">{{ avgHandling }}s</div>
            <div class="label">Avg handling time</div>
          </div>
        </div>

        <div class="large-panel">
          <div class="panel-left">
            <h3>This week — chat volumes</h3>
            <div class="bars">
              <div v-for="(v, i) in weekVolumes" :key="i" class="bar-col">
                <div class="bar" :style="{ height: (v * 1.6) + 'px' }"></div>
                <div class="day">{{ days[i] }}</div>
              </div>
            </div>
          </div>

          <div class="panel-right">
            <h3>Today's satisfaction</h3>
            <div class="satisfaction">
              <div class="gauge">
                <svg viewBox="0 0 100 50" class="gauge-arc">
                  <defs>
                    <linearGradient id="grad1" x1="0%" y1="0%" x2="100%" y2="0%">
                      <stop offset="0%" stop-color="#6cc1ff" />
                      <stop offset="100%" stop-color="#6ef1c6" />
                    </linearGradient>
                  </defs>

                  <path d="M5 50 A45 45 0 0 1 95 50" stroke="#dbe7f3" stroke-width="10" fill="none"
                    stroke-linecap="round" />

                  <path d="M5 50 A45 45 0 0 1 95 50" stroke="url(#grad1)" stroke-width="10" fill="none"
                    stroke-linecap="round" class="progress-arc" :style="{
                      strokeDasharray: circumference,
                      strokeDashoffset: offset,
                      visibility: showProgress ? 'visible' : 'hidden'
                    }" />

                </svg>

                <div class="gauge-center">{{ satisfaction }}%</div>
              </div>

              <div class="g-meta">Based on {{ totalRatings }} ratings today</div>
            </div>
          </div>
        </div>
      </section>

      <aside class="side">
        <div class="feedback">
          <h3>Customer feedback</h3>
          <div class="rating-list">
            <div v-for="r in ratingBucketsComputed" :key="r.star" class="rating-row">
              <div class="star">{{ r.star }}★</div>
              <div class="bar-wrap">
                <div class="bar-bg">
                  <div class="bar-fill" :style="{ width: r.pct + '%' }"></div>
                </div>
              </div>
              <div class="count">{{ r.count }}</div>
            </div>
          </div>

          <div class="best">
            <h4>Top recent 4 ratings</h4>
            <ul v-if="topReviews.length">
              <li v-for="(rev, idx) in topReviews" :key="idx" class="rev">
                <div class="rev-head"><strong>{{ rev.user }}</strong> <span class="stars">{{ rev.rating }}★</span></div>
                <div class="rev-body">{{ rev.text }}</div>
              </li>
            </ul>
            <p v-else class="note">No recent reviews yet.</p>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import AdminNavbar from '../NavBars/AdminNavbar.vue'
import { useAuthStore } from '../../stores/auth'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const makeEmptyBuckets = () => [
  { star: 5, count: 0 },
  { star: 4, count: 0 },
  { star: 3, count: 0 },
  { star: 2, count: 0 },
  { star: 1, count: 0 },
]

const answeredChats = ref(0)
const pendingChats = ref(0)
const avgWaiting = ref(0)
const avgHandling = ref(0)

const weekVolumes = ref(Array(7).fill(0))

const satisfaction = ref(0)

const circumference = 141.3  // arc length for 180°
const showProgress = computed(() => satisfaction.value > 0)
const offset = computed(() => {
  return circumference - (satisfaction.value / 100) * circumference
})


const summaryLoading = ref(false)
const summaryError = ref('')

const totalRatings = ref(0)
const ratingBuckets = ref(makeEmptyBuckets())

const topReviews = ref([])

const maxBucket = computed(() => Math.max(0, ...ratingBuckets.value.map((r) => r.count)))
const ratingBucketsComputed = computed(() =>
  ratingBuckets.value.map((r) => ({
    ...r,
    pct: Math.round((r.count / Math.max(maxBucket.value, 1)) * 100),
  })),
)

const resetSummaryValues = () => {
  answeredChats.value = 0
  pendingChats.value = 0
  avgWaiting.value = 0
  avgHandling.value = 0
  weekVolumes.value = Array(7).fill(0)
  satisfaction.value = 0
  totalRatings.value = 0
  ratingBuckets.value = makeEmptyBuckets()
  topReviews.value = []
}

const fetchSummary = async () => {
  if (!isAdmin.value) {
    resetSummaryValues()
    summaryError.value = 'Sign in as an administrator to view the summary.'
    return
  }
  summaryLoading.value = true
  summaryError.value = ''
  try {
    const response = await fetch(`${API_BASE}/api/admin/summary`, {
      headers: {
        'Content-Type': 'application/json',
        ...auth.authHeader,
      },
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.message || 'Unable to load admin summary.')
    }
    const payload = await response.json()

    const metrics = payload?.metrics ?? {}
    answeredChats.value = Number(metrics.answered_chats ?? 0)
    pendingChats.value = Number(metrics.pending_chats ?? 0)
    avgWaiting.value = Math.round(metrics.avg_waiting_time_seconds ?? 0)
    avgHandling.value = Math.round(metrics.avg_handling_time_seconds ?? 0)

    const chartVolume = payload?.charts?.weekly_chat_volume
    if (Array.isArray(chartVolume) && chartVolume.length === 7) {
      weekVolumes.value = chartVolume.map((value) => Number(value) || 0)
    } else {
      weekVolumes.value = Array(7).fill(0)
    }

    const satisfactionData = payload?.satisfaction ?? {}
    satisfaction.value = Math.round(satisfactionData.score ?? 0)
    totalRatings.value = Number(satisfactionData.total_ratings ?? 0)

    const buckets = payload?.feedback?.rating_buckets
    ratingBuckets.value = Array.isArray(buckets) && buckets.length
      ? buckets
        .map((bucket) => ({
          star: Number(bucket.star) || 0,
          count: Number(bucket.count) || 0,
        }))
        .sort((a, b) => b.star - a.star)
      : makeEmptyBuckets()

    const reviews = payload?.feedback?.top_reviews
    topReviews.value = Array.isArray(reviews)
      ? reviews.map((review) => ({
        user: review.user || 'Customer',
        rating: Number(review.rating ?? 0),
        text: review.text || '',
      }))
      : []
  } catch (err) {
    resetSummaryValues()
    summaryError.value = err instanceof Error ? err.message : 'Unable to load admin summary.'
  } finally {
    summaryLoading.value = false
  }
}

watch(
  () => isAdmin.value,
  (value) => {
    if (value) {
      fetchSummary()
    } else {
      resetSummaryValues()
      summaryError.value = 'Sign in as an administrator to view the summary.'
    }
  },
  { immediate: true },
)
</script>

<style scoped>
.admin-summary {
  padding: 18px
}

.summary-inner {
  display: flex;
  gap: 20px;
  max-width: 1200px;
  margin: 12px auto
}

.main {
  flex: 1
}

.side {
  width: 340px
}

h2 {
  margin: 0 0 12px
}

.summary-status {
  margin: 8px 0;
  font-size: 0.95rem;
  color: #334155;
}

.summary-status.error {
  color: #dc2626;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin: 12px 0 18px
}

.metric {
  background: linear-gradient(180deg, #ffffff, #fbfdff);
  padding: 12px;
  border-radius: 10px;
  box-shadow: 0 10px 30px rgba(6, 12, 22, 0.06);
  text-align: center
}

.metric .num {
  font-weight: 800;
  font-size: 1.4rem
}

.metric .num.pending {
  color: #e67e22
}

.metric .num.small {
  font-size: 1rem
}

.metric .label {
  color: #556;
  margin-top: 6px;
  font-size: 0.9rem
}

.large-panel {
  display: flex;
  gap: 16px;
  margin-top: 18px
}

.panel-left,
.panel-right {
  background: linear-gradient(180deg, #fff, #fbfdff);
  padding: 14px;
  border-radius: 12px;
  box-shadow: 0 12px 30px rgba(6, 12, 22, 0.06);
  flex: 1
}

.bars {
  display: flex;
  align-items: end;
  gap: 12px;
  padding: 18px 6px 8px;
  height: 140px
}

.bar-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px
}

.bar {
  width: 28px;
  background: linear-gradient(180deg, #6cc1ff, #6ef1c6);
  border-radius: 8px
}

.day {
  font-size: 0.82rem;
  color: #556
}

.satisfaction {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.gauge {
  width: 160px;
  height: 100px;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.gauge-arc {
  width: 100%;
  height: 100%;
}

.progress-arc {
  transition: stroke-dashoffset 0.6s ease;
}

.gauge-center {
  position: absolute;
  bottom: 0;
  font-weight: 800;
  font-size: 1.25rem;
}

.g-meta {
  margin-top: 10px;
  color: #556
}

.feedback {
  background: linear-gradient(180deg, #fff, #fbfdff);
  padding: 14px;
  border-radius: 12px;
  box-shadow: 0 12px 30px rgba(6, 12, 22, 0.06)
}

.rating-list {
  display: flex;
  flex-direction: column;
  gap: 8px
}

.rating-row {
  display: flex;
  gap: 8px;
  align-items: center
}

.star {
  width: 48px;
  font-weight: 700
}

.bar-wrap {
  flex: 1
}

.bar-bg {
  height: 10px;
  background: #f1f5f8;
  border-radius: 8px;
  overflow: hidden
}

.bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #60b8ff, #5fe6b4)
}

.count {
  width: 48px;
  text-align: right;
  font-weight: 700
}

.best ul {
  list-style: none;
  padding: 0;
  margin: 8px 0 0
}

.rev {
  padding: 8px;
  border-radius: 8px;
  background: rgba(250, 250, 255, 0.6);
  margin-bottom: 8px
}

.rev-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px
}

.rev-body {
  color: #333;
  margin-top: 6px
}

@media (max-width:920px) {
  .summary-inner {
    flex-direction: column
  }

  .side {
    width: 100%
  }

  .metrics {
    grid-template-columns: repeat(2, 1fr)
  }
}
</style>