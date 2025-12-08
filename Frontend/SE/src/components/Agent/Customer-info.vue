<template>
    <div class="customer-info-page">
        <AgentNavbar />

        <div class="info-dashboard">
            <div class="header-bar">Customer Service Dashboard</div>

            <!-- Tabs -->
            <div class="tab-buttons">
                <button class="tab-btn" :class="{ active: activeTab === 'orders' }" @click="activeTab = 'orders'">
                    Order History
                </button>

                <button class="tab-btn" :class="{ active: activeTab === 'account' }" @click="activeTab = 'account'">
                    Account Info
                </button>

                <button class="tab-btn" :class="{ active: activeTab === 'tickets' }" @click="activeTab = 'tickets'">
                    Ticket History
                </button>
            </div>

            <div class="tab-content">
                <div v-if="loading" class="status-text">Loading customer information…</div>
                <div v-else-if="error" class="status-text error">{{ error }}</div>
                <div v-else-if="!hasCustomerId" class="status-text">Select a customer from the ticket or dashboard view to inspect details.</div>
                <div v-else-if="!customer" class="status-text">Customer details unavailable.</div>
                <template v-else>
                <!-- Order History -->
                <div v-if="activeTab === 'orders'">
                    <div v-if="!orderCards.length" class="status-text muted">No orders found for this customer.</div>
                    <div 
                        v-for="(order, index) in orderCards" 
                        :key="order.orderId || index" 
                        class="order-card-container"
                        :class="{ expanded: expandedOrderId === order.orderId }"
                    >
                        <div 
                            class="order-card-header"
                            @click="toggleOrder(order.orderId)"
                            role="button"
                            tabindex="0"
                            @keydown.enter.prevent="toggleOrder(order.orderId)"
                            @keydown.space.prevent="toggleOrder(order.orderId)"
                        >
                            <div class="order-header-left">
                                <div class="order-id-display">Order #{{ order.orderId }}</div>
                                <div class="order-date">{{ formatDateTime(order.orderDate) }}</div>
                        </div>
                            <div class="order-header-right">
                                <div class="order-total">₹{{ formatCurrency(order.total) }}</div>
                                <div class="order-chevron" :class="{ open: expandedOrderId === order.orderId }"></div>
                            </div>
                        </div>
                        <transition name="order-expand">
                            <div v-if="expandedOrderId === order.orderId" class="order-card-details" @click.stop>
                                <div class="order-summary">
                                    <div class="summary-row">
                                        <span class="summary-label">Order Date:</span>
                                        <span class="summary-value">{{ formatDateTime(order.orderDate) }}</span>
                                    </div>
                                    <div class="summary-row" v-if="order.deliveryDate">
                                        <span class="summary-label">Delivery Date:</span>
                                        <span class="summary-value">{{ formatDateTime(order.deliveryDate) }}</span>
                                    </div>
                                    <div class="summary-row">
                                        <span class="summary-label">Shipping Address:</span>
                                        <span class="summary-value">{{ order.shippingAddress || 'N/A' }}</span>
                                    </div>
                                    <div class="summary-row">
                                        <span class="summary-label">Total Amount:</span>
                                        <span class="summary-value">₹{{ formatCurrency(order.total) }}</span>
                                    </div>
                                </div>
                                <div class="order-items-section">
                                    <h4 class="items-title">Order Items ({{ order.items.length }})</h4>
                                    <div class="order-items-list">
                                        <div 
                                            v-for="(item, itemIndex) in order.items" 
                                            :key="item.orderProductId || itemIndex"
                                            class="order-item-card"
                                        >
                                            <div class="item-image-container">
                                                <img 
                                                    :src="getItemImage(item)" 
                                                    :alt="item.productName || 'Product'" 
                                                    class="item-image"
                                                    @error="(e) => { e.target.src = placeholderImage }"
                                                />
                                            </div>
                                            <div class="item-details">
                                                <h5 class="item-name">{{ item.productName || `Product #${item.productId}` }}</h5>
                                                <div class="item-meta">
                                                    <span class="item-meta-label">Quantity:</span>
                                                    <span class="item-meta-value">{{ item.qty }}</span>
                                                </div>
                                                <div class="item-meta">
                                                    <span class="item-meta-label">Unit Price:</span>
                                                    <span class="item-meta-value">₹{{ formatCurrency(item.unitPrice) }}</span>
                                                </div>
                                                <div class="item-meta">
                                                    <span class="item-meta-label">Total:</span>
                                                    <span class="item-meta-value">₹{{ formatCurrency(item.totalAmount) }}</span>
                                                </div>
                                                <div class="item-meta" v-if="item.lineStatus">
                                                    <span class="item-meta-label">Item Status:</span>
                                                    <span class="item-status-badge" :class="['status', item.lineStatus.toLowerCase().replace(/ /g, '-')]">
                                                        {{ formatStatusLabel(item.lineStatus) }}
                            </span>
                        </div>
                                                <div class="item-meta" v-if="item.cancelledAt">
                                                    <span class="item-meta-label">Cancelled At:</span>
                                                    <span class="item-meta-value">{{ formatDateTime(item.cancelledAt) }}</span>
                                                </div>
                                                <div class="item-meta" v-if="item.returnedAt">
                                                    <span class="item-meta-label">Returned At:</span>
                                                    <span class="item-meta-value">{{ formatDateTime(item.returnedAt) }}</span>
                                                </div>
                                                <div v-if="item.refundStatus || item.refundAmount" class="refund-section">
                                                    <div class="refund-title">Refund Information</div>
                                                    <div class="item-meta" v-if="item.refundStatus">
                                                        <span class="item-meta-label">Refund Status:</span>
                                                        <span class="refund-status-badge" :class="['status', item.refundStatus.toLowerCase().replace(/ /g, '-')]">
                                                            {{ formatStatusLabel(item.refundStatus) }}
                                                        </span>
                                                    </div>
                                                    <div class="item-meta" v-if="item.refundAmount">
                                                        <span class="item-meta-label">Refund Amount:</span>
                                                        <span class="item-meta-value refund-amount">₹{{ formatCurrency(item.refundAmount) }}</span>
                                                    </div>
                                                    <div class="item-meta" v-if="item.refundRequestedAt">
                                                        <span class="item-meta-label">Refund Requested At:</span>
                                                        <span class="item-meta-value">{{ formatDateTime(item.refundRequestedAt) }}</span>
                                                    </div>
                                                    <div class="item-meta" v-if="item.refundDate">
                                                        <span class="item-meta-label">Refund Date:</span>
                                                        <span class="item-meta-value">{{ formatDateTime(item.refundDate) }}</span>
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </transition>
                    </div>
                </div>

                <!-- Account Info -->
                <div v-if="activeTab === 'account'" class="account-section">
                    <h3>Customer Account Details</h3>
                    <div v-if="formattedCustomer">
                        <p><strong>Name:</strong> {{ formattedCustomer.name }}</p>
                        <p><strong>Email:</strong> {{ formattedCustomer.email }}</p>
                        <p><strong>Address:</strong> {{ formattedCustomer.address }}</p>
                        <p><strong>Joined On:</strong> {{ formattedCustomer.joined }}</p>
                    </div>
                    <div v-else class="status-text">Customer profile unavailable.</div>
                </div>

                <!-- Ticket History -->
                <div v-if="activeTab === 'tickets'" class="ticket-section">
                    <h3 class="section-title">Customer Ticket History</h3>
                    <div v-if="!ticketList.length" class="status-text">No tickets logged yet.</div>
                    <ul v-else class="ticket-list">
                        <li v-for="ticket in ticketList" :key="ticket.id" class="ticket-item">
                            <button type="button" class="ticket-header" @click="toggleTicket(ticket.id)">
                                <div>
                                    <p class="ticket-title">Ticket #{{ ticket.id }} – {{ ticket.subject }}</p>
                                    <p class="ticket-meta">{{ formatDateTime(ticket.createdAt) }}</p>
                                </div>
                                <span :class="statusClass(ticket.status)">
                                    {{ ticket.statusLabel }}
                                </span>
                            </button>
                            <transition name="accordion">
                                <div v-if="expandedTicketId === ticket.id" class="ticket-details">
                                    <p class="ticket-description">{{ ticket.description || 'No description provided.' }}</p>
                                    <div class="ticket-comments">
                                        <h4>Comments</h4>
                                        <div v-if="!ticket.comments.length" class="muted">No comments yet.</div>
                                        <ul v-else>
                                            <li v-for="comment in ticket.comments" :key="comment.comment_id" class="comment-entry">
                                                <div>
                                                    <strong>{{ comment.user_name || `User #${comment.user_id}` }}</strong>
                                                    <small>{{ formatDateTime(comment.created_at) }}</small>
                                                </div>
                                                <p>{{ comment.text }}</p>
                                            </li>
                                        </ul>
                                    </div>
                                    <template v-if="!isTicketClosed(ticket)">
                                        <div class="comment-input-wrapper">
                                            <textarea
                                                v-model="commentDraft"
                                                rows="3"
                                                placeholder="Write a comment or closing note..."
                                                class="comment-textarea"
                                            ></textarea>
                                        </div>
                                        <div class="ticket-actions">
                                            <button class="secondary" @click="submitTicketComment(ticket.id)" :disabled="commentLoading || closeLoading">
                                                {{ commentLoading ? 'Posting...' : 'Add Comment' }}
                                            </button>
                                            <button class="danger" @click="closeTicket(ticket.id)" :disabled="closeLoading || commentLoading">
                                                {{ closeLoading ? 'Closing...' : 'Close' }}
                                            </button>
                                        </div>
                                        <p v-if="ticketActionError" class="action-error">{{ ticketActionError }}</p>
                                    </template>
                                    <div v-else class="ticket-closed-note">
                                        This ticket has been closed. Comments are read-only.
                                    </div>
                                </div>
                            </transition>
                        </li>
                    </ul>
                </div>
                </template>
            </div>
        </div>
    </div>
</template>

<script setup>
import AgentNavbar from "../NavBars/AgentNavbar.vue";
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { useAuthStore } from "../../stores/auth";

const API_BASE = import.meta.env.VITE_API_BASE || '';
const placeholderImage = new URL("../../assets/1.1.png", import.meta.url).href;
const authStore = useAuthStore();
const route = useRoute();
const activeTab = ref("orders");
const loading = ref(false);
const error = ref("");
const customer = ref(null);
const orders = ref([]);
const tickets = ref([]);
const resolvedCustomerId = computed(() => route.params?.id || route.query?.id || null);

const hasCustomerId = computed(() => Boolean(resolvedCustomerId.value));

// Cache product images by product_id to avoid repeated fetches
const productImages = ref({})

async function fetchProductImage(productId) {
    if (!productId) return placeholderImage
    const key = String(productId)
    if (productImages.value[key]) return productImages.value[key]
    try {
        const res = await fetch(`${API_BASE}/api/products/${encodeURIComponent(key)}`)
        if (!res.ok) throw new Error('not ok')
        const data = await res.json()
        const img = data.images || data.image || placeholderImage
        productImages.value[key] = img
        return img
    } catch (_) {
        productImages.value[key] = placeholderImage
        return placeholderImage
    }
}

async function preloadImagesForOrders(ordersList) {
    const ids = new Set()
    for (const o of ordersList || []) {
        const list = Array.isArray(o.items) ? o.items : (Array.isArray(o.products) ? o.products : [])
        for (const it of list) {
            if (it && it.product_id != null) ids.add(String(it.product_id))
        }
    }
    await Promise.all(Array.from(ids).map((id) => fetchProductImage(id)))
}

const expandedTicketId = ref(null);
const commentDraft = ref("");
const ticketActionError = ref("");
const commentLoading = ref(false);
const closeLoading = ref(false);

const expandedOrderId = ref(null);

const toggleOrder = (orderId) => {
    if (expandedOrderId.value === orderId) {
        expandedOrderId.value = null;
    } else {
        expandedOrderId.value = orderId;
    }
};

const getItemImage = (item) => {
    // First try to use productImage (camelCase) or product_image (snake_case) from mapped item
    const productImage = item.productImage || item.product_image;
    if (productImage) {
        if (typeof productImage === 'string' && productImage.trim()) {
            return productImage.trim();
        } else if (Array.isArray(productImage) && productImage.length > 0) {
            return productImage[0];
        }
    }
    // Fallback to cached image
    const pid = item.productId != null ? String(item.productId) : (item.product_id != null ? String(item.product_id) : null);
    if (pid && productImages.value[pid]) {
        return productImages.value[pid];
    }
    // Last resort: try to fetch if we have product ID
    if (pid) {
        // Trigger async fetch but return placeholder for now
        fetchProductImage(pid).catch(() => {});
    }
    return placeholderImage;
};

const formatCurrency = (value) => {
    if (value == null) return '0.00';
    const num = Number(value);
    if (Number.isNaN(num)) return '0.00';
    return num.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
};

const orderCards = computed(() =>
    orders.value.map((order) => {
        const items = Array.isArray(order.items) ? order.items : (Array.isArray(order.products) ? order.products : []);
        // Preload images for items that have product_image from backend
        items.forEach((item) => {
            const pid = item.product_id != null ? String(item.product_id) : null;
            if (pid && item.product_image) {
                // Store the product_image from backend in cache
                if (!productImages.value[pid]) {
                    if (typeof item.product_image === 'string' && item.product_image.trim()) {
                        productImages.value[pid] = item.product_image.trim();
                    } else if (Array.isArray(item.product_image) && item.product_image.length > 0) {
                        productImages.value[pid] = item.product_image[0];
                    }
                }
            }
        });
        return {
            orderId: order.order_id || order.orderId,
            orderDate: order.order_date || order.orderDate,
            deliveryDate: order.delivery_date || order.deliveryDate,
            status: order.status || "pending",
            statusLabel: formatStatusLabel(order.status || "pending"),
            total: order.amount || order.total || 0,
            shippingAddress: order.shipping_address || order.shippingAddress,
            items: items.map((item) => {
                // If order is delivered but line_status is still pending, show delivered
                const rawLineStatus = item.line_status || item.lineStatus || 'pending';
                const orderStatus = order.status || "pending";
                const effectiveLineStatus = (orderStatus.toLowerCase() === 'delivered' && rawLineStatus === 'pending') 
                    ? 'delivered' 
                    : rawLineStatus;
                
                return {
                orderProductId: item.order_product_id || item.orderProductId,
                productId: item.product_id || item.productId,
                productName: item.product_name || item.productName,
                productImage: item.product_image || null,
                qty: item.qty || 1,
                unitPrice: item.unit_price || item.unitPrice || 0,
                discount: item.discount || 0,
                totalAmount: item.total_amount || item.totalAmount || 0,
                lineStatus: effectiveLineStatus,
                cancelledAt: item.cancelled_at || item.cancelledAt || null,
                returnedAt: item.returned_at || item.returnedAt || null,
                refundStatus: item.refund_status || item.refundStatus || null,
                refundAmount: item.refund_amount || item.refundAmount || null,
                refundRequestedAt: item.refund_requested_at || item.refundRequestedAt || null,
                refundDate: item.refund_date || item.refundDate || null,
                };
            }),
        };
    })
)

const formatStatusLabel = (status) => {
    const normalized = (status || "").toString().replace(/[_-]+/g, " ").trim();
    if (!normalized) return "Open";
    return normalized
        .split(" ")
        .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
        .join(" ");
};

const ticketList = computed(() =>
    tickets.value.map((ticket) => ({
        id: ticket.ticket_id,
        subject: ticket.subject || ticket.title || "Support ticket",
        status: (ticket.status || ticket.ticket_status || "open").toLowerCase(),
        statusLabel: formatStatusLabel(ticket.status || ticket.ticket_status),
        description: ticket.description,
        createdAt: ticket.created_at,
        assignedAgent: ticket.assigned_agent_name,
        comments:
            (ticket.comments || []).map((comment) => ({
                comment_id: comment.comment_id || comment.cmt_id,
                user_id: comment.user_id,
                user_name: comment.user_name,
                text: comment.text || comment.cmt_text,
                created_at: comment.created_at,
            })) || [],
    }))
);

const formatDateTime = (value) => {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    // Format in IST timezone (Asia/Kolkata)
    return date.toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Kolkata",
    });
};

const statusClass = (status) => {
    if (!status) return "status-badge";
    const normalized = status.toLowerCase().replace(/\s+/g, "-");
    return `ticket-status ${normalized}`;
};

const isTicketClosed = (ticket) => {
    if (!ticket) return false;
    const status = (ticket.status || ticket.ticket_status || "").toLowerCase();
    return status === "closed" || status === "resolved";
};

const formattedCustomer = computed(() => {
    if (!customer.value) return null;
    return {
        name: customer.value.fullname,
        email: customer.value.email,
        address: customer.value.address,
        joined: customer.value.joined_at
            ? new Date(customer.value.joined_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })
            : "—",
    };
});

const resetData = () => {
    customer.value = null;
    orders.value = [];
    tickets.value = [];
    activeTab.value = "orders";
};

const ensureAccess = () => {
    if (authStore.user?.role !== "agent") {
        error.value = "Only agents can view customer details.";
        loading.value = false;
        return false;
    }
    return true;
};

const fetchCustomerData = async () => {
    if (!ensureAccess()) {
        return;
    }

    const currentId = resolvedCustomerId.value;
    if (!currentId) {
        resetData();
        loading.value = false;
        return;
    }

    const numericId = Number.parseInt(currentId, 10);
    if (!Number.isFinite(numericId) || numericId <= 0) {
        error.value = "Invalid customer identifier.";
        resetData();
        loading.value = false;
        return;
    }

    loading.value = true;
    error.value = "";

    try {
        const profileRes = await fetch(`${API_BASE}/api/agent/customers/${numericId}`, {
            headers: {
                'Content-Type': 'application/json',
                ...(authStore.authHeader || {}),
            },
        });
        if (profileRes.status === 404) {
            resetData();
            throw new Error("Customer not found.");
        }
        if (!profileRes.ok) {
            const payload = await profileRes.json().catch(() => ({}));
            throw new Error(payload.message || "Unable to load customer profile.");
        }
        customer.value = await profileRes.json();

        const [ordersRes, ticketsRes] = await Promise.all([
            fetch(`${API_BASE}/api/agent/customers/${numericId}/orders`, {
                headers: {
                    'Content-Type': 'application/json',
                    ...(authStore.authHeader || {}),
                },
            }),
            fetch(`${API_BASE}/api/agent/customers/${numericId}/tickets`, {
                headers: {
                    'Content-Type': 'application/json',
                    ...(authStore.authHeader || {}),
                },
            }),
        ]);

        if (!ordersRes.ok) {
            const payload = await ordersRes.json().catch(() => ({}));
            throw new Error(payload.message || "Unable to load orders.");
        }
        const ordersPayload = await ordersRes.json();
        orders.value = ordersPayload.orders || [];
        // Preload images for the products referenced in these orders
        await preloadImagesForOrders(orders.value)

        if (!ticketsRes.ok) {
            const payload = await ticketsRes.json().catch(() => ({}));
            throw new Error(payload.message || "Unable to load tickets.");
        }
        const ticketsPayload = await ticketsRes.json();
        tickets.value = ticketsPayload.tickets || [];

        if (orders.value.length) {
            activeTab.value = "orders";
        } else if (formattedCustomer.value) {
            activeTab.value = "account";
        } else if (tickets.value.length) {
            activeTab.value = "tickets";
        }
    } catch (err) {
        resetData();
        error.value = err instanceof Error ? err.message : "Failed to load customer data.";
    } finally {
        loading.value = false;
    }
};

onMounted(() => {
    if (!ensureAccess()) {
        return;
    }
    if (!resolvedCustomerId.value) {
        loading.value = false;
        return;
    }
    fetchCustomerData();
});

const toggleTicket = (ticketId) => {
    if (expandedTicketId.value === ticketId) {
        expandedTicketId.value = null;
        commentDraft.value = "";
        ticketActionError.value = "";
    } else {
        expandedTicketId.value = ticketId;
        commentDraft.value = "";
        ticketActionError.value = "";
    }
};

const upsertTicket = (updatedTicket) => {
    if (!updatedTicket) return;
    const index = tickets.value.findIndex(
        (ticket) => ticket.ticket_id === updatedTicket.ticket_id
    );
    if (index !== -1) {
        tickets.value.splice(index, 1, updatedTicket);
    } else {
        tickets.value.unshift(updatedTicket);
    }
};

const ensureAgentIdentity = () => {
    const agentId = authStore.user?.id;
    if (!agentId) {
        ticketActionError.value = "Please sign in again to perform ticket actions.";
        return null;
    }
    return agentId;
};

const buildAuthHeaders = () => ({
    "Content-Type": "application/json",
    ...(authStore.authHeader || {}),
});

const submitTicketComment = async (ticketId) => {
    const agentId = ensureAgentIdentity();
    if (!agentId) return;

    if (!commentDraft.value.trim()) {
        ticketActionError.value = "Enter a comment before posting.";
        return;
    }

    ticketActionError.value = "";
    commentLoading.value = true;
    try {
        const response = await fetch(
            `${API_BASE}/api/agent/tickets/${ticketId}/comments`,
            {
                method: "POST",
                headers: buildAuthHeaders(),
                body: JSON.stringify({
                    agent_id: agentId,
                    comment: commentDraft.value.trim(),
                }),
            }
        );
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(payload.message || "Unable to add comment.");
        }
        upsertTicket(payload.ticket);
        commentDraft.value = "";
    } catch (err) {
        ticketActionError.value =
            err instanceof Error ? err.message : "Failed to add comment.";
    } finally {
        commentLoading.value = false;
    }
};

const closeTicket = async (ticketId) => {
    const agentId = ensureAgentIdentity();
    if (!agentId) return;

    ticketActionError.value = "";
    closeLoading.value = true;
    try {
        const response = await fetch(
            `${API_BASE}/api/agent/tickets/${ticketId}/close`,
            {
                method: "PATCH",
                headers: buildAuthHeaders(),
                body: JSON.stringify({
                    agent_id: agentId,
                    comment: commentDraft.value.trim() || "",  // Comment is optional now
                }),
            }
        );
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(payload.message || "Unable to close the ticket.");
        }
        upsertTicket(payload.ticket);
        commentDraft.value = "";
        ticketActionError.value = "";
    } catch (err) {
        ticketActionError.value =
            err instanceof Error ? err.message : "Failed to close ticket.";
    } finally {
        closeLoading.value = false;
    }
};

watch(resolvedCustomerId, (newId, oldId) => {
    if ((newId || null) === (oldId || null)) {
        return;
    }
    if (!newId) {
        resetData();
        loading.value = false;
        return;
    }
    activeTab.value = "orders";
    fetchCustomerData();
});

watch(expandedTicketId, () => {
    commentDraft.value = "";
    ticketActionError.value = "";
});

watch(
    ticketList,
    (list) => {
        if (
            expandedTicketId.value &&
            !list.some((ticket) => ticket.id === expandedTicketId.value)
        ) {
            expandedTicketId.value = null;
            commentDraft.value = "";
        }
    },
    { deep: true }
);
</script>

<style scoped>
.customer-info-page {
    min-height: 100vh;
    font-family: "Poppins", sans-serif;
}

.info-dashboard {
    padding: 2rem;
}

.header-bar {
    background-color: #c5a3de;
    color: rgb(245, 228, 248);
    font-weight: 600;
    font-size: 1.25rem;
    padding: 1rem;
    border-radius: 6px 6px 0 0;
}

.tab-buttons {
    margin-top: 1rem;
    display: flex;
    gap: 1rem;
}

.tab-btn {
    background-color: #2563eb;
    color: white;
    border: none;
    padding: 0.6rem 1.25rem;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 500;
    transition: background 0.2s ease-in-out;
}

.tab-btn:hover {
    background: #1e40af;
}

.tab-btn.active {
    background: #1e40af;
}

.order-card-container {
    background: rgba(255, 255, 255, 0.95);
    border-radius: 16px;
    box-shadow: 0 4px 12px rgba(14, 24, 44, 0.1);
    border: 1px solid rgba(15, 23, 42, 0.08);
    margin-top: 1.25rem;
    overflow: hidden;
    transition: box-shadow 0.2s ease, transform 0.2s ease;
}

.order-card-container:hover {
    box-shadow: 0 6px 16px rgba(14, 24, 44, 0.15);
    transform: translateY(-2px);
}

.order-card-container.expanded {
    border-color: rgba(37, 99, 235, 0.3);
    box-shadow: 0 8px 20px rgba(14, 24, 44, 0.2);
}

.order-card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 1.25rem 1.5rem;
    cursor: pointer;
    transition: background-color 0.2s ease;
    gap: 1rem;
}

.order-card-header:hover {
    background-color: rgba(37, 99, 235, 0.05);
}

.order-header-left {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    flex: 1;
}

.order-id-display {
    font-size: 1.1rem;
    font-weight: 700;
    color: #0f172a;
}

.order-date {
    font-size: 0.9rem;
    color: #64748b;
}

.order-header-right {
    display: flex;
    align-items: center;
    gap: 1rem;
}

.order-total {
    font-size: 1.2rem;
    font-weight: 700;
    color: #059669;
}

.order-status-badge {
    padding: 0.4rem 0.8rem;
    border-radius: 999px;
    font-size: 0.85rem;
    font-weight: 600;
    text-transform: capitalize;
}

.order-status-badge.status.pending {
    background: #fef3c7;
    color: #92400e;
}

.order-status-badge.status.processing {
    background: #dbeafe;
    color: #1e40af;
}

.order-status-badge.status.shipped {
    background: #e0e7ff;
    color: #4338ca;
}

.order-status-badge.status.out-for-delivery {
    background: #c7d2fe;
    color: #3730a3;
}

.order-status-badge.status.delivered {
    background: #d1fae5;
    color: #065f46;
}

.order-status-badge.status.cancelled {
    background: #fee2e2;
    color: #991b1b;
}

.order-status-badge.status.return-requested,
.order-status-badge.status.return-pending {
    background: #fce7f3;
    color: #9f1239;
}

.order-status-badge.status.returned {
    background: #f3e8ff;
    color: #6b21a8;
}

.order-chevron {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 1px solid rgba(15, 23, 42, 0.1);
    position: relative;
    flex-shrink: 0;
    transition: transform 0.2s ease;
}

.order-chevron::after {
    content: '';
    position: absolute;
    top: 50%;
    left: 50%;
    width: 8px;
    height: 8px;
    border-bottom: 2px solid #0f172a;
    border-right: 2px solid #0f172a;
    transform: translate(-50%, -60%) rotate(45deg);
    transition: transform 0.2s ease;
}

.order-chevron.open::after {
    transform: translate(-50%, -40%) rotate(-135deg);
}

.order-card-details {
    padding: 1.5rem;
    border-top: 1px solid rgba(15, 23, 42, 0.08);
    background: rgba(247, 250, 252, 0.5);
}

.order-summary {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 1rem;
    margin-bottom: 1.5rem;
    padding-bottom: 1.5rem;
    border-bottom: 1px solid rgba(15, 23, 42, 0.08);
}

.summary-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
}

.summary-label {
    font-weight: 600;
    color: #475569;
    font-size: 0.9rem;
}

.summary-value {
    color: #0f172a;
    font-size: 0.95rem;
    text-align: right;
}

.order-items-section {
    margin-top: 1rem;
}

.items-title {
    font-size: 1.1rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0 0 1rem 0;
}

.order-items-list {
    display: flex;
    flex-direction: column;
    gap: 1rem;
}

.order-item-card {
    display: flex;
    gap: 1rem;
    background: white;
    padding: 1rem;
    border-radius: 12px;
    border: 1px solid rgba(15, 23, 42, 0.08);
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.item-image-container {
    flex-shrink: 0;
}

.item-image {
    width: 100px;
    height: 100px;
    object-fit: contain;
    border-radius: 8px;
    background: #f8f9fa;
    border: 1px solid rgba(0, 0, 0, 0.06);
    padding: 6px;
}

.item-details {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.item-name {
    font-size: 1rem;
    font-weight: 700;
    color: #0f172a;
    margin: 0;
}

.item-meta {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.9rem;
}

.item-meta-label {
    color: #64748b;
    font-weight: 500;
}

.item-meta-value {
    color: #0f172a;
    font-weight: 600;
}

.item-status-badge {
    padding: 0.25rem 0.6rem;
    border-radius: 6px;
    font-size: 0.8rem;
    font-weight: 600;
    text-transform: capitalize;
}

.item-status-badge.status.pending {
    background: #fef3c7;
    color: #92400e;
}

.item-status-badge.status.cancelled {
    background: #fee2e2;
    color: #991b1b;
}

.item-status-badge.status.return-pending {
    background: #fce7f3;
    color: #9f1239;
}

.item-status-badge.status.returned {
    background: #f3e8ff;
    color: #6b21a8;
}

.refund-section {
    margin-top: 1rem;
    padding-top: 1rem;
    border-top: 1px solid rgba(15, 23, 42, 0.1);
}

.refund-title {
    font-size: 0.95rem;
    font-weight: 700;
    color: #0f172a;
    margin-bottom: 0.75rem;
}

.refund-status-badge {
    padding: 0.25rem 0.6rem;
    border-radius: 6px;
    font-size: 0.8rem;
    font-weight: 600;
    text-transform: capitalize;
}

.refund-status-badge.status.pending {
    background: #fef3c7;
    color: #92400e;
}

.refund-status-badge.status.processed {
    background: #d1fae5;
    color: #065f46;
}

.refund-status-badge.status.approved {
    background: #d1fae5;
    color: #065f46;
}

.refund-status-badge.status.rejected {
    background: #fee2e2;
    color: #991b1b;
}

.refund-amount {
    color: #059669;
    font-weight: 700;
}

.order-expand-enter-active,
.order-expand-leave-active {
    transition: all 0.3s ease;
}

.order-expand-enter-from,
.order-expand-leave-to {
    opacity: 0;
    max-height: 0;
    overflow: hidden;
}

.status.cancelled {
    color: #991b1b;
}

.status.delivered {
    color: #065f46;
}

.status.out-for-delivery {
    color: #3730a3;
}

.account-section,
.ticket-section {
    background: rgba(255, 255, 255, 0.7);
    margin-top: 1.5rem;
    padding: 2rem;
    border-radius: 16px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
    backdrop-filter: blur(10px);
}

.section-title {
    margin: 0 0 1.5rem 0;
    font-size: 1.5rem;
    font-weight: 700;
    color: #0f172a;
    text-align: center;
    padding-bottom: 1rem;
    border-bottom: 2px solid rgba(124, 58, 237, 0.2);
}

.ticket-list {
    list-style: none;
    padding: 0;
    margin: 1rem 0 0;
    display: flex;
    flex-direction: column;
    gap: 1rem;
}

.ticket-item {
    background: rgba(255, 255, 255, 0.95);
    border-radius: 16px;
    box-shadow: 0 4px 12px rgba(14, 24, 44, 0.1);
    border: 1px solid rgba(15, 23, 42, 0.08);
    overflow: hidden;
    transition: box-shadow 0.2s ease;
}

.ticket-item:hover {
    box-shadow: 0 6px 16px rgba(14, 24, 44, 0.15);
}

.ticket-header {
    width: 100%;
    border: none;
    background: transparent;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    padding: 1.25rem 1.5rem;
    cursor: pointer;
    text-align: left;
    gap: 1rem;
    transition: background-color 0.2s ease;
}

.ticket-header:hover {
    background-color: rgba(15, 23, 42, 0.02);
}

.ticket-header > div {
    flex: 1;
    min-width: 0;
}

.ticket-title {
    margin: 0;
    font-weight: 600;
    color: #0f172a;
    font-size: 1rem;
    line-height: 1.4;
}

.ticket-meta {
    margin: 0.5rem 0 0;
    color: #6b7280;
    font-size: 0.875rem;
    line-height: 1.4;
}

.ticket-status {
    padding: 0.4rem 1rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    text-transform: capitalize;
    white-space: nowrap;
    flex-shrink: 0;
    margin-top: 0.25rem;
}

.ticket-status.open {
    background: #ecfeff;
    color: #0e7490;
}

.ticket-status.pending {
    background: #fff7ed;
    color: #ea580c;
}

.ticket-status.closed,
.ticket-status.resolved {
    background: #ecfccb;
    color: #15803d;
}

.ticket-details {
    border-top: 1px solid rgba(15, 23, 42, 0.08);
    padding: 1.25rem 1.5rem;
    background-color: rgba(249, 250, 251, 0.5);
    box-sizing: border-box;
    width: 100%;
    overflow: hidden;
}

.ticket-description {
    margin: 0 0 1.5rem 0;
    color: #374151;
    white-space: pre-line;
    line-height: 1.6;
    padding: 1rem;
    background: rgba(255, 255, 255, 0.8);
    border-radius: 10px;
    border-left: 3px solid #7c3aed;
}

.ticket-comments h4 {
    margin: 0 0 1rem 0;
    font-size: 1.1rem;
    color: #0f172a;
    font-weight: 600;
}

.ticket-comments ul {
    list-style: none;
    padding: 0;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 0.875rem;
}

.comment-entry {
    background: rgba(255, 255, 255, 0.9);
    padding: 1rem 1.25rem;
    border-radius: 12px;
    border: 1px solid rgba(15, 23, 42, 0.08);
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.04);
}

.comment-entry > div {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 0.5rem;
    flex-wrap: wrap;
}

.comment-entry strong {
    display: inline-block;
    color: #0f172a;
    font-weight: 600;
    font-size: 0.95rem;
}

.comment-entry small {
    color: #6b7280;
    font-size: 0.85rem;
}

.comment-entry p {
    margin: 0;
    color: #1f2937;
    line-height: 1.5;
    padding-top: 0.5rem;
    border-top: 1px solid rgba(15, 23, 42, 0.06);
}

.comment-input-wrapper {
    width: 100%;
    margin-top: 1.5rem;
    box-sizing: border-box;
}

.comment-textarea,
.ticket-details textarea {
    width: 100%;
    max-width: 100%;
    margin: 0;
    border-radius: 12px;
    border: 1px solid rgba(15, 23, 42, 0.15);
    padding: 0.875rem 1rem;
    font-family: inherit;
    font-size: 0.95rem;
    resize: vertical;
    min-height: 80px;
    background: rgba(255, 255, 255, 0.95);
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
    box-sizing: border-box;
    display: block;
}

.comment-textarea:focus,
.ticket-details textarea:focus {
    outline: none;
    border-color: #7c3aed;
    box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.1);
}

.ticket-actions {
    margin-top: 1rem;
    display: flex;
    gap: 0.75rem;
    justify-content: flex-end;
    flex-wrap: wrap;
    align-items: center;
}

.ticket-actions button {
    border: none;
    border-radius: 10px;
    padding: 0.7rem 1.5rem;
    font-weight: 600;
    font-size: 0.9rem;
    cursor: pointer;
    transition: all 0.2s ease;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.ticket-actions button:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 4px 8px rgba(0, 0, 0, 0.15);
}

.ticket-actions .secondary {
    background: linear-gradient(135deg, #3b82f6, #2563eb);
    color: #fff;
}

.ticket-actions .secondary:hover:not(:disabled) {
    background: linear-gradient(135deg, #2563eb, #1d4ed8);
}

.ticket-actions .danger {
    background: linear-gradient(135deg, #f472b6, #ec4899);
    color: #fff;
}

.ticket-actions .danger:hover:not(:disabled) {
    background: linear-gradient(135deg, #ec4899, #db2777);
}

.ticket-actions button:disabled {
    opacity: 0.6;
    cursor: not-allowed;
}

.action-error {
    color: #dc2626;
    margin-top: 0.6rem;
}

.ticket-closed-note {
    margin-top: 0.85rem;
    padding: 0.9rem 1rem;
    border-radius: 12px;
    background: #f0fdf4;
    color: #15803d;
    font-weight: 600;
}

.muted {
    color: #6b7280;
}

.accordion-enter-active,
.accordion-leave-active {
    transition: all 0.25s ease;
}

.accordion-enter-from,
.accordion-leave-to {
    opacity: 0;
    transform: translateY(-6px);
}

.status-text.muted {
    color: #64748b;
}

.status-text {
    margin-top: 1rem;
    color: #4b5563;
}

.status-text.error {
    color: #dc2626;
}
</style>
