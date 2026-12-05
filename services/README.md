# services — the system under test

Three FastAPI services sharing one Docker image and one `common` package.

| Service | Port | Swagger | Auth |
|---|---|---|---|
| booking-service | 8001 | http://localhost:8001/docs | `Authorization: Bearer <jwt>` (admin: `X-Admin-Token`) |
| wallet-service | 8002 | http://localhost:8002/docs | `X-Internal-Token` |
| supplier-service | 8003 | http://localhost:8003/docs | `X-Api-Key` |

```
common/            bugs.py (BUG_MODE switches), errors.py (error envelope), clock.py (X-Mock-Now),
                   web.py (app factory, request-id tracing), db.py, seed_agents.py
booking_service/   routers/ (HTTP), logic.py (orchestration), policy.py (pure rules),
                   clients.py (supplier + wallet HTTP clients), repository.py, timeutils.py
wallet_service/    balances + append-only ledger, idempotent debit/refund
supplier_service/  inventory, quotes, reservations, behaviour.py (failure injection)
```

Run: `make up` (or `docker compose up -d --build --wait`). Reset data: `make seed`.

Demo logins (password `Travel@123`): `riya@skyways.example.com` (₹5,00,000),
`arjun@globetrek.example.com` (₹1,50,000), `meera@budgettrips.example.com` (₹5,000, for the
insufficient-funds path).

Supplier failure injection:
```bash
curl -X POST localhost:8003/control/behaviour -H "X-Api-Key: supplier-dev-key" \
     -H "content-type: application/json" -d '{"mode": "price_changed", "target": "DEL-BOM"}'
curl -X DELETE "localhost:8003/control/behaviour" -H "X-Api-Key: supplier-dev-key"   # reset all
```
