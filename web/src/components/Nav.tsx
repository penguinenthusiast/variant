import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { api, QUEUE_CHANGED } from "../api/client";
import "./Nav.css";

export default function Nav() {
  const { pathname } = useLocation();
  const [pending, setPending] = useState<number | null>(null);
  const [scrolled, setScrolled] = useState(false);
  const overlay = pathname === "/";

  useEffect(() => {
    const load = () => api.meta().then((m) => setPending(m.pending)).catch(() => setPending(null));
    load();
    window.addEventListener(QUEUE_CHANGED, load);
    return () => window.removeEventListener(QUEUE_CHANGED, load);
  }, [pathname]);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 40);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  return (
    <>
    <a className="skip-link" href="#main">Skip to content</a>
    <header className={`nav ${overlay ? "overlay" : ""} ${scrolled || !overlay ? "solid" : ""}`}>
      <nav className="wrap nav-row" aria-label="Main">
        <Link to="/" className="brand serif">Variant</Link>
        <NavLink className="nav-sec" to="/how-it-works">How it works</NavLink>
        {overlay && <a className="nav-sec" href="#cases">What it catches</a>}
        <NavLink className="nav-sec" to="/architecture">Architecture</NavLink>
        <NavLink className="nav-sec" to="/cases" end>Library</NavLink>
        <NavLink className="nav-sec" to="/queue">
          Review queue {pending ? <span className="badge">{pending}</span> : null}
        </NavLink>
        <Link to="/cases/new" className="btn nav-cta">Enter a case</Link>
      </nav>
    </header>
    </>
  );
}
