import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { session } from "./api.js";
import LoginPage from "./pages/LoginPage.jsx";
import SearchPage from "./pages/SearchPage.jsx";
import BookingPage from "./pages/BookingPage.jsx";
import BookingsPage from "./pages/BookingsPage.jsx";
import ChangeDatePage from "./pages/ChangeDatePage.jsx";
import WalletPage from "./pages/WalletPage.jsx";

function NavBar({ agent, onLogout }) {
  return (
    <header className="navbar">
      <span className="brand">TripTest</span>
      <nav>
        <NavLink to="/search" data-testid="nav-search">Search</NavLink>
        <NavLink to="/bookings" data-testid="nav-bookings">My bookings</NavLink>
        <NavLink to="/wallet" data-testid="nav-wallet">Wallet</NavLink>
      </nav>
      <span className="agent" data-testid="nav-agent-name">{agent.name}</span>
      <button className="link" onClick={onLogout} data-testid="nav-logout">Log out</button>
    </header>
  );
}

export default function App() {
  const [agent, setAgent] = useState(session.agent());
  const navigate = useNavigate();

  useEffect(() => {
    const onExpired = () => setAgent(null);
    window.addEventListener("triptest:logout", onExpired);
    return () => window.removeEventListener("triptest:logout", onExpired);
  }, []);

  const logout = () => {
    session.clear();
    setAgent(null);
    navigate("/login");
  };

  if (!agent) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage onLogin={setAgent} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <>
      <NavBar agent={agent} onLogout={logout} />
      <main className="container">
        <Routes>
          <Route path="/search" element={<SearchPage />} />
          <Route path="/book" element={<BookingPage />} />
          <Route path="/bookings" element={<BookingsPage />} />
          <Route path="/bookings/:bookingId/change-date" element={<ChangeDatePage />} />
          <Route path="/wallet" element={<WalletPage />} />
          <Route path="*" element={<Navigate to="/search" replace />} />
        </Routes>
      </main>
    </>
  );
}
