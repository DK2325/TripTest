export function Loading({ testId, label = "Loading..." }) {
  return (
    <div className="state state-loading" data-testid={testId} role="status">
      <span className="spinner" aria-hidden="true" /> {label}
    </div>
  );
}

export function Empty({ testId, children }) {
  return (
    <div className="state state-empty" data-testid={testId}>
      {children}
    </div>
  );
}

export function ErrorBanner({ testId, error }) {
  if (!error) return null;
  return (
    <div className="state state-error" data-testid={testId} role="alert">
      {error.message || String(error)}
      {error.code && <span className="error-code"> ({error.code})</span>}
    </div>
  );
}

export function Modal({ testId, title, children, actions }) {
  return (
    <div className="modal-backdrop">
      <div className="modal" role="dialog" aria-modal="true" data-testid={testId}>
        <h3>{title}</h3>
        <div className="modal-body">{children}</div>
        <div className="modal-actions">{actions}</div>
      </div>
    </div>
  );
}
