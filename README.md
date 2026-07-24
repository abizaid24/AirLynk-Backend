<div align="center">

# ✈️ AirLynk AI

### Intelligent Airline Booking Platform Backend

Production-ready airline booking backend built with **Python**, **FastAPI**, **PostgreSQL**, and **Google Gemini AI**.

A modern airline booking platform featuring secure authentication, intelligent booking workflows, AI-powered assistance, Stripe payments, loyalty rewards, price tracking, and production-grade backend architecture.

<p>

<img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white"/>

<img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white"/>

<img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white"/>

<img src="https://img.shields.io/badge/Google-Gemini-4285F4?style=for-the-badge"/>

<img src="https://img.shields.io/badge/Stripe-Payments-635BFF?style=for-the-badge&logo=stripe&logoColor=white"/>

<img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white"/>

</p>

</div>

---

# 🚀 Overview

AirLynk AI is a production-style airline booking backend designed using modern backend engineering practices.

The platform supports secure authentication, intelligent flight booking, seat management, payment processing, AI-powered travel assistance, and scalable REST APIs.

This project demonstrates enterprise-level backend development using Python and FastAPI while integrating AI technologies into real-world workflows.

---

# ✨ Key Features

## 🔐 Authentication

- JWT Authentication
- Access & Refresh Tokens
- Email OTP Verification
- Guest Checkout
- Secure Password Hashing

---

## ✈️ Flight Booking

- Flight Search
- Multi-Class Booking

  - Economy
  - Premium Economy
  - Business
  - First Class

- Passenger Management
- Unified Booking System

---

## 💺 Smart Seat Management

Database-driven seat locking using **locked_until**.

Unlike Redis-based implementations, AirLynk uses database transactions to simplify infrastructure while maintaining booking consistency.

---

## 💳 Payments

- Stripe Integration
- Demo Payment Mode
- Unified Order Processing
- PDF E-Ticket Generation

---

## 🤖 AI Travel Assistant

Powered by **Google Gemini** with function calling.

The AI assistant can:

- Search Flights
- Explain Prices
- Check Booking Status
- Recommend Routes
- Answer Travel Queries

All AI responses are generated using live database functions to minimize hallucinations.

---

## 📈 Smart Features

- Loyalty Rewards
- Fare Trend Analysis
- Price Drop Alerts
- Carbon Emission Estimation
- Booking History
- Travel Insights

---

## 📊 Admin Dashboard

- Revenue Analytics
- Occupancy Reports
- Booking Statistics
- User Management
- Flight Performance

---

# 🏗 Architecture

```text
                Client Applications
                        │
                        ▼
                 FastAPI REST API
                        │
        ┌───────────────┼────────────────┐
        │               │                │
 Authentication     Flight Engine      AI Assistant
        │               │                │
        └───────────────┼────────────────┘
                        │
                 Business Services
                        │
                        ▼
               PostgreSQL / SQLite
```

---

# 🛠 Technology Stack

| Category | Technologies |
|----------|--------------|
| Language | Python 3.12 |
| Framework | FastAPI |
| ORM | SQLAlchemy |
| Validation | Pydantic v2 |
| Database | PostgreSQL / SQLite |
| Authentication | JWT |
| AI | Google Gemini |
| Scheduler | APScheduler |
| Payments | Stripe |
| Deployment | Docker |

---

# 📂 Project Structure

```bash
airlynk-backend/
│
├── app/
│   ├── api/
│   ├── core/
│   ├── database/
│   ├── models/
│   ├── routers/
│   ├── schemas/
│   ├── services/
│   ├── scheduler.py
│   ├── utils/
│   └── main.py
│
├── alembic/
├── tests/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

# ⚡ Quick Start

## Clone Repository

```bash
git clone https://github.com/abizaid24/airlynk-backend.git

cd airlynk-backend
```

---

## Create Virtual Environment

### Windows

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

### Linux / macOS

```bash
python3 -m venv .venv

source .venv/bin/activate
```

---

## Install Dependencies

```bash
pip install --upgrade pip

pip install -r requirements.txt
```

---

## Configure Environment

Copy the example environment file.

```bash
cp .env.example .env
```

Default configuration uses SQLite.

For PostgreSQL:

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/airlynk
```

---

## Run Application

```bash
uvicorn app.main:app --reload
```

Swagger Documentation

```
http://127.0.0.1:8000/docs
```

---

# 🐳 Docker

```bash
docker compose up --build
```

Swagger

```
http://localhost:8000/docs
```

---

# 🔌 API Modules

| Module | Endpoint |
|---------|----------|
| Authentication | /api/v1/auth |
| Users | /api/v1/users |
| Flights | /api/v1/flights |
| Orders | /api/v1/orders |
| Seats | /api/v1/seats |
| Payments | /api/v1/payments |
| AI Assistant | /api/v1/ai |
| Reviews | /api/v1/reviews |
| Price Alerts | /api/v1/price-alerts |
| Admin | /api/v1/admin |

---

# 👤 Demo Accounts

| Role | Email | Password |
|------|-------|----------|
| Admin | admin@airlynk.demo | Admin@12345 |
| User | demo@airlynk.demo | Demo@12345 |

Development OTP

```
123456
```

---

# 🧪 Running Tests

```bash
pytest -q
```

---

# 📸 Screenshots

> Add screenshots here.

- Home Page
- Flight Search
- Seat Selection
- Booking Flow
- Swagger UI
- AI Assistant
- Admin Dashboard

---

# 🌟 Why AirLynk?

AirLynk AI showcases modern backend engineering through:

- Production-ready FastAPI architecture
- Secure authentication
- Modular code organization
- AI-powered workflows
- Payment integration
- Background task scheduling
- Database-first seat locking
- Scalable REST APIs

It serves as a portfolio project demonstrating real-world backend development practices and AI integration.

---

# 🚀 Future Improvements

- Flight Cancellation & Refunds
- Multi-Currency Support
- Real-Time Flight Status
- WebSocket Notifications
- Kubernetes Deployment
- CI/CD with GitHub Actions
- Redis Caching
- Microservices Architecture

---

# 📄 License

Licensed under the MIT License.

---

# 👨‍💻 Author

## Hafiz Abi Zaid

Python Backend Developer • FastAPI • Agentic AI

📧 **hafizabizaid@gmail.com**

🌐 **https://github.com/abizaid24**

---

<div align="center">

### ⭐ If you found this project helpful, consider giving it a Star!

Building scalable backend systems with Python & AI.

</div>
