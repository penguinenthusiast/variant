import { useCallback, useRef } from "react";
import { Link } from "react-router";
import { api, type Explainer } from "../api/client";
import { useLoad } from "../useLoad";
import { HOW_STAGES, howCaptions, howFrame, howRef } from "../components/howLayout";
import { captionStyle, useScene } from "../components/useScene";
import "./HowItWorks.css";

function Scene({ x }: { x: Explainer }) {
  const section = useRef<HTMLElement>(null);
  const pick = useCallback(howRef, []);
  const { area, p, tm, stage } = useScene(section, pick);
  const ref = stage.width < stage.height ? { w: 400, h: 760 } : { w: 1000, h: 640 };
  const f = howFrame(p, ref.w, ref.h, tm, x);
  const caps = howCaptions(x);
  const rail = HOW_STAGES.map(([a, b]) => Math.min(1, Math.max(0, (p - a) / (b - a))));
  return (
    <section id="scene" ref={section} className="xp-section" style={{ height: 5600 }}>
      <div className="xp-sticky">
        <div className="wrap xp-row">
          <div className="xp-copy">
            <p className="eyebrow hide-narrow" style={{ margin: 0 }}>How it works</p>
            <div className="xp-rail" aria-hidden="true">{rail.map((v, i) => <span key={i}><span style={{ width: `${v * 100}%` }} /></span>)}</div>
            <div className="xp-caps">
              {caps.map(([kicker, text], k) => {
                const s = captionStyle(p, HOW_STAGES[k], k === 0, k === caps.length - 1);
                return (
                  <div key={kicker} className="xp-cap" style={s} aria-hidden={s.opacity < 0.5}>
                    <span className="kicker">{kicker}</span><p>{text}</p>
                  </div>
                );
              })}
            </div>
            <span className="muted hide-narrow" style={{ fontSize: 13, minHeight: "1.4em" }}>{p < 0.02 ? "The diagram is drawn by your scroll." : ""}</span>
            <a className="hide-narrow muted" href="#after" style={{ alignSelf: "flex-start", fontSize: 14, padding: "6px 0" }}>Skip the walkthrough</a>
            <p className="sr-only">{caps.map((c) => c[1]).join(" ")}</p>
          </div>
          <div className="xp-area" ref={area} role="img" aria-label={`An animated diagram: ${x.reported} is read, translated to ${x.canonical}, matched against evidence records, connected to therapies and held for review.`}>
            <div className="xp-stage" style={stage}>
              <div aria-hidden="true" className="xp-abs" style={{ width: f.glow.d, height: f.glow.d, borderRadius: "50%", background: "radial-gradient(circle, color-mix(in srgb, var(--primary) 22%, transparent), transparent 68%)", transform: f.glow.t }} />
              <div style={{ position: "absolute", left: f.P, right: f.P, top: f.P, height: 40, display: "flex", alignItems: "center", gap: 12, padding: "0 14px", borderRadius: 12, background: "var(--surface)", border: "1px solid var(--line)", boxSizing: "border-box" }}>
                <span className="eyebrow">Reported</span>
                <span className="xp-mono" style={{ flex: "1 1 auto", minWidth: 0, fontSize: 14, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{f.bar}</span>
                {f.barOk > 0.02 && <span className="xp-mono" style={{ flex: "0 0 auto", fontSize: 13, color: "var(--ok-fg)", whiteSpace: "nowrap", opacity: f.barOk }}>{f.barRead}</span>}
              </div>

              {f.stubs.map((s, i) => <span key={`s${i}`} className="xp-abs" style={{ width: 2, height: s.h, borderRadius: 2, background: s.c, opacity: s.o, transform: s.t }} />)}
              {f.beads.map((b, i) => <span key={`b${i}`} className="xp-abs" style={{ width: b.d, height: b.d, borderRadius: "50%", background: b.c, opacity: b.o, transform: b.t }} />)}
              {f.letters.map((l, i) => (
                <span key={`l${i}`} className="xp-abs xp-mono" style={{ width: 20, height: 20, margin: "-10px 0 0 -10px", display: "flex", alignItems: "center", justifyContent: "center", borderRadius: 6, fontSize: 12, fontWeight: 500, background: l.mut ? "var(--conflict-bg)" : "var(--surface)", color: l.mut ? "var(--conflict-fg)" : "var(--ink)", opacity: l.o, transform: l.t }}>{l.label}</span>
              ))}
              <div aria-hidden="true" className="xp-abs" style={{ width: 46, height: 64, margin: "-32px 0 0 -23px", borderRadius: "50%", background: "color-mix(in srgb, var(--primary) 16%, transparent)", border: "2px solid var(--primary)", boxSizing: "border-box", opacity: f.pol.o, transform: f.pol.t }} />
              <span className="xp-abs xp-mono" style={{ fontSize: 11, color: "var(--primary)", whiteSpace: "nowrap", opacity: f.pol.lo, transform: f.pol.lt }}>polymerase · reading</span>
              <span className="xp-chip" style={{ background: "var(--conflict-bg)", color: "var(--conflict-fg)", fontSize: 12, opacity: f.mut.o, transform: f.mut.t }}>{x.reported.split(" ")[0].replace("c.", "c.").replace(">", " → ")} · codon {x.canonical.split(" ").pop()?.slice(1, -1)}</span>

              {f.mrna.map((m, i) => <span key={`m${i}`} className="xp-abs" style={{ width: 8, height: 8, margin: "-4px 0 0 -4px", borderRadius: "50%", background: m.c, opacity: m.o, transform: m.t }} />)}
              {f.mletters.map((l, i) => <span key={`ml${i}`} className="xp-abs xp-mono" style={{ width: 18, marginLeft: -9, textAlign: "center", fontSize: 11, fontWeight: 500, color: l.c, opacity: l.o, transform: l.t }}>{l.label}</span>)}
              <div aria-hidden="true" className="xp-abs" style={{ width: 66, height: 42, margin: "-46px 0 0 -33px", borderRadius: "50% 50% 44% 44%", background: "color-mix(in srgb, var(--primary) 26%, var(--surface))", border: "1.5px solid var(--primary)", boxSizing: "border-box", opacity: f.ribo.o, transform: f.ribo.big }} />
              <div aria-hidden="true" className="xp-abs" style={{ width: 54, height: 26, margin: "4px 0 0 -27px", borderRadius: "44% 44% 50% 50%", background: "var(--broad-bg)", border: "1.5px solid var(--primary)", boxSizing: "border-box", opacity: f.ribo.o, transform: f.ribo.small }} />
              <span className="xp-abs xp-mono" style={{ fontSize: 11, color: "var(--primary)", whiteSpace: "nowrap", opacity: f.ribo.lo, transform: f.ribo.lt }}>ribosome · codon by codon</span>

              <div aria-hidden="true" className="xp-abs xp-blob" style={{ width: f.prot.d, height: f.prot.d, background: "radial-gradient(circle at 38% 34%, color-mix(in srgb, var(--primary) 8%, var(--surface)), color-mix(in srgb, var(--primary) 22%, var(--surface)) 62%, color-mix(in srgb, var(--primary) 30%, var(--surface)))", border: "1.5px solid var(--broad-line)", boxSizing: "border-box", opacity: f.prot.o, transform: f.prot.t }} />
              <div aria-hidden="true" className="xp-abs" style={{ width: f.halo.d, height: f.halo.d, borderRadius: "50%", border: "1.5px dashed var(--broad-line)", boxSizing: "border-box", opacity: f.halo.o, transform: f.halo.t }} />
              <span className="xp-abs xp-mono" style={{ fontSize: 11, color: "var(--primary)", whiteSpace: "nowrap", opacity: f.prot.lo, transform: f.prot.lt }}>EGFR kinase domain</span>

              {f.res.map((r) => (
                <span key={`r${r.n}`} className="xp-abs serif" style={{ width: r.d, height: r.d, display: "flex", alignItems: "center", justifyContent: "center", borderRadius: "50%", fontSize: r.d * 0.46, fontWeight: 600, background: r.at ? "var(--signal)" : "var(--surface)", color: r.at ? "var(--paper)" : "var(--ink)", border: `1.5px solid ${r.at ? "var(--signal)" : "var(--broad-line)"}`, boxSizing: "border-box", opacity: r.o, transform: r.t }}>{r.label}</span>
              ))}
              {f.res.map((r) => <span key={`rn${r.n}`} className="xp-abs xp-mono" style={{ width: 30, marginLeft: -15, textAlign: "center", fontSize: 10, color: r.at ? "var(--signal)" : "var(--muted)", opacity: r.no, transform: r.nt }}>{r.n}</span>)}
              <span className="xp-abs serif" style={{ width: 26, height: 26, margin: "-13px 0 0 -13px", display: "flex", alignItems: "center", justifyContent: "center", borderRadius: "50%", border: "1.5px dashed var(--faint)", boxSizing: "border-box", fontSize: 13, fontWeight: 600, color: "var(--muted)", opacity: f.ghost.o, transform: f.ghost.t }}>{f.ghost.label}</span>
              <span className="xp-chip" style={{ background: "var(--ok-bg)", color: "var(--ok-fg)", fontSize: 12, opacity: f.tag.o, transform: f.tag.t }}>✓ {x.canonical} · reference {f.ghost.label} at {x.canonical.split(" ").pop()?.slice(1, -1)}</span>

              {f.dots.map((d, i) => <span key={`d${i}`} className="xp-abs" style={{ width: d.d, height: d.d, borderRadius: "50%", background: d.c, opacity: d.o, transform: d.t }} />)}
              <span className="xp-chip" style={{ height: 24, background: "var(--surface)", color: "var(--aside-fg)", border: "1px dashed var(--aside-dot)", opacity: f.trayTag.o, transform: f.trayTag.t }}>{f.trayTag.label}</span>
              {f.named.map((c) => <span key={c.label} className="xp-chip" style={{ height: 24, background: "var(--aside-bg)", color: "var(--aside-fg)", border: "1px dashed var(--aside-dot)", opacity: c.o, transform: c.t }}>{c.label}</span>)}

              {f.edges.map((e, i) => <span key={`e${i}`} className="xp-abs" style={{ width: e.len, height: 0, borderTop: `2px ${e.kind === "dot" ? "dotted" : "solid"} ${e.c}`, transformOrigin: "0 50%", opacity: e.o, transform: e.t }} />)}
              {f.edges.map((e, i) => e.kind === "dot" ? null : (
                <span key={`h${i}`} className="xp-abs" style={e.kind === "arrow"
                  ? { width: 12, height: 12, margin: "-6px 0 0 -10px", background: e.c, clipPath: "polygon(0 0, 100% 50%, 0 100%)", opacity: e.ho, transform: e.ht }
                  : { width: 4, height: 20, margin: "-10px 0 0 -2px", background: e.c, opacity: e.ho, transform: e.ht }} />
              ))}
              {f.edges.map((e, i) => <span key={`p${i}`} className="xp-abs" style={{ width: 7, height: 7, margin: "-3.5px 0 0 -3.5px", borderRadius: "50%", background: e.c, opacity: e.po, transform: e.pt }} />)}
              {f.edges.map((e, i) => <span key={`el${i}`} className="xp-abs xp-mono" style={{ fontSize: 10.5, color: e.c, whiteSpace: "nowrap", background: "var(--sunk)", padding: "0 3px", opacity: e.lo, transform: e.lt }}>{e.label}</span>)}

              <div className="xp-abs" style={{ width: f.card.w, height: f.card.h, borderRadius: 18, background: "var(--surface)", border: "1px solid var(--line)", boxShadow: `0 18px 40px rgba(30,27,46,${f.card.sh.toFixed(2)})`, boxSizing: "border-box", opacity: f.card.o, transform: f.card.t }}>
                <div style={{ position: "absolute", left: 20, right: 20, top: 16, display: "flex", flexDirection: "column", gap: 4, opacity: f.card.co }}>
                  <span className="eyebrow">Brief · predictive · {x.canonical}</span>
                  <b className="serif" style={{ fontSize: f.card.fs, lineHeight: 1.15 }}>{f.cardTitle}</b>
                </div>
                <div style={{ position: "absolute", left: 20, right: 20, bottom: 16, display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", opacity: f.card.co }}>
                  <span className="xp-ping" style={{ display: "inline-flex", alignItems: "center", height: 28, padding: "0 12px", borderRadius: 999, background: "var(--context-bg)", color: "var(--context-fg)", fontSize: 13, fontWeight: 600 }}>Checkpoint · waiting for a reviewer</span>
                  <span className="muted" style={{ fontSize: 13 }}>Nothing leaves until a person signs it off.</span>
                </div>
              </div>
              {f.nodes.map((n) => (
                <div key={n.name} className="xp-abs" style={{ width: n.w, height: n.h, boxSizing: "border-box", padding: "0 12px", display: "flex", flexDirection: "column", justifyContent: "center", gap: 2, borderRadius: 12, background: n.conflicting ? "var(--conflict-bg)" : "var(--surface)", border: `1.5px solid ${n.conflicting ? "var(--signal)" : "var(--primary)"}`, opacity: n.o, transform: n.t }}>
                  <b style={{ fontSize: 15, lineHeight: 1.2, whiteSpace: "nowrap" }}>{n.name}</b>
                  <span className="xp-mono" style={{ fontSize: 11, color: n.conflicting ? "var(--conflict-fg)" : "var(--muted)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{n.sub}</span>
                </div>
              ))}
              {f.keys.map((k) => <span key={k.label} className="xp-chip" style={{ background: "var(--primary)", color: "var(--primary-ink)", boxShadow: k.glow ? `0 0 0 ${k.glow.toFixed(1)}px color-mix(in srgb, var(--primary) 18%, transparent)` : "none", opacity: k.o, transform: k.t }}>{k.label}</span>)}

              <div style={{ position: "absolute", left: f.P, bottom: f.P, display: "flex", gap: 14, flexWrap: "wrap", fontSize: 13, opacity: f.legend.o }}>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><i style={{ display: "inline-block", width: 10, height: 10, borderRadius: 3, background: "var(--primary)" }} />Exact <b className="xp-mono">{f.legend.exact}</b></span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><i style={{ display: "inline-block", width: 10, height: 10, borderRadius: "50%", border: "1.5px dashed var(--broad-line)", boxSizing: "border-box" }} />Broader <b className="xp-mono">{f.legend.broader}</b></span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><i style={{ display: "inline-block", width: 10, height: 10, borderRadius: "50%", background: "var(--aside-dot)" }} />Set aside <b className="xp-mono">{f.legend.aside}</b></span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export default function HowItWorksPage() {
  const { data: x, error } = useLoad<Explainer>(() => api.explainer(), []);
  return (
    <main id="main">
      <section className="wrap xp-hero">
        <div aria-hidden="true" className="spin" /><div aria-hidden="true" className="glow" />
        <p className="eyebrow" style={{ margin: 0 }}>How it works · one real case, start to finish</p>
        <h1 className="serif">Variant reads a case the way a cell reads a <em>gene</em>.</h1>
        <p className="lede">Five steps take a line from a pathology report to a reviewed evidence brief. Each is drawn with the machinery it borrows from: a polymerase, a ribosome, a receptor, a pathway and a checkpoint. The case is real: {x ? `${x.canonical} in ${x.disease.toLowerCase()}, sorted against the CIViC snapshot of ${x.snapshot.release}` : "loading"}.</p>
        <p className="xp-mono" style={{ margin: 0, fontSize: 14, color: "var(--primary)" }}>Scroll slowly · scroll back to replay</p>
      </section>
      {error && <p role="alert" className="wrap muted">Could not load the case: {error}</p>}
      {x && <Scene x={x} />}
      {x && (
        <section id="after" className="wrap xp-after">
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <p className="eyebrow" style={{ margin: 0 }}>Every number above is real</p>
            <h2 className="serif">{x.counts.exact} exact, {x.counts.broader} broader, {x.counts.set_aside} set aside{x.conflict ? ", and one honest conflict" : ""}.</h2>
            <p>They come from the same matcher the evaluator scores. The biology is a way to see the steps, not a claim about how the software works inside: Variant compares text, positions and records; it does not simulate a cell. The code-level version is on the <Link to="/architecture">architecture page</Link>.</p>
          </div>
          <Link to="/cases/new" className="btn">Try it with your own case</Link>
        </section>
      )}
    </main>
  );
}
