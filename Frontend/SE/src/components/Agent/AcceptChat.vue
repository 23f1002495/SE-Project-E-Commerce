<template>
  <div class="accept-chat-page">
    <AgentNavbar />

    <div class="dashboard-content">
      <div class="dashboard-header">Customer Service Dashboard</div>

      <!-- Tabs for different chat categories -->
      <div class="chat-tabs">
        <button 
          class="tab-btn" 
          :class="{ active: activeTab === 'to-accept' }"
          @click="switchTab('to-accept')"
        >
          Chats to Accept
          <span v-if="chatsToAccept.length > 0" class="badge">{{ chatsToAccept.length }}</span>
        </button>
        <button 
          class="tab-btn" 
          :class="{ active: activeTab === 'assigned' }"
          @click="switchTab('assigned')"
        >
          Assigned Chats
          <span v-if="assignedChats.length > 0" class="badge">{{ assignedChats.length }}</span>
        </button>
        <button 
          class="tab-btn" 
          :class="{ active: activeTab === 'completed' }"
          @click="switchTab('completed')"
        >
          Completed Chats
          <span v-if="completedChats.length > 0" class="badge">{{ completedChats.length }}</span>
        </button>
      </div>

      <!-- Chats to Accept Tab -->
      <div v-if="activeTab === 'to-accept'" class="chat-section">
        <h3>Chats to Accept</h3>
        <div v-if="loading" class="status-message">Loading chats...</div>
        <div v-else-if="error" class="status-message error">{{ error }}</div>
        <div v-else-if="!chatsToAccept.length" class="status-message">No chats waiting right now.</div>

        <div class="chat-card" v-for="chat in chatsToAccept" :key="chat.sessionId">
          <div class="chat-info">
            <h4>{{ chat.customerName || 'Customer' }}</h4>
            <p>{{ chat.topic || 'General inquiry' }}</p>
            <p v-if="chat.summaryText" class="summary-line">
              {{ chat.summaryText }}
            </p>
            <template v-else-if="chat.summary">
              <p v-if="chat.summary.issue" class="summary-line"><strong>Issue:</strong> {{ chat.summary.issue }}</p>
              <p v-if="chat.summary.recentMessages?.length" class="summary-line">
                <strong>Recent:</strong> {{ chat.summary.recentMessages.join(' / ') }}
              </p>
            </template>
            <p v-if="chat.latest" class="latest-message">{{ chat.latest }}</p>
          </div>
          <button class="accept-btn" @click="acceptChat(chat)" :disabled="accepting[chat.sessionId]">
            {{ accepting[chat.sessionId] ? 'Assigning...' : 'Accept Chat' }}
          </button>
        </div>
      </div>

      <!-- Assigned Chats Tab -->
      <div v-if="activeTab === 'assigned'" class="chat-section">
        <h3>My Assigned Chats</h3>
        <div v-if="loading" class="status-message">Loading chats...</div>
        <div v-else-if="error" class="status-message error">{{ error }}</div>
        <div v-else-if="!assignedChats.length" class="status-message">You don't have any assigned chats.</div>

        <div class="chat-card" v-for="chat in assignedChats" :key="chat.sessionId">
          <div class="chat-info">
            <h4>{{ chat.customerName || 'Customer' }}</h4>
            <p>{{ chat.topic || 'General inquiry' }}</p>
            <p v-if="chat.summaryText" class="summary-line">
              {{ chat.summaryText }}
            </p>
            <p v-if="chat.latest" class="latest-message">{{ chat.latest }}</p>
            <p class="status-badge assigned">Status: {{ chat.status || 'assigned' }}</p>
          </div>
          <button class="open-btn" @click="openChat(chat)">
            Open Chat
          </button>
        </div>
      </div>

      <!-- Completed Chats Tab -->
      <div v-if="activeTab === 'completed'" class="chat-section">
        <h3>My Completed Chats</h3>
        <div v-if="loading" class="status-message">Loading chats...</div>
        <div v-else-if="error" class="status-message error">{{ error }}</div>
        <div v-else-if="!completedChats.length" class="status-message">You haven't completed any chats yet.</div>

        <div class="chat-card" v-for="chat in completedChats" :key="chat.sessionId">
          <div class="chat-info">
            <h4>{{ chat.customerName || 'Customer' }}</h4>
            <p>{{ chat.topic || 'General inquiry' }}</p>
            <p v-if="chat.summaryText" class="summary-line">
              {{ chat.summaryText }}
            </p>
            <p v-if="chat.latest" class="latest-message">{{ chat.latest }}</p>
            <p v-if="chat.rating" class="rating-info">Rating: {{ chat.rating }}/5</p>
            <p class="status-badge completed">Status: Completed</p>
          </div>
          <button class="view-btn" @click="openChat(chat)">
            View Chat
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import AgentNavbar from "../NavBars/AgentNavbar.vue";
import { useAuthStore } from "../../stores/auth";

const API_BASE = import.meta.env.VITE_API_BASE || '';

export default {
  name: "AcceptChat",
  components: {
    AgentNavbar,
  },
  data() {
    const authStore = useAuthStore();
    return {
      authStore,
      activeTab: 'to-accept',
      chatsToAccept: [],
      assignedChats: [],
      completedChats: [],
      loading: false,
      error: "",
      accepting: {},
    };
  },
  computed: {
    agentId() {
      return this.authStore.user?.role === "agent" ? this.authStore.user.id : null;
    },
  },
  mounted() {
    this.fetchAllChats();
    // Refresh every 10 seconds
    this.refreshInterval = setInterval(() => {
      this.fetchAllChats();
    }, 10000);
  },
  beforeUnmount() {
    if (this.refreshInterval) {
      clearInterval(this.refreshInterval);
    }
  },
  methods: {
    switchTab(tab) {
      this.activeTab = tab;
      this.fetchAllChats();
    },
    async fetchAllChats() {
      this.loading = true;
      this.error = "";
      try {
        // Fetch all three categories in parallel
        const [toAcceptRes, assignedRes, completedRes] = await Promise.all([
          fetch(`${API_BASE}/api/live-chat/agent/chats/to-accept`, {
            headers: this.authStore.authHeader || {},
          }),
          fetch(`${API_BASE}/api/live-chat/agent/chats/assigned`, {
            headers: this.authStore.authHeader || {},
          }),
          fetch(`${API_BASE}/api/live-chat/agent/chats/completed`, {
            headers: this.authStore.authHeader || {},
          }),
        ]);

        if (!toAcceptRes.ok) {
          const payload = await toAcceptRes.json().catch(() => ({}));
          throw new Error(payload.error || payload.message || "Unable to load chats to accept");
        }
        if (!assignedRes.ok) {
          const payload = await assignedRes.json().catch(() => ({}));
          throw new Error(payload.error || payload.message || "Unable to load assigned chats");
        }
        if (!completedRes.ok) {
          const payload = await completedRes.json().catch(() => ({}));
          throw new Error(payload.error || payload.message || "Unable to load completed chats");
        }

        const toAcceptPayload = await toAcceptRes.json();
        const assignedPayload = await assignedRes.json();
        const completedPayload = await completedRes.json();

        this.chatsToAccept = toAcceptPayload.incoming || [];
        this.assignedChats = assignedPayload.assigned || [];
        this.completedChats = completedPayload.completed || [];
      } catch (err) {
        this.error = err instanceof Error ? err.message : "Failed to load chats";
      } finally {
        this.loading = false;
      }
    },
    async acceptChat(chat) {
      if (!this.agentId) {
        this.error = "Agent ID missing. Please sign in as an agent.";
        return;
      }
      this.accepting = { ...this.accepting, [chat.sessionId]: true };
      try {
        const response = await fetch(`${API_BASE}/api/live-chat/agent/accept`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...this.authStore.authHeader,
          },
          body: JSON.stringify({ sessionId: chat.sessionId, agentId: this.agentId }),
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.error || payload.message || "Unable to accept chat");
        }
        // Refresh chats after accepting
        await this.fetchAllChats();
        // Switch to assigned tab and open the chat
        this.activeTab = 'assigned';
        this.$router.push({
          name: "agent-chat",
          query: { chatId: chat.sessionId },
        });
      } catch (err) {
        this.error = err instanceof Error ? err.message : "Failed to accept chat";
      } finally {
        const { [chat.sessionId]: _removed, ...rest } = this.accepting;
        this.accepting = rest;
      }
    },
    openChat(chat) {
      this.$router.push({
        name: "agent-chat",
        query: { chatId: chat.sessionId },
      });
    },
  },
};
</script>

<style scoped>
.accept-chat-page {
  min-height: 100vh;
  font-family: "Inter", sans-serif;
}

.dashboard-header {
  background-color: rgb(176, 128, 212, 0.7);
  color: rgb(238, 212, 242);
  font-weight: 600;
  font-size: 1.25rem;
  padding: 1rem;
  border-radius: 6px 6px 0 0;
}

.dashboard-content {
  margin: 2rem auto;
  padding: 2rem;
  width: 90%;
  border-radius: 20px;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05);
}

.chat-tabs {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1.5rem;
  border-bottom: 2px solid rgba(0, 0, 0, 0.1);
}

.tab-btn {
  background: transparent;
  border: none;
  padding: 0.75rem 1.5rem;
  font-weight: 500;
  cursor: pointer;
  color: #6b7280;
  border-bottom: 3px solid transparent;
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  transition: all 0.2s ease;
}

.tab-btn:hover {
  color: #2563eb;
  background: rgba(37, 99, 235, 0.05);
}

.tab-btn.active {
  color: #2563eb;
  border-bottom-color: #2563eb;
  font-weight: 600;
}

.tab-btn .badge {
  background: #2563eb;
  color: white;
  border-radius: 12px;
  padding: 0.125rem 0.5rem;
  font-size: 0.75rem;
  font-weight: 600;
}

.chat-section {
  background: rgb(255, 255, 255, 0.5);
  padding: 1.5rem;
  border-radius: 8px;
}

.chat-section h3 {
  margin-top: 0;
  margin-bottom: 1rem;
  color: #1f2937;
}

.status-message {
  margin-top: 1rem;
  color: #4b5563;
}

.status-message.error {
  color: #dc2626;
}

.chat-card {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: rgb(255, 255, 255, 0.8);
  border-radius: 8px;
  padding: 1rem 1.5rem;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  margin-top: 1rem;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.chat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.15);
}

.chat-info {
  flex: 1;
}

.chat-info h4 {
  margin: 0 0 0.5rem 0;
  color: #1f2937;
  font-size: 1.1rem;
}

.chat-info p {
  margin: 0.25rem 0;
  color: #4b5563;
  font-size: 0.9rem;
}

.summary-line {
  margin: 0.25rem 0;
  color: #4b5563;
  font-size: 0.9rem;
}

.latest-message {
  font-style: italic;
  color: #6b7280;
  margin-top: 0.5rem;
}

.status-badge {
  display: inline-block;
  padding: 0.25rem 0.75rem;
  border-radius: 12px;
  font-size: 0.75rem;
  font-weight: 600;
  margin-top: 0.5rem;
}

.status-badge.assigned {
  background: #dbeafe;
  color: #1e40af;
}

.status-badge.completed {
  background: #d1fae5;
  color: #065f46;
}

.rating-info {
  color: #f59e0b;
  font-weight: 600;
  margin-top: 0.5rem;
}

.accept-btn, .open-btn, .view-btn {
  background-color: #2563eb;
  color: white;
  border: none;
  padding: 0.5rem 1.25rem;
  border-radius: 6px;
  font-weight: 500;
  cursor: pointer;
  text-decoration: none;
  transition: background-color 0.2s ease;
}

.accept-btn:hover, .open-btn:hover, .view-btn:hover {
  background-color: #1e40af;
}

.accept-btn:disabled {
  background-color: #9ca3af;
  cursor: not-allowed;
}

.open-btn {
  background-color: #059669;
}

.open-btn:hover {
  background-color: #047857;
}

.view-btn {
  background-color: #6b7280;
}

.view-btn:hover {
  background-color: #4b5563;
}
</style>
