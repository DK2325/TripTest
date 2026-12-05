// Thin fetch wrapper. Every call goes to /api (proxied to booking-service).
// Errors are normalised to ApiError so pages can show the server's message and code.

const TOKEN_KEY = "triptest.token";
const AGENT_KEY = "triptest.agent";

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const session = {
  token: () => localStorage.getItem(TOKEN_KEY),
  agent: () => JSON.parse(localStorage.getItem(AGENT_KEY) || "null"),
  save(token, agent) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(AGENT_KEY, JSON.stringify(agent));
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(AGENT_KEY);
  },
};

function firstFieldMessage(error) {
  const details = error?.details;
  if (Array.isArray(details) && details.length && details[0].message) {
    return details[0].message;
  }
  return error?.message;
}

async function request(method, path, { body, headers = {}, query } = {}) {
  const url = new URL(`/api${path}`, window.location.origin);
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
  });
  const token = session.token();
  const response = await fetch(url, {
    method,
    headers: {
      ...(body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) {
      session.clear();
      window.dispatchEvent(new Event("triptest:logout"));
    }
    const error = data?.error || {};
    throw new ApiError(
      response.status,
      error.code || "HTTP_ERROR",
      firstFieldMessage(error) || `Request failed (${response.status})`,
      error.details,
    );
  }
  return data;
}

export const api = {
  login: (email, password) => request("POST", "/auth/login", { body: { email, password } }),
  searchFlights: (query) => request("GET", "/flights/search", { query }),
  searchHotels: (query) => request("GET", "/hotels/search", { query }),
  createBooking: (body, idempotencyKey) =>
    request("POST", "/bookings", { body, headers: { "Idempotency-Key": idempotencyKey } }),
  listBookings: (query) => request("GET", "/bookings", { query }),
  getBooking: (id) => request("GET", `/bookings/${id}`),
  changeTravelDate: (id, newItemId, expectedUnitPrice) =>
    request("PATCH", `/bookings/${id}/travel-date`, {
      body: { new_item_id: newItemId, expected_unit_price: expectedUnitPrice },
    }),
  refundPreview: (id) => request("GET", `/bookings/${id}/refund-preview`),
  cancelBooking: (id) => request("POST", `/bookings/${id}/cancel`),
  wallet: () => request("GET", "/wallet"),
  transactions: (query) => request("GET", "/wallet/transactions", { query }),
};

// Same pricing as booking-service (policy.flight_total): the unit fare for every seated
// passenger plus 10% of it, rounded to the paisa, per infant. The server re-confirms the fare,
// so this is only what the agent is shown before confirming.
export const INFANT_FARE_RATIO = 0.1;

export function flightTotal(unitPrice, seated, infants) {
  const infantFare = Math.round(unitPrice * INFANT_FARE_RATIO * 100) / 100;
  return Math.round((unitPrice * seated + infantFare * infants) * 100) / 100;
}

// Today in the agent's calendar (IST), which is what the server validates dates against.
export const agentToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

export const formatINR = (value) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value ?? 0);

export const formatLocal = (iso) => {
  // "2026-12-10T23:10:00+05:30" -> "10 Dec, 23:10" in the airport's own local time
  const [datePart, timePart] = iso.split("T");
  const [year, month, day] = datePart.split("-").map(Number);
  const label = new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    timeZone: "UTC",
  });
  return `${label}, ${timePart.slice(0, 5)}`;
};

export const newIdempotencyKey = () =>
  (crypto.randomUUID && crypto.randomUUID()) ||
  `${Date.now()}-${Math.random().toString(16).slice(2)}`;
