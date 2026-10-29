import { useEffect, useState, type ReactNode } from "react";
import { api, SIGN_IN } from "../api/client";

/**
 * Shown instead of the app when the workbench was started with an access token (Plan 08, D9).
 * The token is exchanged once for an HTTP-only session cookie; the page never stores it.
 */
export default function SignInGate({ children }: { children: ReactNode }) {
  const [needed, setNeeded] = useState(false);
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.session().then((s) => setNeeded(s.required && !s.signed_in)).catch(() => {});
    const on = () => setNeeded(true);
    window.addEventListener(SIGN_IN, on);
    return () => window.removeEventListener(SIGN_IN, on);
  }, []);

  if (!needed) return <>{children}</>;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await api.signIn(token.trim()); setNeeded(false); window.location.reload(); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <main id="main" className="wrap" style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: "48px 20px" }}>
      <form className="card pane" onSubmit={submit} style={{ width: "min(420px, 100%)", display: "grid", gap: 16 }}>
        <span className="eyebrow">Variant workbench</span>
        <h1 className="serif" style={{ fontSize: 32, margin: 0 }}>Enter the access token</h1>
        <p className="muted" style={{ margin: 0 }}>This workbench is shared. Whoever started it gave its token to the people who may use it.</p>
        <label className="field">Access token
          <input type="password" autoComplete="current-password" value={token} onChange={(e) => setToken(e.target.value)} aria-invalid={!!error} required />
        </label>
        {error && <p role="alert" className="error" style={{ margin: 0 }}>{error}</p>}
        <button className="btn" disabled={busy || !token.trim()}>{busy ? "Checking…" : "Continue"}</button>
      </form>
    </main>
  );
}
