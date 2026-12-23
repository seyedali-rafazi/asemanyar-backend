<div align="center">

<img src="./assets/Asemanyar-logo.png" alt="Asemanyar Logo" width="140" />

# Asemanyar (آسمان‌یار) — Backend API

**Async FastAPI backend for real-time flight tracking, scheduled global caching, airspace data, and user authentication**

Powered by **AirLabs API**, **SQLAlchemy Async (PostgreSQL / Neon)**, **JWT & Google OAuth2**, and **WebSockets**.

[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Async%20(Neon)-4169e1?logo=postgresql&logoColor=white)](https://neon.tech/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-d71f00)](https://www.sqlalchemy.org/)
[![WebSockets](https://img.shields.io/badge/WebSockets-Live%20Stream-1f2937)](https://websockets.readthedocs.io/)
[![JWT](https://img.shields.io/badge/Auth-JWT%20%2B%20Google%20OAuth2-000000?logo=jsonwebtokens&logoColor=white)](https://jwt.io/)

</div>

---

## 🌐 Live Links

- **Frontend App:** [https://www.asemanyar.ir/](https://www.asemanyar.ir/)
- **Swagger UI Docs:** [https://asemanyar-backend.onrender.com/docs](https://asemanyar-backend.onrender.com/docs)
- **ReDoc Docs:** [https://asemanyar-backend.onrender.com/redoc](https://asemanyar-backend.onrender.com/redoc)

---

## Features

- ✈️ **AirLabs v9 Live Integration**: Fetches global flight vectors and enriches them into UI-ready models (`Aircraft`, `AircraftDetail`, airline info, altitude/speed conversions, routes, and tracks).
- ⏱️ **Scheduled Background Sync Worker**: Periodically refreshes the global aircraft cache (`sync_worker.py`) at a configurable interval while enforcing a strict 24-hour upstream API quota.
- 🛡️ **Persistent Cache & Offline Fallback**: Disk-backed snapshot (`app/data/aircraft_cache.json`) and built-in sample data (`app/data/SampleData.json`) ensure instant responses even without an API key or during rate limits.
- 🔐 **Authentication & User Accounts**:
  - Email/password registration and login with `bcrypt` password hashing
  - JWT Bearer authentication (`python-jose`)
  - **Google OAuth2** authorization flow (`/api/v1/auth/google/login` & `/callback`)
  - Async **PostgreSQL (Neon)** storage via SQLAlchemy 2.0 + `asyncpg`
- 🔎 **Rich Airspace Filtering**: Filter live aircraft by bounding box (`lamin`, `lomin`, `lamax`, `lomax`), search query, airline, aircraft type, origin, destination, country, squawk, altitude range, speed range, and ground/airborne status.
- 🛫 **Airports & Ground Antennas**: Built-in reference databases for airports (`iran_airports.json`) and radar / ADS-B stations (`iran_antennas.json`).
- 🔄 **Real-Time WebSocket Streaming**: Live endpoint (`/api/v1/ws/live`) pushing periodic aircraft updates to connected clients.
- ⚡ **Performance & DX**: GZip compression middleware for large JSON payloads, configurable CORS, structured logging, and auto-generated OpenAPI docs.

---

## Quick Start

### 1. Prerequisites

- **Python 3.10+**
- **pip**
- *(Optional)* AirLabs API key — falls back to cached/sample data if omitted
- *(Optional)* PostgreSQL / Neon database URL for authentication endpoints

### 2. Create Virtual Environment & Install Dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Main settings in `.env`:

```env
# Server Settings
HOST=0.0.0.0
PORT=8000
DEBUG=true

# AirLabs API Configuration (https://airlabs.co/docs/flights)
AIRLABS_API_KEY=your-airlabs-api-key-here
AIRLABS_BASE_URL=https://airlabs.co/api/v9

# Scheduled Sync & Quota Protection
AIRLABS_SYNC_INTERVAL_HOURS=4
AIRLABS_SYNC_INTERVAL_SECONDS=14400
AIRLABS_MAX_DAILY_REQUESTS=10
AIRLABS_FETCH_GLOBAL=true
AIRLABS_AUTO_SYNC_ENABLED=true
AIRLABS_CACHE_FILE=app/data/aircraft_cache.json

# Optional Proxy
PROXY_URL=
USE_SYSTEM_PROXY=false

# Default Bounding Box (Iran airspace)
DEFAULT_LAMIN=24.0
DEFAULT_LOMIN=44.0
DEFAULT_LAMAX=40.0
DEFAULT_LOMAX=64.0

# CORS Allowed Origins
CORS_ORIGINS=["http://localhost:5173","http://localhost:3000","https://www.asemanyar.ir","http://127.0.0.1:5173","http://127.0.0.1:3000"]

# Database (Neon PostgreSQL)
DATABASE_URL=postgresql://user:password@host/neondb?sslmode=require

# JWT Authentication
JWT_SECRET_KEY=change-this-to-a-strong-random-secret
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=10080

# Google OAuth2
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=
FRONTEND_URL=https://www.asemanyar.ir
```

### 4. Run the Server

Using the runner script:
```bash
python run.py
```

Or directly via Uvicorn:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- **API Base:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

---

## API Endpoints Overview

### Health & Info
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Root metadata, provider mode, and endpoint index |
| `GET` | `/health` | Health check, cache status, and AirLabs quota status |

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/auth/register` | Register a new user account and issue a JWT |
| `POST` | `/api/v1/auth/login` | Sign in with email and password |
| `GET` | `/api/v1/auth/me` | Get the current authenticated user |
| `POST` | `/api/v1/auth/logout` | Sign out current user |
| `GET` | `/api/v1/auth/google/login` | Initiate Google OAuth2 sign-in flow |
| `GET` | `/api/v1/auth/google/callback` | Handle Google OAuth2 callback and issue JWT |

### Aircraft, Cache & Tracks
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/aircraft` | List enriched live aircraft with query filters |
| `GET` | `/api/v1/aircraft/{aircraft_id}` | Full telemetry, route, and details for one aircraft |
| `GET` | `/api/v1/aircraft/{aircraft_id}/track` | Flight trajectory waypoints for a specific aircraft |
| `GET` | `/api/v1/aircraft/cache/status` | Global cache health, sync timestamps, and 24h quota |
| `POST` | `/api/v1/aircraft/cache/sync` | Manually trigger a background cache sync (if quota permits) |
| `GET` | `/api/v1/tracks/all` | Aggregated track waypoints |

### Flights, States & Metrics
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/flights/all` | Raw cached AirLabs flight objects |
| `GET` | `/api/v1/flights/aircraft/{icao24}` | Flights matching a specific ICAO24 address |
| `GET` | `/api/v1/states/all` | Current cached flight state vectors |
| `GET` | `/api/v1/stats` | Active airspace metrics (total, airborne, airlines count) |

### Airports, Antennas & WebSocket
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/airports` | Airport reference database |
| `GET` | `/api/v1/airports/{code}` | Airport details by ICAO/IATA code |
| `GET` | `/api/v1/antennas` | Ground radar & ADS-B receiver stations |
| `GET` | `/api/v1/antennas/{antenna_id}` | Antenna station details |
| `WS`  | `/api/v1/ws/live` | Real-time WebSocket live aircraft stream |

---

## Project Structure

```
backend/
├── app/
│   ├── api/v1/
│   │   ├── endpoints/            # aircraft, airports, antennas, auth, flights, states, stats, tracks, websocket
│   │   └── router.py             # API v1 router registration
│   ├── core/                     # config, database, logging, security (JWT/bcrypt)
│   ├── data/                     # aircraft_cache.json, SampleData.json, iran_airports.json, iran_antennas.json
│   ├── models/                   # SQLAlchemy ORM models (User)
│   ├── schemas/                  # Pydantic request/response schemas
│   ├── services/                 # airlabs_service, fleet_cache_manager, flight_enricher, cache_service, sync_worker, sample_data_service
│   └── main.py                   # FastAPI application entrypoint & lifespan
├── assets/
│   └── Asemanyar-logo.png        # Brand logo
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   └── test_auth.py
├── asemanha_postman_collection.json
├── conftest.py
├── requirements.txt
└── run.py
```

---

## 📮 Postman Collection

A preconfigured Postman collection is included at [`./asemanha_postman_collection.json`](./asemanha_postman_collection.json).

1. Open **Postman** and click **Import**.
2. Select `asemanha_postman_collection.json`.
3. Use the included collection variables (`baseUrl = http://localhost:8000`, `apiPrefix = /api/v1`).

---

## Running Tests

Run the test suite with `pytest`:

```bash
pytest tests -v
```

---

## License

This project is private and proprietary. Unauthorized copying, modification, or distribution is prohibited.
