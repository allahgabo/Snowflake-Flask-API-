# Snowflake Flask API

A Flask REST API that exposes Snowflake tables as authenticated endpoints.

## Project structure

```
snowflake-api/
├── app.py                   # App factory & entry point
├── config.py                # Config loaded from .env
├── requirements.txt
├── .env.example             # Copy to .env and fill in values
├── auth/
│   ├── users.py             # User store + bcrypt helpers
│   └── __init__.py
├── db/
│   ├── snowflake_client.py  # Connection + query helpers
│   └── __init__.py
└── routes/
    ├── auth_routes.py       # /auth/*
    ├── snowflake_routes.py  # /api/*
    └── __init__.py
```

## Setup

```bash
cd snowflake-api
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your Snowflake credentials and secret keys
```

## Run

```bash
python app.py
# API available at http://localhost:5000
```

---

## Endpoints

### Auth

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/login` | None | Get a JWT token |
| POST | `/auth/register` | Admin JWT | Create a new user |
| GET | `/auth/me` | JWT | Get current user info |

### Snowflake data (all require JWT)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/tables` | JWT | List all tables |
| GET | `/api/tables/{table}/columns` | JWT | List columns of a table |
| GET | `/api/tables/{table}/data` | JWT | Paginated rows |
| GET | `/api/tables/{table}/data/{pk_col}/{pk_val}` | JWT | Single row by PK |
| POST | `/api/query` | Admin JWT | Run a custom SELECT |

---

## Usage examples

### 1. Login

```bash
curl -X POST http://localhost:5000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'
```

Response:
```json
{
  "access_token": "<JWT>",
  "token_type": "Bearer",
  "user": {"username": "admin", "role": "admin"}
}
```

### 2. Use token on protected endpoints

```bash
export TOKEN="<paste access_token here>"

# List tables
curl http://localhost:5000/api/tables \
  -H "Authorization: Bearer $TOKEN"

# Get data with pagination
curl "http://localhost:5000/api/tables/CUSTOMERS/data?limit=50&offset=0" \
  -H "Authorization: Bearer $TOKEN"

# Filter rows
curl "http://localhost:5000/api/tables/ORDERS/data?filter=STATUS=SHIPPED&limit=10" \
  -H "Authorization: Bearer $TOKEN"

# Fetch a single row by primary key
curl http://localhost:5000/api/tables/CUSTOMERS/data/CUSTOMER_ID/42 \
  -H "Authorization: Bearer $TOKEN"

# Run a custom SELECT (admin only)
curl -X POST http://localhost:5000/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT COUNT(*) FROM ORDERS WHERE STATUS = '\''PENDING'\''", "limit": 1}'
```

### 3. Create a new user (admin only)

```bash
curl -X POST http://localhost:5000/auth/register \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "password": "securepass", "role": "viewer"}'
```

---

## Security notes

- Change `SECRET_KEY` and `JWT_SECRET_KEY` in `.env` before deploying.
- Default admin credentials (`admin` / `admin123`) are for local development only — change them immediately.
- The `admin` role can run custom queries; `viewer` role can only read via table endpoints.
- Table and column names are validated against an allowlist (`[A-Za-z0-9_]`) to prevent SQL injection.
- Only `SELECT` statements are accepted in `/api/query`.
- JWT tokens expire after 1 hour by default (configurable via `JWT_ACCESS_TOKEN_EXPIRES`).
