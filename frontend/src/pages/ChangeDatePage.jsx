import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { agentToday, api, flightTotal, formatINR, formatLocal } from "../api.js";
import { Empty, ErrorBanner, Loading } from "../components/States.jsx";

const localDate = (booking) => booking.details.departure_local.slice(0, 10);
const route = (booking) => `${booking.details.origin}-${booking.details.destination}`;
const reverseRoute = (booking) => `${booking.details.destination}-${booking.details.origin}`;

// Outbound and return are separate bookings, so the trip is rebuilt from the agent's other
// confirmed flights: the nearest one back on the reverse route before this flight is its
// outbound, the nearest one after it is its return. A date change must stay between them.
function adjacentLegs(booking, others) {
  const reverse = others
    .filter((b) => b.id !== booking.id && b.type === "flight" && route(b) === reverseRoute(booking))
    .sort((a, b) => a.travel_start.localeCompare(b.travel_start));
  return {
    outbound: reverse.filter((b) => b.travel_start < booking.travel_start).pop() || null,
    inbound: reverse.find((b) => b.travel_start > booking.travel_start) || null,
  };
}

function dateProblem(value, legs) {
  if (!value) return "Pick the new travel date.";
  if (value < agentToday()) return `${value} is in the past. Pick today or a later date.`;
  if (legs.inbound && value > localDate(legs.inbound)) {
    return (
      `${value} is after the return flight on ${localDate(legs.inbound)} ` +
      `(booking ${legs.inbound.id}). Change the return first, or pick an earlier date.`
    );
  }
  if (legs.outbound && value < localDate(legs.outbound)) {
    return (
      `${value} is before the outbound flight on ${localDate(legs.outbound)} ` +
      `(booking ${legs.outbound.id}). Pick a later date.`
    );
  }
  return null;
}

function passengerCounts(booking) {
  const count = (type) => booking.passengers.filter((p) => p.type === type).length;
  return { adults: count("adult"), children: count("child"), infants: count("infant") };
}

function FarePreview({ booking, option, counts, busy, onConfirm, onBack, error }) {
  const newTotal = flightTotal(option.price, counts.adults + counts.children, counts.infants);
  const difference = Math.round((newTotal - booking.total_amount) * 100) / 100;
  const action = difference > 0 ? "CHARGE" : difference < 0 ? "REFUND" : "NONE";
  const sign = difference > 0 ? "+" : difference < 0 ? "−" : "";
  return (
    <div className="card" data-testid="change-preview" data-item-id={option.id}>
      <h3>Confirm the new flight</h3>
      <p>
        {option.flight_no} · {formatLocal(option.departure_local)} → {formatLocal(option.arrival_local)}
      </p>
      <table className="table">
        <tbody>
          <tr>
            <td>Current total</td>
            <td data-testid="change-preview-current-total">{formatINR(booking.total_amount)}</td>
          </tr>
          <tr>
            <td>New total</td>
            <td data-testid="change-preview-new-total">{formatINR(newTotal)}</td>
          </tr>
          <tr>
            <td>Fare difference</td>
            <td>
              <strong
                className={action === "CHARGE" ? "neg" : action === "REFUND" ? "pos" : ""}
                data-testid="change-preview-difference"
              >
                {sign}
                {formatINR(Math.abs(difference))}
              </strong>
            </td>
          </tr>
        </tbody>
      </table>
      <p data-testid="change-preview-action" data-action={action}>
        {action === "CHARGE" && `${formatINR(difference)} will be charged to your wallet.`}
        {action === "REFUND" && `${formatINR(-difference)} will be refunded to your wallet.`}
        {action === "NONE" && "Same fare: nothing is charged or refunded."}
      </p>
      <ErrorBanner testId="change-error" error={error} />
      <div className="actions">
        <button className="secondary" onClick={onBack} disabled={busy} data-testid="change-back">
          Pick another flight
        </button>
        <button onClick={onConfirm} disabled={busy} data-testid="change-confirm">
          {busy ? "Changing..." : "Confirm date change"}
        </button>
      </div>
    </div>
  );
}

function ChangeResult({ result, wallet }) {
  const { booking } = result;
  const amount = formatINR(Math.abs(result.fare_difference));
  return (
    <div className="card success" data-testid="change-result" data-booking-id={booking.id}>
      <h3>Travel date changed</h3>
      <p>
        Booking <strong>{booking.id}</strong> is now on{" "}
        <strong data-testid="change-result-flight" data-item-id={booking.item_id}>
          {booking.details.flight_no} {booking.details.origin} → {booking.details.destination}
        </strong>
        , departing <strong data-testid="change-result-date">{formatLocal(booking.details.departure_local)}</strong>.
      </p>
      <p>
        New total <strong data-testid="change-result-total">{formatINR(booking.total_amount)}</strong>.{" "}
        <span data-testid="change-result-action" data-action={result.wallet_action}>
          {result.wallet_action === "CHARGED" && `${amount} charged to your wallet.`}
          {result.wallet_action === "REFUNDED" && `${amount} refunded to your wallet.`}
          {result.wallet_action === "NONE" && "No fare difference."}
        </span>
      </p>
      {wallet && (
        <p>
          Wallet balance{" "}
          <strong data-testid="change-result-balance" data-amount={wallet.balance}>
            {formatINR(wallet.balance)}
          </strong>
        </p>
      )}
      <Link to="/bookings" data-testid="change-result-bookings">
        Back to my bookings
      </Link>
    </div>
  );
}

export default function ChangeDatePage() {
  const { bookingId } = useParams();
  const [booking, setBooking] = useState(null);
  const [legs, setLegs] = useState({ outbound: null, inbound: null });
  const [loadError, setLoadError] = useState(null);
  const [newDate, setNewDate] = useState("");
  const [dateError, setDateError] = useState(null);
  const [options, setOptions] = useState(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [changeError, setChangeError] = useState(null);
  const [result, setResult] = useState(null);
  const [wallet, setWallet] = useState(null);

  useEffect(() => {
    Promise.all([api.getBooking(bookingId), api.listBookings({ status: "CONFIRMED", page_size: 50 })])
      .then(([current, others]) => {
        setBooking(current);
        setLegs(adjacentLegs(current, others.items));
      })
      .catch(setLoadError);
  }, [bookingId]);

  if (loadError) return <ErrorBanner testId="change-load-error" error={loadError} />;
  if (!booking) return <Loading testId="change-loading" />;
  if (result) return <ChangeResult result={result} wallet={wallet} />;

  const counts = passengerCounts(booking);

  const search = async (event) => {
    event.preventDefault();
    setOptions(null);
    setSelected(null);
    setSearchError(null);
    const problem = dateProblem(newDate, legs);
    setDateError(problem);
    if (problem) return;
    setSearching(true);
    try {
      const data = await api.searchFlights({
        origin: booking.details.origin,
        destination: booking.details.destination,
        departure_date: newDate,
        ...counts,
        sort: "price_asc",
        page_size: 50,
      });
      setOptions(data.items.filter((flight) => flight.id !== booking.item_id));
    } catch (err) {
      setSearchError(err);
    } finally {
      setSearching(false);
    }
  };

  const confirm = async () => {
    setBusy(true);
    setChangeError(null);
    try {
      const changed = await api.changeTravelDate(booking.id, selected.id, selected.price);
      setWallet(await api.wallet().catch(() => null));
      setResult(changed);
    } catch (err) {
      setChangeError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section data-testid="change-date-page">
      <div className="toolbar">
        <h2>Change travel date</h2>
        <Link to="/bookings" data-testid="change-cancel">
          Back to my bookings
        </Link>
      </div>

      <div className="card" data-testid="change-current" data-booking-id={booking.id}>
        <span className="muted">Current flight · booking {booking.id}</span>
        <p>
          <strong data-testid="change-current-flight">
            {booking.details.flight_no} {booking.details.origin} → {booking.details.destination}
          </strong>{" "}
          on <strong data-testid="change-current-date">{localDate(booking)}</strong> ·{" "}
          {booking.passenger_count} passenger{booking.passenger_count === 1 ? "" : "s"} · total{" "}
          <strong data-testid="change-current-total">{formatINR(booking.total_amount)}</strong>
        </p>
        {legs.inbound && (
          <p className="muted" data-testid="change-return-leg">
            Return flight on {localDate(legs.inbound)} (booking {legs.inbound.id})
          </p>
        )}
        {legs.outbound && (
          <p className="muted" data-testid="change-outbound-leg">
            Outbound flight on {localDate(legs.outbound)} (booking {legs.outbound.id})
          </p>
        )}
      </div>

      <form className="card refine" onSubmit={search} noValidate data-testid="change-date-form">
        <label>
          New travel date
          <input
            type="date"
            value={newDate}
            min={legs.outbound ? localDate(legs.outbound) : agentToday()}
            max={legs.inbound ? localDate(legs.inbound) : undefined}
            onChange={(e) => setNewDate(e.target.value)}
            data-testid="change-date-input"
          />
        </label>
        <button type="submit" disabled={searching} data-testid="change-date-search">
          Find flights
        </button>
      </form>
      {dateError && (
        <div className="state state-error" role="alert" data-testid="change-date-error">
          {dateError}
        </div>
      )}
      <ErrorBanner testId="change-search-error" error={searchError} />
      {searching && <Loading testId="change-searching" />}

      {options && options.length === 0 && (
        <Empty testId="change-options-empty">
          No other flights {booking.details.origin} → {booking.details.destination} on {newDate}.
        </Empty>
      )}
      {options && options.length > 0 && !selected && (
        <div data-testid="change-options">
          {options.map((option) => (
            <div className="result card" key={option.id} data-testid="change-option" data-item-id={option.id}>
              <div>
                <strong>{option.airline}</strong> {option.flight_no}
              </div>
              <div>
                {formatLocal(option.departure_local)} → {formatLocal(option.arrival_local)}
                <div className="muted">{option.seats_available} seats left</div>
              </div>
              <div className="price" data-testid="change-option-price">
                {formatINR(option.price)}
              </div>
              <button onClick={() => setSelected(option)} data-testid="change-option-select">
                Select
              </button>
            </div>
          ))}
        </div>
      )}
      {selected && (
        <FarePreview
          booking={booking}
          option={selected}
          counts={counts}
          busy={busy}
          error={changeError}
          onConfirm={confirm}
          onBack={() => {
            setSelected(null);
            setChangeError(null);
          }}
        />
      )}
    </section>
  );
}
