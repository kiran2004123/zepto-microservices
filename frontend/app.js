// Zepto Microservices Client Application
const USER_ID = "zepto_user_101";
const GATEWAY_BASE = window.location.origin;

let currentCatalog = [];
let userCart = { items: [], total_items: 0, subtotal: 0, delivery_fee: 0, total_amount: 0 };
let authToken = "";

// -----------------------------------------------------------------
// INITIALIZATION
// -----------------------------------------------------------------
document.addEventListener("DOMContentLoaded", async () => {
  await authenticateUser();
  await loadCatalog();
  await refreshCart();
  setupEventListeners();
  setInterval(pollNotifications, 5000);
});

// -----------------------------------------------------------------
// AUTHENTICATION (Zero-Trust Token Auth)
// -----------------------------------------------------------------
async function authenticateUser() {
  try {
    const res = await fetch(`${GATEWAY_BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: USER_ID, email: "customer@zepto.in", password: "zepto123" })
    });
    const data = await res.json();
    authToken = data.access_token;
    console.log("Authenticated with API Gateway:", data.user_id);
  } catch (err) {
    console.error("Auth failed:", err);
  }
}

// -----------------------------------------------------------------
// CATALOGUE MICROSERVICE (Port 8001 via Gateway)
// -----------------------------------------------------------------
async function loadCatalog(category = "", search = "") {
  try {
    let url = `${GATEWAY_BASE}/api/v1/catalog/products`;
    const params = [];
    if (category) params.push(`category=${encodeURIComponent(category)}`);
    if (search) params.push(`search=${encodeURIComponent(search)}`);
    if (params.length) url += `?${params.join("&")}`;

    const res = await fetch(url);
    currentCatalog = await res.json();
    renderCatalog();
  } catch (err) {
    console.error("Failed to fetch catalog:", err);
    document.getElementById("productGrid").innerHTML = `
      <div style="color: red; padding: 20px;">Could not connect to Catalogue Microservice (Port 8001).</div>
    `;
  }
}

function renderCatalog() {
  const grid = document.getElementById("productGrid");
  if (!currentCatalog.length) {
    grid.innerHTML = "<p>No products found in this category.</p>";
    return;
  }

  grid.innerHTML = currentCatalog.map(p => {
    const cartItem = userCart.items.find(ci => ci.product_id === p.id);
    const qty = cartItem ? cartItem.quantity : 0;

    return `
      <div class="product-card">
        <div class="card-img">${p.image_url || "🛒"}</div>
        <div class="card-title">${p.name}</div>
        <div class="card-unit">${p.unit}</div>
        <div class="card-bottom">
          <div class="card-price">₹${p.price}</div>
          ${qty > 0 ? `
            <div class="stepper">
              <button onclick="updateItemQuantity(${p.id}, ${qty - 1})">-</button>
              <span>${qty}</span>
              <button onclick="updateItemQuantity(${p.id}, ${qty + 1})">+</button>
            </div>
          ` : `
            <button class="add-btn" onclick="updateItemQuantity(${p.id}, 1)">+ ADD</button>
          `}
        </div>
      </div>
    `;
  }).join("");
}

// -----------------------------------------------------------------
// CART MICROSERVICE (Port 8002 via Gateway)
// -----------------------------------------------------------------
async function refreshCart() {
  try {
    const res = await fetch(`${GATEWAY_BASE}/api/v1/cart/${USER_ID}`, {
      headers: { "Authorization": `Bearer ${authToken}` }
    });
    userCart = await res.json();
    updateCartUI();
    renderCatalog(); // Update steppers
  } catch (err) {
    console.error("Failed to fetch cart:", err);
  }
}

async function updateItemQuantity(productId, quantity) {
  try {
    await fetch(`${GATEWAY_BASE}/api/v1/cart/${USER_ID}/items`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${authToken}`
      },
      body: JSON.stringify({ product_id: productId, quantity: quantity })
    });
    await refreshCart();
  } catch (err) {
    console.error("Cart update failed:", err);
  }
}

function updateCartUI() {
  // Update badge
  document.getElementById("cartCountBadge").innerText = userCart.total_items;

  // Update Free Delivery Progress Bar
  const fdText = document.getElementById("fdText");
  const fdFill = document.getElementById("fdProgressFill");
  const missing = 199.0 - userCart.subtotal;
  
  if (userCart.subtotal >= 199.0) {
    fdText.innerHTML = "🎉 You unlocked <b>FREE Delivery</b>!";
    fdFill.style.width = "100%";
    fdFill.style.background = "#10b981";
  } else {
    fdText.innerHTML = `Add <b>₹${missing.toFixed(2)}</b> more for FREE Delivery`;
    const pct = Math.min(100, (userCart.subtotal / 199.0) * 100);
    fdFill.style.width = `${pct}%`;
    fdFill.style.background = "#ff3269";
  }

  // Update Drawer List
  const itemsContainer = document.getElementById("cartItemsList");
  if (!userCart.items.length) {
    itemsContainer.innerHTML = `<div class="empty-cart-state">Your cart is empty. Add fresh items from the store!</div>`;
    document.getElementById("checkoutBtn").disabled = true;
  } else {
    itemsContainer.innerHTML = userCart.items.map(i => `
      <div class="cart-item-row">
        <div class="cart-item-info">
          <span style="font-size: 24px;">${i.image_url}</span>
          <div>
            <div style="font-weight: 700; font-size: 13px;">${i.name}</div>
            <div style="font-size: 12px; color: #6b6375;">₹${i.price} each</div>
          </div>
        </div>
        <div class="stepper">
          <button onclick="updateItemQuantity(${i.product_id}, ${i.quantity - 1})">-</button>
          <span>${i.quantity}</span>
          <button onclick="updateItemQuantity(${i.product_id}, ${i.quantity + 1})">+</button>
        </div>
      </div>
    `).join("");
    document.getElementById("checkoutBtn").disabled = false;
  }

  // Bill details
  document.getElementById("billSubtotal").innerText = `₹${userCart.subtotal.toFixed(2)}`;
  document.getElementById("billDelivery").innerText = userCart.delivery_fee === 0 ? "FREE" : `₹${userCart.delivery_fee.toFixed(2)}`;
  document.getElementById("billGrandTotal").innerText = `₹${userCart.total_amount.toFixed(2)}`;
}

// -----------------------------------------------------------------
// ORDERS & PAYMENTS (Port 8003 & 8004 via Gateway)
// -----------------------------------------------------------------
async function placeZeptoOrder() {
  const address = document.getElementById("deliveryAddressInput").value;
  const payMethod = document.querySelector('input[name="payMethod"]:checked').value;
  const confirmBtn = document.getElementById("confirmPayBtn");
  confirmBtn.innerText = "Processing Order...";
  confirmBtn.disabled = true;

  try {
    // 1. Create Order in Order Service (Port 8003)
    const orderRes = await fetch(`${GATEWAY_BASE}/api/v1/orders`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${authToken}`
      },
      body: JSON.stringify({
        user_id: USER_ID,
        delivery_address: address,
        payment_method: payMethod
      })
    });
    
    if (!orderRes.ok) throw new Error("Order creation failed.");
    const orderData = await orderRes.json();

    // 2. Process Payment in Payment Service (Port 8004) with Circuit Breaker
    const payRes = await fetch(`${GATEWAY_BASE}/api/v1/payments/charge`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${authToken}`
      },
      body: JSON.stringify({
        order_id: orderData.order_id,
        user_id: USER_ID,
        amount: orderData.total_amount,
        payment_method: payMethod
      })
    });

    if (!payRes.ok) throw new Error("Payment gateway charge failed.");

    // 3. Trigger Notification Event Consumer (Async Event Broker)
    await fetch(`${GATEWAY_BASE}/api/v1/notifications/process-events`, { method: "POST" });

    // 4. Show Tracker Modal
    document.getElementById("checkoutModal").classList.remove("open");
    document.getElementById("trackerModal").classList.add("open");
    document.getElementById("trackerOrderId").innerText = `Order ID: ${orderData.order_id} · ETA: 10 Mins`;

    await pollNotifications();
    await refreshCart();
  } catch (err) {
    alert("Checkout error: " + err.message);
  } finally {
    confirmBtn.innerText = "Pay & Place Order";
    confirmBtn.disabled = false;
  }
}

// -----------------------------------------------------------------
// ORDERS MICROSERVICE DATABASE VIEWER (Port 8003 via Gateway)
// -----------------------------------------------------------------
async function fetchAndRenderDbOrders() {
  const container = document.getElementById("dbOrdersList");
  if (!container) return;
  container.innerHTML = "<p>Loading orders from orders.db...</p>";
  try {
    const res = await fetch(`${GATEWAY_BASE}/api/v1/orders`);
    const orders = await res.json();
    if (!orders || !orders.length) {
      container.innerHTML = `<div style="text-align: center; padding: 25px; color: #6b6375;">No orders in <code>orders.db</code> yet!<br>Add items to your cart and place an order to see it stored here.</div>`;
      return;
    }
    container.innerHTML = orders.map(o => `
      <div style="background: #fdfafd; border: 1px solid #ebdff5; border-radius: 8px; padding: 12px; margin-bottom: 10px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
          <span style="font-weight: 800; color: #52007a; font-size: 13px;">${o.order_id}</span>
          <span style="background: #ecfdf5; color: #047857; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 6px;">${o.status}</span>
        </div>
        <div style="font-size: 12px; color: #1f1b24; margin-bottom: 4px;"><b>Amount:</b> ₹${o.total_amount.toFixed(2)} | <b>User:</b> ${o.user_id}</div>
        <div style="font-size: 11px; color: #6b6375; margin-bottom: 6px;">📍 ${o.delivery_address}</div>
        <div style="font-size: 11px; background: white; padding: 6px 10px; border-radius: 6px; border: 1px dashed #cbd5e1;">
          <b>Items:</b> ${o.items.map(it => `${it.name} (x${it.quantity})`).join(", ")}
        </div>
      </div>
    `).join("");
  } catch (err) {
    container.innerHTML = `<div style="color: red; padding: 10px;">Failed to fetch from Order Microservice: ${err.message}</div>`;
  }
}

// -----------------------------------------------------------------
// NOTIFICATIONS MICROSERVICE (Port 8005 via Gateway)
// -----------------------------------------------------------------
async function pollNotifications() {
  try {
    const res = await fetch(`${GATEWAY_BASE}/api/v1/notifications/user/${USER_ID}`);
    const notifs = await res.json();
    const liveList = document.getElementById("liveEventsList");
    if (liveList && notifs.length) {
      liveList.innerHTML = notifs.map(n => `
        <div class="event-row">
          <b>[${n.channel}]</b> ${n.title}: ${n.message}
        </div>
      `).join("");
    }
  } catch (err) {
    // Non-blocking graceful degradation
  }
}

// -----------------------------------------------------------------
// SYSTEM ARCHITECTURE & HEALTH MONITOR
// -----------------------------------------------------------------
async function fetchSystemHealth() {
  try {
    const res = await fetch(`${GATEWAY_BASE}/health`);
    const data = await res.json();
    const grid = document.getElementById("serviceStatusGrid");
    
    grid.innerHTML = Object.entries(data.services).map(([name, s]) => `
      <div class="service-card ${s.status === 'UP' ? '' : 'down'}">
        <div class="sc-header">
          <span>${name.toUpperCase()} SERVICE</span>
          <span style="color: ${s.status === 'UP' ? '#10b981' : '#ef4444'}">${s.status}</span>
        </div>
        <div class="sc-detail">Port / URL: ${s.url}</div>
        <div class="sc-detail">Circuit Breaker: <b>${s.circuit_state}</b></div>
      </div>
    `).join("");
  } catch (err) {
    console.error("Health poll failed:", err);
  }
}

// -----------------------------------------------------------------
// EVENT LISTENERS
// -----------------------------------------------------------------
function setupEventListeners() {
  // Category Filtering
  document.querySelectorAll(".cat-pill").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".cat-pill").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      const cat = btn.getAttribute("data-cat");
      document.getElementById("currentCategoryTitle").innerText = cat ? cat : "Explore Groceries";
      loadCatalog(cat, document.getElementById("searchInput").value);
    });
  });

  // Search input
  document.getElementById("searchInput").addEventListener("input", (e) => {
    const activeCat = document.querySelector(".cat-pill.active")?.getAttribute("data-cat") || "";
    loadCatalog(activeCat, e.target.value);
  });

  // Drawer Open/Close
  const cartDrawer = document.getElementById("cartDrawer");
  const overlay = document.getElementById("drawerOverlay");
  document.getElementById("openCartBtn").addEventListener("click", () => {
    cartDrawer.classList.add("open");
    overlay.classList.add("active");
  });
  document.getElementById("closeCartBtn").addEventListener("click", () => {
    cartDrawer.classList.remove("open");
    overlay.classList.remove("active");
  });
  overlay.addEventListener("click", () => {
    cartDrawer.classList.remove("open");
    overlay.classList.remove("active");
    document.getElementById("monitorDrawer").classList.remove("open");
  });

  // Checkout modal
  document.getElementById("checkoutBtn").addEventListener("click", () => {
    cartDrawer.classList.remove("open");
    document.getElementById("checkoutModal").classList.add("open");
    document.getElementById("modalSummaryBox").innerHTML = `
      <div style="font-size: 13px; line-height: 1.6;">
        <div><b>Total Items:</b> ${userCart.total_items}</div>
        <div><b>Grand Total:</b> ₹${userCart.total_amount.toFixed(2)}</div>
        <div style="color: #059669; font-weight: 700;">⚡ Guaranteed Delivery in 10 Minutes</div>
      </div>
    `;
  });
  document.getElementById("closeModalBtn").addEventListener("click", () => {
    document.getElementById("checkoutModal").classList.remove("open");
    overlay.classList.remove("active");
  });
  document.getElementById("confirmPayBtn").addEventListener("click", placeZeptoOrder);

  // Tracker modal done
  document.getElementById("trackerDoneBtn").addEventListener("click", () => {
    document.getElementById("trackerModal").classList.remove("open");
    overlay.classList.remove("active");
  });

  // Orders DB Modal Viewer
  const ordersDbModal = document.getElementById("ordersDbModal");
  document.getElementById("viewOrdersNavBtn")?.addEventListener("click", () => {
    ordersDbModal.classList.add("open");
    overlay.classList.add("active");
    fetchAndRenderDbOrders();
  });
  document.getElementById("closeOrdersDbBtn")?.addEventListener("click", () => {
    ordersDbModal.classList.remove("open");
    overlay.classList.remove("active");
  });
  document.getElementById("refreshOrdersDbBtn")?.addEventListener("click", fetchAndRenderDbOrders);

  // System Monitor Drawer
  const monitorDrawer = document.getElementById("monitorDrawer");
  document.getElementById("toggleMonitorBtn").addEventListener("click", () => {
    fetchSystemHealth();
    monitorDrawer.classList.add("open");
    overlay.classList.add("active");
  });
  document.getElementById("closeMonitorBtn").addEventListener("click", () => {
    monitorDrawer.classList.remove("open");
    overlay.classList.remove("active");
  });
}
