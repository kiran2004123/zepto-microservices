# Zepto Microservices Application

A simple and powerful 10-minute grocery delivery app built with **Microservices Architecture**.

---

## 🏛️ System Architecture Diagram

```
                              +------------------------------------------+
                              |         Frontend (Zepto Web App)         |
                              |           http://127.0.0.1:8000          |
                              +------------------------------------------+
                                                   |
                                                   | HTTP Requests
                                                   v
                              +------------------------------------------+
                              |           API Gateway (Port 8000)        |
                              |  - Routes requests (/api/v1/...)         |
                              |  - Token Authentication (Zero-Trust)     |
                              |  - Circuit Breakers & Timeouts           |
                              +------------------------------------------+
                                                   |
         +--------------------+--------------------+--------------------+--------------------+
         |                    |                    |                    |                    |
         v                    v                    v                    v                    v
+------------------+ +------------------+ +------------------+ +------------------+ +------------------+
| Catalogue Service| |   Cart Service   | |  Orders Service  | | Payments Service | |  Notifications   |
|   (Port 8001)    | |   (Port 8002)    | |   (Port 8003)    | |   (Port 8004)    | |   (Port 8005)    |
|                  | |                  | |                  | |                  | |                  |
|  - Products list | |  - User cart     | |  - Place orders  | |  - Charge money  | |  - Send alerts   |
|  - Prices & stock| |  - Quantities    | |  - Order status  | |  - Transaction   | |  - Push & SMS    |
+------------------+ +------------------+ +------------------+ +------------------+ +------------------+
         |                    |                    |                    |                    |
         | (Own Database)     | (Own Database)     | (Own Database)     | (Own Database)     | (Own Database)
         v                    v                    v                    v                    v
  [( catalogue.db )]   [(   cart.db    )]   [(  orders.db   )]   [( payments.db  )]   [(notifications.db)]
                                                   |                    |                    ^
                                                   +-------+    +-------+                    |
                                                           |    |                            |
                                                           v    v                            |
                                                +--------------------------+                 |
                                                |  Async Event Bus (Queue) |-----------------+
                                                |  - order.created         |  Eventual Consistency
                                                |  - payment.completed     |
                                                +--------------------------+
```

---

## 📌 How It Works in Simple Words

1. **Database-per-Service:**
   * Every microservice has its **own separate database**.
   * For example, the **Cart Service** only touches `cart.db`, and the **Orders Service** only touches `orders.db`. They never mix or share tables.

2. **API Gateway (The Front Door):**
   * The browser never talks directly to individual services.
   * Everything goes to the **Gateway (Port 8000)** first, which checks your login token and forwards the request to the right service.

3. **Sync vs. Async Communication:**
   * **Sync (Instant):** When you add milk to your cart, the Cart Service instantly asks the Catalogue Service for the price and stock.
   * **Async (Background):** When you place an order, the Order Service sends a message to an **Event Bus**. The Payment and Notification services pick it up in the background to send your confirmation message.

4. **Circuit Breaker (Protection):**
   * If a bank or payment service goes down, the Circuit Breaker stops making requests so the whole app doesn't freeze or crash.

---

## 📂 The 5 Services and Their Databases

| Microservice | Port | Database File | What it does |
| :--- | :---: | :---: | :--- |
| **1. Catalogue** | `8001` | `catalogue.db` | Manages products, categories, prices, and stock. |
| **2. Cart** | `8002` | `cart.db` | Manages what items you added and free delivery math. |
| **3. Orders** | `8003` | `orders.db` | Creates orders and tracks 10-minute delivery. |
| **4. Payments** | `8004` | `payments.db` | Charges money and saves payment history. |
| **5. Notifications** | `8005` | `notifications.db` | Sends order confirmation alerts. |

---

## 🚀 How to Run the App

### Step 1: Open Terminal in the project folder
```powershell
cd C:\Users\Administrator\Desktop\practice\new-project
```

### Step 2: Start everything with one command
```powershell
..\.venv\Scripts\python.exe run_all.py
```

### Step 3: Open in your browser
* **Store UI:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
* **API Documentation:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
