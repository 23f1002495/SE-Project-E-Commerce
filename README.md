# Shop Assist - Team 7 (Software Engineering Project, Sept 2025)

**Shop Assist** is a demo e-commerce and customer-service web application built as part of the **Software Engineering (SEP 2025)** course in the **IIT Madras BSc Programming and Data Science** program.  
The project explores how **Generative AI** can enhance the **Customer Service** domain by automating ticket handling, improving customer-agent chat experiences, and assisting in issue resolution.

---

## What the Project Offers

- **Customer UI** — product listing, detailed view, cart/checkout demo, and order history.  
- **Admin UI** —  product management (add/edit/delete) and summary dashboard.  
- **Agent/Support** —  basic ticket & chat interface with local transcript storage.  
- **Enhanced UX** —  named routes, guarded navigation, defensive image handling, and smoother back/forward navigation.

---

## Tech Stack

### Frontend

- Vue 3
- Vite
- Vue Router
- JavaScript

### Backend

- Flask
- Flask-SQLAlchemy
- Pydantic Settings
- SQLite

### GenAI

- Gemini API (used in RAG module)

### Tools

- Git and GitHub
- Trello and Jira for sprint management
- Swagger for API specification
- Pytest for backend test execution

---

## Milestone Progress

| Milestone | Focus | Status |
|------------|--------|--------|
| 1 | Identify users & pain points | Completed |
| 2 | Storyboard & wireframes | Completed |
| 3 | Frontend UI & navigation | Completed |
| 4 | API development & integration | Completed |
| 5 | Testing & bug fixes | Completed |
| 6 | Final presentation & submission | Completed |

---

## Quick Start

1. In the .env file, Kindly add your Gemini API Key (Required service enabled Gemini, STT and TTS)
2. From the repository root, run the orchestrator to reset databases and launch both services:
   ```bash
   python run.py
   ```
   - Port cleanup: terminates listeners on `5050` (Flask) and `8000` (Vite) before starting.
   - Starts backend (`http://127.0.0.1:5050`) and frontend dev server (`http://127.0.0.1:8000`).

Press `Ctrl+C` to stop both processes; the script shuts down the servers gracefully.

## Default Accounts

| Role  | Email                  | Password   |
|-------|------------------------|------------|
| Admin | `admin@shopassist.com` | `Admin@123`|

New agent registrations stay inactive until an admin approves them via the pending agents panel.

## Additional Commands

- Rebuild the Vue frontend for production:
  ```bash
  cd Frontend/SE
  npm run build
  ```
- Launch only the backend for debugging:
  ```bash
  cd Backend
  flask --app app run --port 5050
  ```

---

## Project Structure

```
soft-engg-project-sep-2025-se-SEP-7/
├── package-lock.json
├── README.md
├── requirements.txt
├── run.py
├── Backend/
│   ├── app.py
│   ├── extensions.py
│   ├── package-lock.json
│   ├── package.json
│   ├── pydantic_settings.py
│   ├── pydantic.py
│   ├── instance/
│   │   └── app.db
│   ├── live_chat/
│   │   ├── __init__.py
│   │   ├── chat_service.py
│   │   ├── config.py
│   │   ├── escalation.py
│   │   ├── routes.py
│   │   ├── session_storage.py
│   │   └── voice_service.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── cart_model.py
│   │   ├── order_management.py
│   │   ├── product_management.py
│   │   ├── support_management.py
│   │   └── user.py
│   ├── policy_chat/
│   │   ├── __init__.py
│   │   ├── Policy for _Where's My Stuff_ (WMS) Queries on ShopAssist Orders.pdf
│   │   ├── routes.py
│   │   └── service.py
│   ├── product_chat/
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   └── service.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── admin_mgmt.py
│   │   ├── agent_mgmt.py
│   │   ├── authroutes.py
│   │   ├── cart_mgmt.py
│   │   ├── orders_mgmt.py
│   │   ├── products_mgmt.py
│   │   ├── profile_mgmt.py
│   │   └── support_mgmt.py
│   └── utils/
│       ├── __init__.py
│       ├── authutils.py
│       └── timezone_utils.py
├── Frontend/
│   ├── package-lock.json
│   ├── package.json
│   ├── SE/
│   │   ├── .gitignore
│   │   ├── index.html
│   │   ├── package-lock.json
│   │   ├── package.json
│   │   ├── vite.config.js
│   │   └── src/
│   │       ├── App.vue
│   │       ├── main.js
│   │       ├── style.css
│   │       ├── assets/
│   │       │   ├── 1.1.png
│   │       │   ├── 1.2.png
│   │       │   ├── 1.3.png
│   │       │   ├── Asus.jpeg
│   │       │   ├── banner-electronics.jpg
│   │       │   ├── bg-login.jpg
│   │       │   ├── Dell_India.jpeg
│   │       │   ├── headphones.jpg
│   │       │   ├── hp.jpeg
│   │       │   └── iphone.jpeg
│   │       ├── components/
│   │       │   ├── HomePage.vue
│   │       │   ├── LoginPage.vue
│   │       │   ├── ProfileView.vue
│   │       │   ├── RegisterPage.vue
│   │       │   ├── Admin/
│   │       │   │   ├── AddProduct.vue
│   │       │   │   ├── AdminAgentRequests.vue
│   │       │   │   ├── AdminDashboard.vue
│   │       │   │   ├── AdminSummary.vue
│   │       │   │   └── ProductDetail.vue
│   │       │   ├── Agent/
│   │       │   │   ├── AcceptChat.vue
│   │       │   │   ├── AgentChat.vue
│   │       │   │   ├── AgentDashboard.vue
│   │       │   │   └── Customer-info.vue
│   │       │   ├── Customer/
│   │       │   │   ├── CartView.vue
│   │       │   │   ├── ChatWindow.vue
│   │       │   │   ├── CustomerDashboard.vue
│   │       │   │   ├── CustomerOrders.vue
│   │       │   │   ├── CustomerService.vue
│   │       │   │   ├── ProductInfo.vue
│   │       │   │   └── TicketModal.vue
│   │       │   ├── NavBars/
│   │       │   │   ├── AdminNavbar.vue
│   │       │   │   ├── AgentNavbar.vue
│   │       │   │   ├── ColorfulNavbar.vue
│   │       │   │   └── CustomerNavbar.vue
│   │       │   └── shared/
│   │       │       ├── ProductCard.vue
│   │       │       └── SearchBar.vue
│   │       ├── data/
│   │       │   └── products.js
│   │       ├── services/
│   │       │   └── voice.js
│   │       └── stores/
│   │           ├── auth.js
│   │           └── chat.js
└── scripts/
    └── init_db.py
```

---

## Key Routes

| Route | Description |
|-------|-------------|
| `/` | Home Page |
| `/login`, `/register` | Auth flows |
| `/customer-dashboard` | Customer product listing |
| `/cart` | Cart page |
| `/customer/orders` | Order history |
| `/customer/service` | Customer support / tickets |
| `/product-info/:id` | Product detail view |
| `/admin-dashboard` | Admin panel |
| `/admin/add-product` / `/admin/summary` | Product management & summary |

---

## License

Developed for academic purposes under the  
**IIT Madras BSc Programming & Data Science — Software Engineering (SEP 2025)** course.  
All rights reserved © 2025 Team 7.

---

## Contributors

- **VIKANKSHI PATIL (21F3001839)**
- **B D JAHNAVI (22F3002275)**
- **DINESH KARTHIK (23F2001317)**
- **DIVYANG PANCHASARA (22F1000411)**
- **GARIMA (22F3000794)**
- **POTIPIREDDY BHANU VENKATA AKHILESH (23F1002495)**
- **SAILAJA N (22F2000776)**
- **SHUBHAM MISHRA (21F3001485)**