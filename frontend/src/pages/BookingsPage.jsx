import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatINR } from "../api.js";
import { Empty, ErrorBanner, Loading, Modal } from "../components/States.jsx";

function describe(booking) {
  const d = booking.details || {};
  if (booking.type === "flight") return `${d.flight_no} ${d.origin} → ${d.destination}`;
  return `${d.hotel_name}, ${d.city_name}`;
}

const travelDate = (booking) =>
  booking.type === "flight" ? booking.details.departure_local.slice(0, 10) : booking.details.check_in;

export default function BookingsPage() {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState(null);
  const [notice, setNotice] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.listBookings({ status, page_size: 50 }));
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  const openCancel = async (booking) => {
    setNotice(null);
    setPreviewError(null);
    try {
      setPreview(await api.refundPreview(booking.id));
    } catch (err) {
      setError(err);
    }
  };

  const confirmCancel = async () => {
    try {
      const cancelled = await api.cancelBooking(preview.booking_id);
      setPreview(null);
      setNotice(`Booking ${cancelled.id} cancelled. ${formatINR(cancelled.refund_amount)} refunded to your wallet.`);
      load();
    } catch (err) {
      setPreviewError(err);
    }
  };

  return (
    <section>
      <div className="toolbar">
        <h2>My bookings</h2>
        <select value={status} onChange={(e) => setStatus(e.target.value)} data-testid="bookings-filter-status">
          <option value="">All</option>
          <option value="CONFIRMED">Confirmed</option>
          <option value="CANCELLED">Cancelled</option>
        </select>
      </div>

      {notice && (
        <div className="state state-success" data-testid="bookings-notice">
          {notice}
        </div>
      )}
      <ErrorBanner testId="bookings-error" error={error} />
      {loading && <Loading testId="bookings-loading" />}
      {!loading && data && data.items.length === 0 && (
        <Empty testId="bookings-empty">No bookings yet. Search for a flight or hotel to get started.</Empty>
      )}

      {!loading && data && data.items.length > 0 && (
        <table className="table" data-testid="bookings-table">
          <thead>
            <tr>
              <th>Reference</th>
              <th>Trip</th>
              <th>Travel date</th>
              <th>Amount</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {data.items.map((b) => (
              <tr key={b.id} data-testid={`booking-row-${b.id}`}>
                <td>{b.id}</td>
                <td>{describe(b)}</td>
                <td data-testid={`booking-date-${b.id}`}>{travelDate(b)}</td>
                <td>{formatINR(b.total_amount)}</td>
                <td>
                  <span className={`status status-${b.status.toLowerCase()}`} data-testid={`booking-status-${b.id}`}>
                    {b.status}
                  </span>
                  {b.refund_amount !== null && (
                    <div className="muted" data-testid={`booking-refund-${b.id}`}>
                      refunded {formatINR(b.refund_amount)}
                    </div>
                  )}
                </td>
                <td>
                  {b.status === "CONFIRMED" && (
                    <div className="row-actions">
                      {b.type === "flight" && (
                        <Link
                          className="button secondary"
                          to={`/bookings/${b.id}/change-date`}
                          data-testid={`booking-change-date-${b.id}`}
                        >
                          Change date
                        </Link>
                      )}
                      <button className="secondary" onClick={() => openCancel(b)} data-testid={`booking-cancel-${b.id}`}>
                        Cancel
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {preview && (
        <Modal
          testId="refund-preview-dialog"
          title={`Cancel booking ${preview.booking_id}?`}
          actions={
            <>
              <button className="secondary" onClick={() => setPreview(null)} data-testid="refund-dismiss">
                Keep booking
              </button>
              <button className="danger" onClick={confirmCancel} data-testid="refund-confirm">
                Cancel and refund
              </button>
            </>
          }
        >
          <p>
            Travel is in {preview.hours_before_travel} hours. Refund:{" "}
            <strong data-testid="refund-preview-percentage">{preview.refund_percentage}%</strong> ={" "}
            <strong data-testid="refund-preview-amount">{formatINR(preview.refund_amount)}</strong> of{" "}
            {formatINR(preview.total_amount)}.
          </p>
          <p className="muted">{preview.policy}</p>
          <ErrorBanner testId="refund-error" error={previewError} />
        </Modal>
      )}
    </section>
  );
}
