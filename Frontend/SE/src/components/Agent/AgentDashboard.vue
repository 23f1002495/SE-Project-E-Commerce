<template>
  <div class="agent-dashboard-page">
    <AgentNavbar />

    <div class="dashboard-content">
      <div class="dashboard-header">Agent Dashboard</div>

      <div class="incoming-tickets">
        <h3>Customer Service Tickets</h3>

        <div v-if="loading" class="status-message">Loading dashboard...</div>
        <div v-else-if="error" class="status-message error">{{ error }}</div>
        <template v-else>
          <div class="metrics" v-if="displayMetrics">
            <div class="metric-card">
              <span class="metric-label">Assigned</span>
              <span class="metric-value">{{ displayMetrics.total_assigned }}</span>
            </div>
            <div class="metric-card">
              <span class="metric-label">Open</span>
              <span class="metric-value">{{ displayMetrics.open_tickets }}</span>
            </div>
            <div class="metric-card">
              <span class="metric-label">In Progress</span>
              <span class="metric-value">{{ displayMetrics.in_progress }}</span>
            </div>
            <div class="metric-card">
              <span class="metric-label">Resolved</span>
              <span class="metric-value">{{ displayMetrics.resolved }}</span>
            </div>
          </div>

          <table class="tickets-table" v-if="filteredTickets.length">
          <thead>
            <tr>
              <th>Ticket ID</th>
              <th>Customer Name</th>
              <th>Issue</th>
              <th>Status</th>
              <th>Created At</th>
                <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="ticket in filteredTickets" :key="ticket.ticket_id">
              <td>#{{ ticket.ticket_id.toString().padStart(6, "0") }}</td>
                <td>
                  <router-link
                    :to="{ name: 'customer-info', params: { id: ticket.customer_id } }"
                    class="customer-link"
                  >
                    {{ ticket.customer_name || 'Customer #' + ticket.customer_id }}
                  </router-link>
                </td>
                <td>{{ ticket.title || ticket.subject || '—' }}</td>
              <td>
                  <span class="status" :class="formatStatus(ticket.status)">
                  {{ ticket.status }}
                </span>
              </td>
                <td>{{ formatDate(ticket.created_at) }}</td>
                <td class="actions-cell">
                  <button
                    v-if="canAccept(ticket)"
                    class="ticket-action-btn accept"
                    :disabled="isActionBusy(ticket.ticket_id)"
                    @click="acceptTicket(ticket)"
                  >
                    {{ isActionBusy(ticket.ticket_id) ? 'Accepting…' : 'Accept' }}
                  </button>
                  <button
                    v-else-if="canClose(ticket)"
                    class="ticket-action-btn close"
                    :disabled="isActionBusy(ticket.ticket_id)"
                    @click="closeTicket(ticket)"
                  >
                    {{ isActionBusy(ticket.ticket_id) ? 'Closing…' : 'Close' }}
                  </button>
                  <span v-else class="ticket-tag">
                    <template v-if="ticket.assigned_agent_id">
                      <template v-if="ticket.assigned_agent_id === agentId">
                        {{ ticket.status && ticket.status.toLowerCase() === 'closed' ? 'Closed' : 'In progress' }}
                      </template>
                      <template v-else>
                        Assigned to {{ ticket.assigned_agent_name || ('Agent #' + ticket.assigned_agent_id) }}
                      </template>
                    </template>
                    <template v-else>
                      Awaiting assignment
                    </template>
                  </span>
                </td>
            </tr>
          </tbody>
        </table>
          <div v-else-if="searchQuery" class="status-message">
            No tickets found matching "{{ searchQuery }}"
          </div>
          <div v-else class="status-message">No tickets available.</div>
        </template>
      </div>
    </div>
  </div>
</template>

<script>
import AgentNavbar from "../NavBars/AgentNavbar.vue";
import { useAuthStore } from "../../stores/auth";

const API_BASE = import.meta.env.VITE_API_BASE || '';

export default {
  name: "AgentDashboard",
  components: {
    AgentNavbar,
  },
  data() {
    const authStore = useAuthStore();
    return {
      authStore,
      tickets: [],
      metrics: null,
      loading: false,
      error: "",
      actionBusy: {},
    };
  },
  computed: {
    agentId() {
      return this.authStore.user?.role === "agent" ? this.authStore.user.id : null;
    },
    searchQuery() {
      return (this.$route && this.$route.query && this.$route.query.search) 
        ? String(this.$route.query.search).trim() 
        : '';
    },
    filteredTickets() {
      const search = this.searchQuery;
      if (!search) {
        return this.tickets;
      }
      const searchLower = search.toLowerCase();
      return this.tickets.filter(ticket => {
        const subject = (ticket.subject || '').toLowerCase();
        const title = (ticket.title || '').toLowerCase();
        const customerName = (ticket.customer_name || '').toLowerCase();
        return subject.includes(searchLower) || 
               title.includes(searchLower) || 
               customerName.includes(searchLower);
      });
    },
    displayMetrics() {
      const base = {
        total_assigned: 0,
        open_tickets: 0,
        in_progress: 0,
        resolved: 0,
        pending: 0,
      };

      const derived = this.tickets.reduce((acc, ticket) => {
        const normalized = this.normalizeStatus(ticket.status);
        const isMine = ticket.assigned_agent_id === this.agentId;

        if (isMine) {
          acc.total_assigned += 1;
          if (normalized === "in progress" || normalized === "pending") {
            acc.in_progress += 1;
          } else if (normalized === "open") {
            acc.pending += 1;
          } else if (normalized === "resolved" || normalized === "closed") {
            acc.resolved += 1;
          }
        }

        if (
          !ticket.assigned_agent_id &&
          (normalized === "open" ||
            normalized === "pending" ||
            normalized === "in progress" ||
            normalized === "")
        ) {
          acc.open_tickets += 1;
        }

        return acc;
      }, { ...base });

      return {
        ...base,
        ...(this.metrics || {}),
        ...derived,
      };
    },
  },
  mounted() {
    this.fetchDashboard();
    // Watch for search query changes
    if (this.$route) {
      this.$watch(
        () => this.$route.query.search,
        () => {
          this.fetchDashboard();
        }
      );
    }
  },
  methods: {
    formatDate(timestamp) {
      if (!timestamp) return "—";
      try {
        // Format in IST timezone (Asia/Kolkata)
        return new Date(timestamp).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' });
      } catch {
        return timestamp;
      }
    },
    formatStatus(status) {
      return status ? status.toLowerCase().replace(/\s+/g, "-") : "";
    },
    normalizeStatus(status) {
      return (status || "")
        .toString()
        .trim()
        .toLowerCase()
        .replace(/[\s_-]+/g, " ");
    },
    canAccept(ticket) {
      const status = this.normalizeStatus(ticket.status);
      return !ticket.assigned_agent_id && status === "open";
    },
    canClose(ticket) {
      if (ticket.assigned_agent_id !== this.agentId) {
        return false;
      }
      const status = this.normalizeStatus(ticket.status);
      return status === "pending" || status === "in progress";
    },
    isActionBusy(ticketId) {
      return !!this.actionBusy[ticketId];
    },
    async fetchDashboard() {
      const agentId = this.agentId;
      if (!agentId) {
        this.error = "Agent ID missing. Please sign in as an agent.";
        return;
      }
      this.loading = true;
      this.error = "";
      try {
        const search = (this.$route && this.$route.query && this.$route.query.search) 
          ? String(this.$route.query.search) 
          : '';
        const searchParam = search ? `&search=${encodeURIComponent(search)}` : '';
        const headers = {
          'Content-Type': 'application/json',
        };
        if (this.authStore && this.authStore.authHeader) {
          Object.assign(headers, this.authStore.authHeader);
        }
        const response = await fetch(`${API_BASE}/api/agent/dashboard?agent_id=${agentId}${searchParam}`, {
          headers,
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.message || "Unable to load dashboard");
        }
        const payload = await response.json();
        this.tickets = payload.tickets || [];
        this.metrics = payload.metrics || null;
      } catch (err) {
        this.error = err instanceof Error ? err.message : "Failed to load dashboard";
      } finally {
        this.loading = false;
      }
    },
    setActionBusy(ticketId, state) {
      this.actionBusy = {
        ...this.actionBusy,
        [ticketId]: state,
      };
    },
    clearActionBusy(ticketId) {
      const next = { ...this.actionBusy };
      delete next[ticketId];
      this.actionBusy = next;
    },
    async acceptTicket(ticket) {
      if (!this.agentId || this.isActionBusy(ticket.ticket_id)) return;
      this.setActionBusy(ticket.ticket_id, true);
      this.error = "";
      try {
        const headers = {
          "Content-Type": "application/json",
        };
        if (this.authStore && this.authStore.authHeader) {
          Object.assign(headers, this.authStore.authHeader);
        }
        const response = await fetch(
          `${API_BASE}/api/agent/tickets/${ticket.ticket_id}/accept`,
          {
            method: "POST",
            headers,
            body: JSON.stringify({ agent_id: this.agentId }),
          }
        );
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(payload.message || "Unable to accept ticket.");
        }
        await this.fetchDashboard();
      } catch (err) {
        this.error =
          err instanceof Error ? err.message : "Failed to accept ticket.";
      } finally {
        this.clearActionBusy(ticket.ticket_id);
      }
    },
    async closeTicket(ticket) {
      if (!this.agentId || this.isActionBusy(ticket.ticket_id)) return;
      this.setActionBusy(ticket.ticket_id, true);
      this.error = "";
      try {
        const headers = {
          "Content-Type": "application/json",
        };
        if (this.authStore && this.authStore.authHeader) {
          Object.assign(headers, this.authStore.authHeader);
        }
        const response = await fetch(
          `${API_BASE}/api/agent/tickets/${ticket.ticket_id}/close`,
          {
            method: "POST",
            headers,
            body: JSON.stringify({ agent_id: this.agentId }),
          }
        );
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(payload.message || "Unable to close ticket.");
        }
        await this.fetchDashboard();
      } catch (err) {
        this.error =
          err instanceof Error ? err.message : "Failed to close ticket.";
      } finally {
        this.clearActionBusy(ticket.ticket_id);
      }
    },
  },
};
</script>

<style scoped>
.agent-dashboard-page {
  min-height: 100vh;
  font-family: "Inter", sans-serif;
}

.dashboard-header {
  background-color: rgba(79, 81, 246, 0.6);
  color: rgb(240, 191, 159);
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

.incoming-tickets {
  background: rgba(255, 255, 255, 0.5);
  padding: 1.5rem;
  border-radius: 8px;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.metric-card {
  background: rgba(243, 242, 248, 0.7);
  border-radius: 10px;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.metric-label {
  font-size: 0.85rem;
  color: #4b5563;
}

.metric-value {
  font-size: 1.5rem;
  font-weight: 600;
  color: #1d4ed8;
}

.tickets-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  margin-top: 1rem;
}

.tickets-table th {
  background-color: rgba(243, 242, 248, 0.7);
  padding: 12px;
  color: #444;
  font-weight: 600;
  font-size: 0.95rem;
  border-radius: 6px;
}

.tickets-table td {
  padding: 10px 12px;
  border-bottom: 1px solid #eee;
  font-size: 0.95rem;
}

.actions-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 160px;
}

.ticket-action-btn {
  border: none;
  border-radius: 8px;
  padding: 8px 14px;
  font-weight: 600;
  cursor: pointer;
  color: #fff;
  transition: transform 0.15s ease, box-shadow 0.15s ease, opacity 0.2s ease;
}

.ticket-action-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 8px 16px rgba(15, 23, 42, 0.12);
}

.ticket-action-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  box-shadow: none;
}

.ticket-action-btn.accept {
  background: linear-gradient(135deg, #10b981, #22d3ee);
}

.ticket-action-btn.close {
  background: linear-gradient(135deg, #f97316, #ef4444);
}

.ticket-tag {
  font-size: 0.9rem;
  color: #475569;
  font-weight: 500;
}

.customer-link {
  color: #2563eb;
  text-decoration: none;
  font-weight: 600;
}

.customer-link:hover {
  text-decoration: underline;
}

.status {
  padding: 5px 10px;
  border-radius: 12px;
  font-weight: 500;
  font-size: 0.85rem;
}

.status.pending {
  background-color: #fff4c4;
  color: #8c6d00;
}

.status.resolved {
  background-color: #d1ffe0;
  color: #0b6b2a;
}

.status.in-review {
  background-color: #dbe9ff;
  color: #1d4ed8;
}

.status-message {
  margin-top: 1rem;
  color: #4b5563;
}

.status-message.error {
  color: #dc2626;
}
</style>
