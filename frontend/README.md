# frontend — agent portal

React 18 + Vite. Pages: login, search (flights/hotels, sort, filter, pagination), booking form
with the fare-change confirmation dialog, booking history with cancel + refund preview, change travel date (fare difference shown
before confirming), wallet.

- Every interactive element has a `data-testid`; the Selenium page objects use nothing else.
- Each page has explicit loading (`*-loading`), empty (`*-empty`) and error (`*-error`) states.
- The app calls `/api/...` on its own origin. nginx (container) and the Vite dev server both
  proxy `/api` to booking-service, so there is no CORS and no build-time API URL.

```bash
docker compose up -d frontend      # http://localhost:3000
# or, for development with hot reload against the running services:
npm install && npm run dev         # http://localhost:5173
```
