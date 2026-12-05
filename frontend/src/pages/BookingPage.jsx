import { useMemo, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, formatINR, formatLocal, newIdempotencyKey } from "../api.js";
import { ErrorBanner, Modal } from "../components/States.jsx";

const INFANT_FARE_RATIO = 0.1;

function passengerSlots(type, search) {
  if (type === "hotel") {
    return Array.from({ length: Number(search.adults) || 1 }, () => "adult");
  }
  return [
    ...Array(Number(search.adults) || 0).fill("adult"),
    ...Array(Number(search.children) || 0).fill("child"),
    ...Array(Number(search.infants) || 0).fill("infant"),
  ];
}

function estimatedTotal(type, item, slots, unitPrice) {
  if (type === "hotel") return (item.total_price / item.price_per_night) * unitPrice;
  const seated = slots.filter((t) => t !== "infant").length;
  const infants = slots.length - seated;
  const infantFare = Math.round(unitPrice * INFANT_FARE_RATIO * 100) / 100;
  return unitPrice * seated + infantFare * infants;
}

function PassengerFields({ index, pax, international, onChange }) {
  const input = (name, props = {}) => (
    <input
      value={pax[name]}
      onChange={(e) => onChange(index, name, e.target.value)}
      data-testid={`pax-${index}-${name.replace(/_/g, "-")}`}
      {...props}
    />
  );
  return (
    <fieldset className="card pax" data-testid={`pax-${index}`}>
      <legend data-testid={`pax-${index}-type`}>
        Passenger {index + 1} · {pax.type}
      </legend>
      <label>First name {input("first_name", { required: true })}</label>
      <label>Last name {input("last_name", { required: true })}</label>
      <label>Date of birth {input("date_of_birth", { type: "date", required: true })}</label>
      <label>
        Passport {international ? "(required)" : "(optional)"}
        {input("passport_number", { required: international, placeholder: "e.g. K1234567" })}
      </label>
    </fieldset>
  );
}

export default function BookingPage() {
  const { state } = useLocation();
  const navigate = useNavigate();
  const slots = useMemo(() => (state ? passengerSlots(state.type, state.search) : []), [state]);
  const [passengers, setPassengers] = useState(() =>
    slots.map((type) => ({ type, first_name: "", last_name: "", date_of_birth: "", passport_number: "" })),
  );
  const initialPrice = state ? state.item.price ?? state.item.price_per_night : 0;
  const [unitPrice, setUnitPrice] = useState(initialPrice);
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [fareChange, setFareChange] = useState(null);
  const [booking, setBooking] = useState(null);

  if (!state) return <Navigate to="/search" replace />;
  const { type, item, search } = state;

  const update = (index, name, value) =>
    setPassengers((current) => current.map((p, i) => (i === index ? { ...p, [name]: value } : p)));

  const submit = async (price = unitPrice, key = idempotencyKey) => {
    setBusy(true);
    setError(null);
    const body = {
      type,
      item_id: item.id,
      expected_unit_price: price,
      passengers: passengers.map((p) => ({
        ...p,
        passport_number: p.passport_number ? p.passport_number.toUpperCase() : null,
      })),
      ...(type === "hotel"
        ? { check_in: search.check_in, check_out: search.check_out, rooms: Number(search.rooms) }
        : {}),
    };
    try {
      setBooking(await api.createBooking(body, key));
    } catch (err) {
      if (err.code === "FARE_CHANGED") setFareChange(err.details);
      else setError(err);
    } finally {
      setBusy(false);
    }
  };

  const acceptFare = () => {
    const newPrice = fareChange.current_unit_price;
    const newKey = newIdempotencyKey(); // a different request body needs a new key
    setUnitPrice(newPrice);
    setIdempotencyKey(newKey);
    setFareChange(null);
    submit(newPrice, newKey);
  };

  const declineFare = () => {
    setFareChange(null);
    setError({ message: "Booking not made: the new fare was declined.", code: "FARE_DECLINED" });
  };

  if (booking) {
    return (
      <div className="card success" data-testid="booking-success">
        <h2>Booking confirmed</h2>
        <p>
          Reference <strong data-testid="booking-success-id">{booking.id}</strong>
        </p>
        <p>
          Charged <strong data-testid="booking-success-total">{formatINR(booking.total_amount)}</strong> from
          your wallet.
        </p>
        <Link to="/bookings" data-testid="booking-success-history">Go to my bookings</Link>
      </div>
    );
  }

  return (
    <section>
      <div className="card" data-testid="booking-item">
        {type === "flight" ? (
          <>
            <h2>
              {item.airline} {item.flight_no}: {item.origin} → {item.destination}
            </h2>
            <p className="muted">
              {formatLocal(item.departure_local)} → {formatLocal(item.arrival_local)}
            </p>
          </>
        ) : (
          <>
            <h2>{item.name}</h2>
            <p className="muted">
              {search.check_in} to {search.check_out} · {search.rooms} room(s)
            </p>
          </>
        )}
        <p>
          Estimated total{" "}
          <strong data-testid="booking-summary-total">
            {formatINR(estimatedTotal(type, item, slots, unitPrice))}
          </strong>
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        data-testid="booking-form"
      >
        {passengers.map((pax, index) => (
          <PassengerFields
            key={index}
            index={index}
            pax={pax}
            international={item.international}
            onChange={update}
          />
        ))}
        <ErrorBanner testId="booking-error" error={error} />
        <div className="actions">
          <button type="button" className="secondary" onClick={() => navigate("/search")} data-testid="booking-back">
            Back to results
          </button>
          <button type="submit" disabled={busy} data-testid="booking-submit">
            {busy ? "Confirming with supplier..." : "Confirm and pay from wallet"}
          </button>
        </div>
      </form>

      {fareChange && (
        <Modal
          testId="fare-change-dialog"
          title="The fare has changed"
          actions={
            <>
              <button className="secondary" onClick={declineFare} data-testid="fare-change-decline">
                Cancel booking
              </button>
              <button onClick={acceptFare} data-testid="fare-change-accept">
                Accept new fare
              </button>
            </>
          }
        >
          <p>
            The supplier re-priced this {type} after your search.
          </p>
          <p>
            Was <s data-testid="fare-change-old">{formatINR(fareChange.expected_unit_price)}</s>, now{" "}
            <strong data-testid="fare-change-new">{formatINR(fareChange.current_unit_price)}</strong> per{" "}
            {type === "flight" ? "seat" : "room-night"}.
          </p>
          <p>
            New total: <strong data-testid="fare-change-total">{formatINR(fareChange.new_total)}</strong>
          </p>
        </Modal>
      )}
    </section>
  );
}
