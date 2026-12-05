import { useEffect, useState } from "react";
import { api, formatINR } from "../api.js";
import { Empty, ErrorBanner, Loading } from "../components/States.jsx";

export default function WalletPage() {
  const [wallet, setWallet] = useState(null);
  const [transactions, setTransactions] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([api.wallet(), api.transactions({ page_size: 50 })])
      .then(([w, t]) => {
        setWallet(w);
        setTransactions(t);
      })
      .catch(setError);
  }, []);

  if (error) return <ErrorBanner testId="wallet-error" error={error} />;
  if (!wallet || !transactions) return <Loading testId="wallet-loading" />;

  return (
    <section>
      <div className="card balance">
        <span className="muted">Available balance</span>
        <div className="big" data-testid="wallet-balance" data-amount={wallet.balance}>
          {formatINR(wallet.balance)}
        </div>
      </div>
      <h3>Transactions</h3>
      {transactions.items.length === 0 ? (
        <Empty testId="wallet-empty">No transactions yet.</Empty>
      ) : (
        <table className="table" data-testid="wallet-transactions">
          <thead>
            <tr>
              <th>Date</th>
              <th>Type</th>
              <th>Reference</th>
              <th>Amount</th>
              <th>Balance after</th>
            </tr>
          </thead>
          <tbody>
            {transactions.items.map((t) => (
              <tr key={t.id} data-testid="wallet-txn-row" data-booking-ref={t.booking_ref || ""}>
                <td>{new Date(t.created_at).toLocaleString("en-IN")}</td>
                <td data-testid="wallet-txn-type">{t.type}</td>
                <td>{t.booking_ref || t.reference}</td>
                <td data-testid="wallet-txn-amount" className={t.type === "DEBIT" ? "neg" : "pos"}>
                  {t.type === "DEBIT" ? "-" : "+"}
                  {formatINR(t.amount)}
                </td>
                <td>{formatINR(t.balance_after)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
