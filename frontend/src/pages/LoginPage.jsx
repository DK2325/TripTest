import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, session } from "../api.js";
import { ErrorBanner } from "../components/States.jsx";

export default function LoginPage({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.login(email, password);
      session.save(result.access_token, result.agent);
      onLogin(result.agent);
      navigate("/search");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="card login" onSubmit={submit} data-testid="login-form">
        <h1>Agent login</h1>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            data-testid="login-email"
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            data-testid="login-password"
            required
          />
        </label>
        <ErrorBanner testId="login-error" error={error} />
        <button type="submit" disabled={busy} data-testid="login-submit">
          {busy ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </div>
  );
}
