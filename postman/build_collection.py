"""Builds TripTest.postman_collection.json (Postman v2.1).

The collection is generated so its JavaScript lives in reviewable source rather than inside
escaped JSON strings. Edit this file, run `python postman/build_collection.py`, commit both.
The JSON imports into the Postman app as a normal collection.
"""

import json
import uuid
from pathlib import Path
from typing import Any

OUT = Path(__file__).with_name("TripTest.postman_collection.json")
NAMESPACE = uuid.UUID("6f1c2a52-5d0e-4c55-9a7e-1b2b9c3d4e5f")

# --------------------------------------------------------------------------- shared scripts

COLLECTION_PRE_REQUEST = r"""
// Correlate every call with the service logs.
pm.request.headers.upsert({ key: 'X-Request-ID', value: 'newman-' + pm.variables.replaceIn('{{$guid}}') });
"""

COLLECTION_TESTS = r"""
const budget = Number(pm.environment.get('max_response_ms') || 2000);
pm.test(`[common] responds within ${budget} ms`, () => pm.expect(pm.response.responseTime).to.be.below(budget));
if (pm.response.code >= 400) {
    pm.test('[common] error uses the standard envelope', () => {
        const body = pm.response.json();
        pm.expect(body).to.have.property('error');
        pm.expect(body.error.code).to.match(/^[A-Z][A-Z0-9_]+$/);
        pm.expect(body.error.message).to.be.a('string').and.not.empty;
    });
}
"""

HELPERS = r"""
// Shared helpers (each script runs in its own sandbox, so they are inlined).
const randomCode = () => 'Q' + Array.from({ length: 2 }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join('');
const isoDate = (d) => d.toISOString().slice(0, 10);
const daysFromNow = (days, hourUtc) => { const d = new Date(); d.setUTCDate(d.getUTCDate() + days); d.setUTCHours(hourUtc, 0, 0, 0); return d; };
const dob = (type, travel) => {
    const d = new Date(travel);
    if (type === 'adult') d.setUTCFullYear(d.getUTCFullYear() - 34);
    if (type === 'child') d.setUTCFullYear(d.getUTCFullYear() - 6);
    if (type === 'infant') d.setUTCDate(d.getUTCDate() - 300);
    return isoDate(d);
};
const passenger = (type, travel, passport) => ({
    type, first_name: 'Postman', last_name: type.charAt(0).toUpperCase() + type.slice(1),
    date_of_birth: dob(type, travel), passport_number: passport ? 'P' + Math.floor(1e6 + Math.random() * 9e6) : null,
    nationality: 'IN'
});
"""


def uid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, name))


def script(kind: str, source: str) -> dict[str, Any]:
    return {
        "listen": kind,
        "script": {"type": "text/javascript", "exec": source.strip().splitlines()},
    }


def request(
    name: str,
    method: str,
    url: str,
    tests: str,
    pre: str = "",
    body: str | None = None,
    headers: dict[str, str] | None = None,
    auth: str = "inherit",
    description: str = "",
) -> dict[str, Any]:
    raw_url = url if url.startswith("{{") else "{{base_url}}" + url
    req: dict[str, Any] = {
        "method": method,
        "header": [{"key": k, "value": v} for k, v in (headers or {}).items()],
        "url": raw_url,
        "description": description,
    }
    if body is not None:
        req["body"] = {"mode": "raw", "raw": body, "options": {"raw": {"language": "json"}}}
    if auth == "none":
        req["auth"] = {"type": "noauth"}
    events = [script("test", tests)]
    if pre:
        events.insert(0, script("prerequest", HELPERS + pre))
    return {"name": name, "id": uid(name), "event": events, "request": req}


def folder(name: str, description: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"name": name, "id": uid("folder:" + name), "description": description, "item": items}


ADMIN = {"X-Admin-Token": "{{admin_token}}"}
SUPPLIER = {"X-Api-Key": "{{supplier_api_key}}"}
JSON_HEADERS = {"Content-Type": "application/json"}


# --------------------------------------------------------------------------- folders


def health() -> dict[str, Any]:
    return folder(
        "00 Health",
        "All services up before anything else runs.",
        [
            request(
                "Booking service health",
                "GET",
                "/health",
                auth="none",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('booking-service reports ok', () => {
    const body = pm.response.json();
    pm.expect(body.status).to.eql('ok');
    pm.expect(body.service).to.eql('booking-service');
});
""",
            ),
            request(
                "Supplier service health",
                "GET",
                "{{supplier_url}}/health",
                auth="none",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('supplier-service reports ok', () => pm.expect(pm.response.json().service).to.eql('supplier-service'));
""",
            ),
        ],
    )


def setup() -> dict[str, Any]:
    return folder(
        "01 Setup",
        "Isolated test data through the test hooks: a fresh agent and two flights on a random "
        "route, so the run never collides with other runs or seeded data.",
        [
            request(
                "Create test agent",
                "POST",
                "/admin/agents",
                headers={**ADMIN, **JSON_HEADERS},
                auth="none",
                body='{\n  "email": "{{agent_email}}",\n  "name": "Postman Agent",\n'
                '  "agency_name": "Newman Travels",\n  "password": "{{agent_password}}",\n'
                '  "initial_balance": {{initial_balance}}\n}',
                pre=r"""
pm.collectionVariables.set('agent_email', `newman.${Date.now()}.${Math.floor(Math.random() * 1e6)}@agents.example.com`);
pm.collectionVariables.set('agent_password', 'Nm!' + Math.random().toString(36).slice(2, 12));
pm.collectionVariables.set('initial_balance', 100000);
""",
                tests=r"""
pm.test('status 201', () => pm.response.to.have.status(201));
const body = pm.response.json();
pm.test('agent id issued', () => pm.expect(body.id).to.match(/^AG/));
pm.test('wallet opened with the requested balance', () => pm.expect(body.balance).to.eql(100000));
pm.collectionVariables.set('agent_id', body.id);
""",
            ),
            request(
                "Create flight (outbound)",
                "POST",
                "{{supplier_url}}/admin/flights",
                headers={**SUPPLIER, **JSON_HEADERS},
                auth="none",
                body='{\n  "origin": "{{origin}}",\n  "destination": "{{destination}}",\n'
                '  "depart_at": "{{depart_at}}",\n  "price": 5000,\n  "seats": 20\n}',
                pre=r"""
let origin = randomCode(), destination = randomCode();
while (destination === origin) destination = randomCode();
const departure = daysFromNow(10, 4);   // 04:00 UTC = 09:30 IST, same local date
pm.collectionVariables.set('origin', origin);
pm.collectionVariables.set('destination', destination);
pm.collectionVariables.set('depart_at', departure.toISOString());
pm.collectionVariables.set('depart_date', isoDate(departure));
""",
                tests=r"""
pm.test('status 201', () => pm.response.to.have.status(201));
const flight = pm.response.json();
pm.test('flight on the requested route', () => {
    pm.expect(flight.origin).to.eql(pm.collectionVariables.get('origin'));
    pm.expect(flight.destination).to.eql(pm.collectionVariables.get('destination'));
});
pm.collectionVariables.set('flight_id', flight.id);
pm.collectionVariables.set('flight_price', flight.price);
""",
            ),
            request(
                "Create flight (two days later)",
                "POST",
                "{{supplier_url}}/admin/flights",
                headers={**SUPPLIER, **JSON_HEADERS},
                auth="none",
                body='{\n  "origin": "{{origin}}",\n  "destination": "{{destination}}",\n'
                '  "depart_at": "{{later_depart_at}}",\n  "price": 6200,\n  "seats": 20\n}',
                pre=r"""
pm.collectionVariables.set('later_depart_at', daysFromNow(12, 4).toISOString());
""",
                tests=r"""
pm.test('status 201', () => pm.response.to.have.status(201));
pm.collectionVariables.set('later_flight_id', pm.response.json().id);
pm.collectionVariables.set('later_flight_price', pm.response.json().price);
""",
            ),
        ],
    )


def auth() -> dict[str, Any]:
    return folder(
        "02 Auth",
        "JWT login. The token is chained into every later request through collection auth.",
        [
            request(
                "Login with wrong password",
                "POST",
                "/auth/login",
                auth="none",
                headers=JSON_HEADERS,
                body='{"email": "{{agent_email}}", "password": "not-the-password"}',
                tests=r"""
pm.test('status 401', () => pm.response.to.have.status(401));
pm.test('code INVALID_CREDENTIALS', () => pm.expect(pm.response.json().error.code).to.eql('INVALID_CREDENTIALS'));
pm.test('no token leaked', () => pm.expect(pm.response.text()).not.to.include('access_token'));
""",
            ),
            request(
                "Login",
                "POST",
                "/auth/login",
                auth="none",
                headers=JSON_HEADERS,
                body='{"email": "{{agent_email}}", "password": "{{agent_password}}"}',
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const body = pm.response.json();
pm.test('bearer token issued', () => {
    pm.expect(body.token_type.toLowerCase()).to.eql('bearer');
    pm.expect(body.access_token.split('.')).to.have.lengthOf(3);
});
pm.test('profile belongs to the new agent', () => pm.expect(body.agent.id).to.eql(pm.collectionVariables.get('agent_id')));
pm.collectionVariables.set('token', body.access_token);
""",
            ),
            request(
                "Who am I",
                "GET",
                "/auth/me",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('same agent', () => pm.expect(pm.response.json().email).to.eql(pm.collectionVariables.get('agent_email')));
""",
            ),
            request(
                "Who am I without a token",
                "GET",
                "/auth/me",
                auth="none",
                tests=r"""
pm.test('status 401', () => pm.response.to.have.status(401));
pm.test('code UNAUTHORIZED', () => pm.expect(pm.response.json().error.code).to.eql('UNAUTHORIZED'));
""",
            ),
        ],
    )


def search() -> dict[str, Any]:
    return folder(
        "03 Search",
        "Seeded network and the dedicated route.",
        [
            request(
                "Search seeded DEL-BOM",
                "GET",
                "/flights/search?origin=DEL&destination=BOM&departure_date={{seed_date}}&sort=price_asc",
                pre=r"""
pm.collectionVariables.set('seed_date', isoDate(daysFromNow(7, 6)));
""",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const body = pm.response.json();
pm.test('seeded flights found', () => pm.expect(body.items).to.not.be.empty);
pm.test('sorted by price, low to high', () => {
    const prices = body.items.map((f) => f.price);
    pm.expect(prices).to.eql([...prices].sort((a, b) => a - b));
});
pm.test('local times carry an offset', () => body.items.forEach((f) => pm.expect(f.departure_local).to.match(/\+05:30$/)));
""",
            ),
            request(
                "Search the dedicated route",
                "GET",
                "/flights/search?origin={{origin}}&destination={{destination}}&departure_date={{depart_date}}",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const body = pm.response.json();
pm.test('exactly the flight created in setup', () => {
    pm.expect(body.total).to.eql(1);
    pm.expect(body.items[0].id).to.eql(pm.collectionVariables.get('flight_id'));
    pm.expect(body.items[0].price).to.eql(Number(pm.collectionVariables.get('flight_price')));
});
""",
            ),
            request(
                "Search with return before departure",
                "GET",
                "/flights/search?origin={{origin}}&destination={{destination}}"
                "&departure_date={{depart_date}}&return_date={{day_before}}",
                pre=r"""
const d = new Date(pm.collectionVariables.get('depart_date'));
d.setUTCDate(d.getUTCDate() - 1);
pm.collectionVariables.set('day_before', isoDate(d));
""",
                tests=r"""
pm.test('status 422', () => pm.response.to.have.status(422));
pm.test('points at return_date', () => pm.expect(pm.response.json().error.details[0].field).to.eql('return_date'));
""",
            ),
            request(
                "Search hotels in Goa",
                "GET",
                "/hotels/search?city=GOI&check_in={{check_in}}&check_out={{check_out}}&rooms=1&adults=2",
                pre=r"""
pm.collectionVariables.set('check_in', isoDate(daysFromNow(20, 6)));
pm.collectionVariables.set('check_out', isoDate(daysFromNow(23, 6)));
""",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const body = pm.response.json();
pm.test('hotels found', () => pm.expect(body.items).to.not.be.empty);
pm.test('three nights priced', () => body.items.forEach((h) => {
    pm.expect(h.nights).to.eql(3);
    pm.expect(h.total_price).to.be.closeTo(h.price_per_night * 3, 0.01);
}));
""",
            ),
        ],
    )


BOOKING_PRE = r"""
const travel = new Date(pm.collectionVariables.get('depart_at'));
pm.collectionVariables.set('booking_body', JSON.stringify({
    type: 'flight',
    item_id: pm.collectionVariables.get('flight_id'),
    expected_unit_price: Number(pm.collectionVariables.get('flight_price')),
    passengers: [passenger('adult', travel, false)]
}, null, 2));
pm.collectionVariables.set('idempotency_key', pm.variables.replaceIn('{{$guid}}'));
"""


def bookings() -> dict[str, Any]:
    key = {"Idempotency-Key": "{{idempotency_key}}", **JSON_HEADERS}
    return folder(
        "04 Booking",
        "Create, replay and read a booking. Shows request chaining: the body, key and id flow "
        "from one request into the next through collection variables.",
        [
            request(
                "Create booking without Idempotency-Key",
                "POST",
                "/bookings",
                headers=JSON_HEADERS,
                body="{{booking_body}}",
                pre=BOOKING_PRE,
                tests=r"""
pm.test('status 400', () => pm.response.to.have.status(400));
pm.test('code IDEMPOTENCY_KEY_REQUIRED', () => pm.expect(pm.response.json().error.code).to.eql('IDEMPOTENCY_KEY_REQUIRED'));
""",
            ),
            request(
                "Create booking",
                "POST",
                "/bookings",
                headers=key,
                body="{{booking_body}}",
                tests=r"""
pm.test('status 201', () => pm.response.to.have.status(201));
const booking = pm.response.json();
pm.test('confirmed at the searched price', () => {
    pm.expect(booking.status).to.eql('CONFIRMED');
    pm.expect(booking.total_amount).to.eql(Number(pm.collectionVariables.get('flight_price')));
});
pm.test('id format TC + 8 hex', () => pm.expect(booking.id).to.match(/^TC[0-9A-F]{8}$/));
pm.collectionVariables.set('booking_id', booking.id);
pm.collectionVariables.set('booking_total', booking.total_amount);
""",
            ),
            request(
                "Replay with the same key",
                "POST",
                "/bookings",
                headers=key,
                body="{{booking_body}}",
                tests=r"""
pm.test('status 200 (replay, not a new booking)', () => pm.response.to.have.status(200));
pm.test('Idempotent-Replayed header', () => pm.response.to.have.header('Idempotent-Replayed', 'true'));
pm.test('same booking returned', () => pm.expect(pm.response.json().id).to.eql(pm.collectionVariables.get('booking_id')));
""",
            ),
            request(
                "Same key, different body",
                "POST",
                "/bookings",
                headers=key,
                body="{{changed_body}}",
                pre=r"""
const body = JSON.parse(pm.collectionVariables.get('booking_body'));
body.passengers.push(passenger('adult', new Date(pm.collectionVariables.get('depart_at')), false));
pm.collectionVariables.set('changed_body', JSON.stringify(body));
""",
                tests=r"""
pm.test('status 422', () => pm.response.to.have.status(422));
pm.test('code IDEMPOTENCY_KEY_REUSED', () => pm.expect(pm.response.json().error.code).to.eql('IDEMPOTENCY_KEY_REUSED'));
""",
            ),
            request(
                "Get booking",
                "GET",
                "/bookings/{{booking_id}}",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const booking = pm.response.json();
pm.test('one adult passenger', () => {
    pm.expect(booking.passengers).to.have.lengthOf(1);
    pm.expect(booking.passengers[0].type).to.eql('adult');
});
pm.test('not modified yet', () => pm.expect(booking.modification_count).to.eql(0));
""",
            ),
            request(
                "Booking history",
                "GET",
                "/bookings?status=CONFIRMED",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('exactly one booking, ours', () => {
    const body = pm.response.json();
    pm.expect(body.total).to.eql(1);
    pm.expect(body.items[0].id).to.eql(pm.collectionVariables.get('booking_id'));
});
""",
            ),
            request(
                "Wallet charged once",
                "GET",
                "/wallet",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const expected = Number(pm.collectionVariables.get('initial_balance')) - Number(pm.collectionVariables.get('booking_total'));
pm.test(`balance is ${expected} (charged once despite the replay)`, () => pm.expect(pm.response.json().balance).to.eql(expected));
""",
            ),
        ],
    )


def fare_change() -> dict[str, Any]:
    return folder(
        "05 Fare change",
        "The supplier re-prices the later flight; booking at the old price is refused.",
        [
            request(
                "Supplier re-prices the later flight",
                "POST",
                "{{supplier_url}}/control/behaviour",
                headers={**SUPPLIER, **JSON_HEADERS},
                auth="none",
                body='{"mode": "price_changed", "target": "{{later_flight_id}}"}',
                tests="pm.test('status 200', () => pm.response.to.have.status(200));",
            ),
            request(
                "Book at the old price",
                "POST",
                "/bookings",
                headers={"Idempotency-Key": "{{idempotency_key}}", **JSON_HEADERS},
                body="{{stale_body}}",
                pre=r"""
pm.collectionVariables.set('stale_body', JSON.stringify({
    type: 'flight', item_id: pm.collectionVariables.get('later_flight_id'),
    expected_unit_price: Number(pm.collectionVariables.get('later_flight_price')),
    passengers: [passenger('adult', new Date(pm.collectionVariables.get('later_depart_at')), false)]
}));
pm.collectionVariables.set('idempotency_key', pm.variables.replaceIn('{{$guid}}'));
""",
                tests=r"""
pm.test('status 409', () => pm.response.to.have.status(409));
const error = pm.response.json().error;
pm.test('code FARE_CHANGED', () => pm.expect(error.code).to.eql('FARE_CHANGED'));
pm.test('new price is 12% higher and shown to the agent', () => {
    const old = Number(pm.collectionVariables.get('later_flight_price'));
    pm.expect(error.details.expected_unit_price).to.eql(old);
    pm.expect(error.details.current_unit_price).to.be.closeTo(old * 1.12, 0.01);
});
""",
            ),
            request(
                "Supplier back to normal",
                "DELETE",
                "{{supplier_url}}/control/behaviour?target={{later_flight_id}}",
                headers=SUPPLIER,
                auth="none",
                tests="pm.test('status 200', () => pm.response.to.have.status(200));",
            ),
        ],
    )


def modification() -> dict[str, Any]:
    return folder(
        "06 Change travel date",
        "Move the booking two days later; the fare difference is charged.",
        [
            request(
                "Move to the later flight",
                "PATCH",
                "/bookings/{{booking_id}}/travel-date",
                headers=JSON_HEADERS,
                body='{"new_item_id": "{{later_flight_id}}", "expected_unit_price": {{later_flight_price}}}',
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const result = pm.response.json();
const difference = Number(pm.collectionVariables.get('later_flight_price')) - Number(pm.collectionVariables.get('flight_price'));
pm.test(`difference ${difference} charged`, () => {
    pm.expect(result.wallet_action).to.eql('CHARGED');
    pm.expect(result.fare_difference).to.eql(difference);
});
pm.test('booking now on the later flight', () => {
    pm.expect(result.booking.item_id).to.eql(pm.collectionVariables.get('later_flight_id'));
    pm.expect(result.booking.modification_count).to.eql(1);
});
pm.collectionVariables.set('booking_total', result.new_total);
pm.collectionVariables.set('travel_start', result.booking.travel_start);
""",
            ),
            request(
                "Difference in the ledger",
                "GET",
                "/wallet/transactions?booking_ref={{booking_id}}",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const latest = pm.response.json().items[0];
pm.test('latest entry is the MOD1 debit', () => {
    pm.expect(latest.type).to.eql('DEBIT');
    pm.expect(latest.reference).to.eql(pm.collectionVariables.get('booking_id') + ':MOD1');
});
""",
            ),
        ],
    )


def preview_at(name: str, hours: float, seconds: int, percentage: int) -> dict[str, Any]:
    return request(
        name,
        "GET",
        "/bookings/{{booking_id}}/refund-preview",
        headers={"X-Mock-Now": "{{mock_now}}"},
        pre=f"""
const start = new Date(pm.collectionVariables.get('travel_start'));
pm.collectionVariables.set('mock_now', new Date(start.getTime() - ({hours} * 3600 + {seconds}) * 1000).toISOString());
""",
        tests=f"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('refund {percentage}%', () => pm.expect(pm.response.json().refund_percentage).to.eql({percentage}));
""",
    )


def cancellation() -> dict[str, Any]:
    return folder(
        "07 Cancellation",
        "Refund boundaries through the X-Mock-Now test clock, then a real cancel.",
        [
            preview_at("Refund preview at 72h + 1s", 72, 1, 100),
            preview_at("Refund preview at exactly 72h", 72, 0, 50),
            preview_at("Refund preview at exactly 24h", 24, 0, 50),
            preview_at("Refund preview at 23h59m59s", 24, -1, 0),
            request(
                "Cancel",
                "POST",
                "/bookings/{{booking_id}}/cancel",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
const booking = pm.response.json();
pm.test('cancelled with a full refund (12 days out)', () => {
    pm.expect(booking.status).to.eql('CANCELLED');
    pm.expect(booking.refund_amount).to.eql(Number(pm.collectionVariables.get('booking_total')));
});
""",
            ),
            request(
                "Cancel again",
                "POST",
                "/bookings/{{booking_id}}/cancel",
                tests=r"""
pm.test('status 409', () => pm.response.to.have.status(409));
pm.test('code ALREADY_CANCELLED', () => pm.expect(pm.response.json().error.code).to.eql('ALREADY_CANCELLED'));
""",
            ),
            request(
                "Wallet back to the opening balance",
                "GET",
                "/wallet",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.test('every rupee returned', () => pm.expect(pm.response.json().balance).to.eql(Number(pm.collectionVariables.get('initial_balance'))));
""",
            ),
        ],
    )


def security() -> dict[str, Any]:
    return folder(
        "08 Access control",
        "Another agent cannot see this booking (IDOR).",
        [
            request(
                "Login as the demo agent",
                "POST",
                "/auth/login",
                auth="none",
                headers=JSON_HEADERS,
                body='{"email": "{{demo_email}}", "password": "{{demo_password}}"}',
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.collectionVariables.set('other_token', pm.response.json().access_token);
""",
            ),
            request(
                "Other agent reads our booking",
                "GET",
                "/bookings/{{booking_id}}",
                headers={"Authorization": "Bearer {{other_token}}"},
                auth="none",
                tests=r"""
pm.test('status 404, not 403 (ids cannot be probed)', () => pm.response.to.have.status(404));
pm.test('code BOOKING_NOT_FOUND', () => pm.expect(pm.response.json().error.code).to.eql('BOOKING_NOT_FOUND'));
pm.test('no passenger data leaked', () => pm.expect(pm.response.text()).not.to.include('passport'));
""",
            ),
        ],
    )


DATA_ROW_PRE = r"""
// Data-driven: values come from data/booking_validation.csv when run with -d,
// otherwise the defaults below (a plain valid booking) apply.
const row = (name, fallback) => (pm.iterationData.has(name) ? pm.iterationData.get(name) : fallback);
const counts = { adult: Number(row('adults', 1)), child: Number(row('children', 0)), infant: Number(row('infants', 0)) };
const withPassport = String(row('with_passport', 'false')) === 'true';
const travel = new Date(pm.collectionVariables.get('dd_depart_at'));
const passengers = [];
Object.entries(counts).forEach(([type, n]) => { for (let i = 0; i < n; i++) passengers.push(passenger(type, travel, withPassport)); });
pm.collectionVariables.set('dd_body', JSON.stringify({
    type: 'flight', item_id: pm.collectionVariables.get('dd_flight_id'),
    expected_unit_price: Number(pm.collectionVariables.get('dd_flight_price')), passengers
}));
pm.collectionVariables.set('dd_key', pm.variables.replaceIn('{{$guid}}'));
"""

DATA_ROW_TESTS = r"""
const row = (name, fallback) => (pm.iterationData.has(name) ? pm.iterationData.get(name) : fallback);
const status = Number(row('expected_status', 201));
const code = row('expected_code', '');
pm.test(`[${row('case', 'default')}] status ${status}`, () => pm.response.to.have.status(status));
if (code) {
    pm.test(`[${row('case', 'default')}] code ${code}`, () => pm.expect(pm.response.json().error.code).to.eql(code));
} else {
    pm.test(`[${row('case', 'default')}] booking confirmed`, () => pm.expect(pm.response.json().status).to.eql('CONFIRMED'));
}
"""


def data_driven() -> dict[str, Any]:
    return folder(
        "09 Validation (data-driven)",
        "Self-contained: run alone with `--folder` and `-d data/booking_validation.csv`; each CSV "
        "row creates its own flight and books it.",
        [
            request(
                "Flight for this data row",
                "POST",
                "{{supplier_url}}/admin/flights",
                headers={**SUPPLIER, **JSON_HEADERS},
                auth="none",
                body='{\n  "origin": "{{dd_origin}}",\n  "destination": "{{dd_destination}}",\n'
                '  "depart_at": "{{dd_depart_at}}",\n  "price": 3000,\n  "seats": 30,\n'
                '  "international": {{dd_international}}\n}',
                pre=r"""
let origin = randomCode(), destination = randomCode();
while (destination === origin) destination = randomCode();
pm.collectionVariables.set('dd_origin', origin);
pm.collectionVariables.set('dd_destination', destination);
pm.collectionVariables.set('dd_depart_at', daysFromNow(15, 5).toISOString());
pm.collectionVariables.set('dd_international', String(pm.iterationData.has('international') ? pm.iterationData.get('international') : false));
""",
                tests=r"""
pm.test('status 201', () => pm.response.to.have.status(201));
pm.collectionVariables.set('dd_flight_id', pm.response.json().id);
pm.collectionVariables.set('dd_flight_price', pm.response.json().price);
""",
            ),
            request(
                "Agent for this data row",
                "POST",
                "/auth/login",
                auth="none",
                headers=JSON_HEADERS,
                body='{"email": "{{demo_email}}", "password": "{{demo_password}}"}',
                description="The demo agent books here; each row uses its own flight, so rows "
                "are independent.",
                tests=r"""
pm.test('status 200', () => pm.response.to.have.status(200));
pm.collectionVariables.set('dd_token', pm.response.json().access_token);
""",
            ),
            request(
                "Book with the passenger mix from the row",
                "POST",
                "/bookings",
                headers={
                    "Idempotency-Key": "{{dd_key}}",
                    "Authorization": "Bearer {{dd_token}}",
                    **JSON_HEADERS,
                },
                auth="none",
                body="{{dd_body}}",
                pre=DATA_ROW_PRE,
                tests=DATA_ROW_TESTS,
            ),
        ],
    )


def build() -> dict[str, Any]:
    variables = [
        "agent_email", "agent_password", "initial_balance", "agent_id", "token", "origin",
        "destination", "depart_at", "depart_date", "flight_id", "flight_price",
        "later_depart_at", "later_flight_id", "later_flight_price", "seed_date", "day_before",
        "check_in", "check_out", "booking_body", "changed_body", "stale_body",
        "idempotency_key", "booking_id", "booking_total", "travel_start", "mock_now",
        "other_token", "dd_origin", "dd_destination", "dd_depart_at", "dd_international",
        "dd_flight_id", "dd_flight_price", "dd_token", "dd_body", "dd_key",
    ]  # fmt: skip
    return {
        "info": {
            "_postman_id": uid("collection"),
            "name": "TripTest API",
            "description": "Agent journey against the TripTest services: setup through test "
            "hooks, auth, search, idempotent booking, fare change, date change, refund "
            "boundaries, cancellation, access control and a data-driven validation folder. "
            "Every request has its own tests; collection-level tests check response time and "
            "the error envelope on every response.",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{token}}"}]},
        "event": [script("prerequest", COLLECTION_PRE_REQUEST), script("test", COLLECTION_TESTS)],
        "variable": [{"key": name, "value": ""} for name in variables],
        "item": [
            health(),
            setup(),
            auth(),
            search(),
            bookings(),
            fare_change(),
            modification(),
            cancellation(),
            security(),
            data_driven(),
        ],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
