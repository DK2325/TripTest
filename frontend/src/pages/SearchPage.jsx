import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatINR, formatLocal } from "../api.js";
import { Empty, ErrorBanner, Loading } from "../components/States.jsx";

const isoInDays = (days) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

const AIRLINES = ["IndiJet", "Air Bharat", "Gulf Wings", "Lion City Air", "Siam Sky"];
const CITIES = [
  ["GOI", "Goa"],
  ["DXB", "Dubai"],
  ["BKK", "Bangkok"],
];
const PAGE_SIZE = 5;

function FlightCard({ flight, onSelect, testId = "result-card" }) {
  return (
    <div className="result card" data-testid={testId} data-item-id={flight.id}>
      <div>
        <strong data-testid="result-airline">{flight.airline}</strong> {flight.flight_no}
        <div className="muted">
          {flight.origin} → {flight.destination}
          {flight.international && <span className="badge">International</span>}
        </div>
      </div>
      <div>
        <span data-testid="result-departure">{formatLocal(flight.departure_local)}</span>
        {" → "}
        <span data-testid="result-arrival">{formatLocal(flight.arrival_local)}</span>
        {flight.arrival_day_offset > 0 && (
          <span className="badge" data-testid="result-day-offset">
            +{flight.arrival_day_offset}
          </span>
        )}
        <div className="muted">
          {Math.floor(flight.duration_minutes / 60)}h {flight.duration_minutes % 60}m ·{" "}
          {flight.seats_available} seats left
        </div>
      </div>
      <div className="price" data-testid="result-price">
        {formatINR(flight.price)}
      </div>
      <button onClick={() => onSelect(flight)} data-testid="result-select">
        Select
      </button>
    </div>
  );
}

function HotelCard({ hotel, onSelect }) {
  return (
    <div className="result card" data-testid="result-card" data-item-id={hotel.id}>
      <div>
        <strong data-testid="result-name">{hotel.name}</strong>
        <div className="muted">
          {hotel.city_name} · {"★".repeat(hotel.stars)}
          {hotel.international && <span className="badge">International</span>}
        </div>
      </div>
      <div className="muted">
        {formatINR(hotel.price_per_night)} / night · {hotel.nights} nights
      </div>
      <div className="price" data-testid="result-price">
        {formatINR(hotel.total_price)}
      </div>
      <button onClick={() => onSelect(hotel)} data-testid="result-select">
        Select
      </button>
    </div>
  );
}

export default function SearchPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState("flights");
  const [flightForm, setFlightForm] = useState({
    origin: "DEL",
    destination: "BOM",
    departure_date: isoInDays(7),
    return_date: "",
    adults: 1,
    children: 0,
    infants: 0,
  });
  const [hotelForm, setHotelForm] = useState({
    city: "GOI",
    check_in: isoInDays(7),
    check_out: isoInDays(9),
    rooms: 1,
    adults: 2,
  });
  const [refine, setRefine] = useState({ sort: "price_asc", airline: "", max_price: "", min_stars: 1 });
  const [page, setPage] = useState(1);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const run = async (targetPage = 1, nextRefine = refine) => {
    setLoading(true);
    setError(null);
    setPage(targetPage);
    try {
      const common = { sort: nextRefine.sort, max_price: nextRefine.max_price, page: targetPage, page_size: PAGE_SIZE };
      const data =
        mode === "flights"
          ? await api.searchFlights({ ...flightForm, ...common, airline: nextRefine.airline })
          : await api.searchHotels({ ...hotelForm, ...common, min_stars: nextRefine.min_stars });
      setResult({ mode, ...data });
    } catch (err) {
      setResult(null);
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  const submit = (event) => {
    event.preventDefault();
    run(1);
  };

  const changeRefine = (patch) => {
    const next = { ...refine, ...patch };
    setRefine(next);
    if (result) run(1, next);
  };

  const select = (item) => {
    const search = mode === "flights" ? flightForm : hotelForm;
    navigate("/book", { state: { type: mode === "flights" ? "flight" : "hotel", item, search } });
  };

  const field = (form, setForm, name, props = {}) => (
    <input
      value={form[name]}
      onChange={(e) => setForm({ ...form, [name]: e.target.value })}
      data-testid={`search-${name.replace(/_/g, "-")}`}
      {...props}
    />
  );

  return (
    <section>
      <div className="tabs">
        <button
          className={mode === "flights" ? "active" : ""}
          onClick={() => { setMode("flights"); setResult(null); setError(null); }}
          data-testid="search-tab-flights"
        >
          Flights
        </button>
        <button
          className={mode === "hotels" ? "active" : ""}
          onClick={() => { setMode("hotels"); setResult(null); setError(null); }}
          data-testid="search-tab-hotels"
        >
          Hotels
        </button>
      </div>

      <form className="card search-form" onSubmit={submit} data-testid="search-form">
        {mode === "flights" ? (
          <>
            <label>From {field(flightForm, setFlightForm, "origin", { maxLength: 3 })}</label>
            <label>To {field(flightForm, setFlightForm, "destination", { maxLength: 3 })}</label>
            <label>Departure {field(flightForm, setFlightForm, "departure_date", { type: "date" })}</label>
            <label>Return (optional) {field(flightForm, setFlightForm, "return_date", { type: "date" })}</label>
            <label>Adults {field(flightForm, setFlightForm, "adults", { type: "number", min: 0, max: 9 })}</label>
            <label>Children {field(flightForm, setFlightForm, "children", { type: "number", min: 0, max: 9 })}</label>
            <label>Infants {field(flightForm, setFlightForm, "infants", { type: "number", min: 0, max: 9 })}</label>
          </>
        ) : (
          <>
            <label>
              City
              <select
                value={hotelForm.city}
                onChange={(e) => setHotelForm({ ...hotelForm, city: e.target.value })}
                data-testid="search-city"
              >
                {CITIES.map(([code, name]) => (
                  <option key={code} value={code}>{name}</option>
                ))}
              </select>
            </label>
            <label>Check-in {field(hotelForm, setHotelForm, "check_in", { type: "date" })}</label>
            <label>Check-out {field(hotelForm, setHotelForm, "check_out", { type: "date" })}</label>
            <label>Rooms {field(hotelForm, setHotelForm, "rooms", { type: "number", min: 1, max: 9 })}</label>
            <label>Adults {field(hotelForm, setHotelForm, "adults", { type: "number", min: 1, max: 18 })}</label>
          </>
        )}
        <button type="submit" disabled={loading} data-testid="search-submit">
          Search
        </button>
      </form>

      <ErrorBanner testId="results-error" error={error} />

      {(result || loading) && (
        <div className="refine card">
          <label>
            Sort
            <select value={refine.sort} onChange={(e) => changeRefine({ sort: e.target.value })} data-testid="results-sort">
              <option value="price_asc">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
              {mode === "flights" ? (
                <>
                  <option value="departure">Departure time</option>
                  <option value="duration">Shortest</option>
                </>
              ) : (
                <option value="stars_desc">Stars</option>
              )}
            </select>
          </label>
          {mode === "flights" ? (
            <label>
              Airline
              <select value={refine.airline} onChange={(e) => changeRefine({ airline: e.target.value })} data-testid="results-filter-airline">
                <option value="">All airlines</option>
                {AIRLINES.map((name) => (
                  <option key={name} value={name}>{name}</option>
                ))}
              </select>
            </label>
          ) : (
            <label>
              Min stars
              <select value={refine.min_stars} onChange={(e) => changeRefine({ min_stars: e.target.value })} data-testid="results-filter-stars">
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>{n}+</option>
                ))}
              </select>
            </label>
          )}
          <label>
            Max price
            <input
              type="number"
              value={refine.max_price}
              onChange={(e) => setRefine({ ...refine, max_price: e.target.value })}
              data-testid="results-filter-max-price"
            />
          </label>
          <button type="button" onClick={() => changeRefine({})} data-testid="results-filter-apply">
            Apply
          </button>
        </div>
      )}

      {loading && <Loading testId="results-loading" label="Searching live inventory..." />}

      {!loading && result && result.items.length === 0 && (
        <Empty testId="results-empty">No results match your search. Try another date or remove filters.</Empty>
      )}

      {!loading && result && result.items.length > 0 && (
        <div data-testid="results-list">
          <p className="muted" data-testid="results-count">
            {result.total} {result.mode === "flights" ? "flights" : "hotels"} found
          </p>
          {result.items.map((item) =>
            result.mode === "flights" ? (
              <FlightCard key={item.id} flight={item} onSelect={select} />
            ) : (
              <HotelCard key={item.id} hotel={item} onSelect={select} />
            ),
          )}
          {result.total_pages > 1 && (
            <div className="pagination">
              <button disabled={page <= 1} onClick={() => run(page - 1)} data-testid="results-prev">
                Previous
              </button>
              <span data-testid="results-page-info">
                Page {page} of {result.total_pages}
              </span>
              <button disabled={page >= result.total_pages} onClick={() => run(page + 1)} data-testid="results-next">
                Next
              </button>
            </div>
          )}
        </div>
      )}

      {!loading && result?.return_flights && (
        <div data-testid="return-results">
          <h3>Return flights</h3>
          {result.return_flights.length === 0 && <Empty testId="return-empty">No return flights.</Empty>}
          {result.return_flights.map((item) => (
            <FlightCard key={item.id} flight={item} onSelect={select} testId="return-card" />
          ))}
        </div>
      )}
    </section>
  );
}
