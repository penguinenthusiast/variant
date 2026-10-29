import { useLayoutEffect, useRef, useState } from "react";
import { useMotionValueEvent, useReducedMotion, useScroll, useSpring } from "motion/react";
import type { Scene } from "../api/client";
import { CAPTIONS, captionText, frame, pickRef, type Ref } from "./sceneLayout";
import "./SortingScene.css";

const MARK = { "=": "ok", "≈": "near", "≠": "diff", "·": "info" } as const;

export default function SortingScene({ scene }: { scene: Scene }) {
  const section = useRef<HTMLElement>(null);
  const area = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const [p, setP] = useState(0);
  const [box, setBox] = useState<{ ref: Ref; scale: number; aw: number; ah: number }>({ ref: { w: 1000, h: 700 }, scale: 1, aw: 1000, ah: 700 });
  const [bh, setBh] = useState(40);

  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end end"] });
  const smooth = useSpring(scrollYProgress, { stiffness: 140, damping: 30, mass: 0.4 });
  useMotionValueEvent(smooth, "change", (v) => setP(v));

  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    const measure = () => {
      const aw = el.clientWidth, ah = el.clientHeight;
      setBox({ ...pickRef(aw, ah), aw, ah });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useLayoutEffect(() => {
    if (bar.current) setBh(bar.current.offsetHeight);
  }, [box.ref.w, box.ref.h]);

  const progress = reduce ? 1 : p;
  const f = frame(progress, box.ref.w, box.ref.h, bh, scene);
  const left = Math.round((box.aw - box.ref.w * box.scale) / 2), top = Math.round((box.ah - box.ref.h * box.scale) / 2);

  return (
    <section id="how" ref={section} className="scene-section">
      <div className="scene-sticky">
        <div className="wrap scene-row">
          <div className="scene-copy">
            <p className="eyebrow scene-label">How it works</p>
            <div className="rail" aria-hidden="true">
              {f.rail.map((v, i) => <span key={i}><span style={{ width: `${v * 100}%` }} /></span>)}
            </div>
            <div className="captions">
              {f.captions.map((c) => (
                <div key={c.kicker} className="caption" aria-hidden={c.opacity < 0.5} style={{ opacity: c.opacity, transform: `translateY(${c.dy}px)` }}>
                  <span className="cap-kicker">{c.kicker}</span>
                  <p className="serif cap-text">{c.text}</p>
                </div>
              ))}
            </div>
            <span className="muted scene-hint">{progress < 0.02 ? "Scroll slowly. Scroll back up to replay it." : ""}</span>
            <p className="sr-only">{CAPTIONS.map((c) => captionText(c[3], scene.spotlight?.label.split(" · ").pop() ?? "")).join(" ")}</p>
            <a className="scene-skip" href="#cases">Skip the walkthrough</a>
          </div>

          <div className="scene-area" ref={area}>
            <div className="instrument" style={{ left, top, width: box.ref.w, height: box.ref.h, transform: `scale(${box.scale})` }}>
              <div className="case-bar" ref={bar} style={{ left: f.P, right: f.P, top: f.P }}>
                <div className="case-read">
                  <span className="eyebrow">Reported</span>
                  <span className={`case-field ${f.caseOk ? "ok" : ""} ${f.compact || f.narrow ? "small" : ""}`}>{f.caseText}</span>
                  <span className="case-ok" style={{ opacity: f.caseOk ? 1 : 0, transform: `scale(${f.caseOk ? 1 : 0.8})` }}>✓ understood</span>
                </div>
                {f.showRuler && (
                  <div className="ruler" aria-label="Reference protein around the reported residue">
                    {f.ruler.map((r) => (
                      <span key={r.n} className={`res ${r.state}`} style={{ width: f.narrow ? 16 : 18 }}>
                        {r.aa}<span className="res-n">{r.n % 5 === 0 || r.state === "hit" ? r.n : ""}</span>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {f.lanes.map((l) => (
                <div key={l.key} className={`lane lane-${l.key}`} style={{ left: l.x, top: l.y, width: l.w, height: l.h, opacity: l.opacity, padding: f.narrow ? 10 : 14 }}>
                  <div className="lane-head"><span className="eyebrow">{l.label}</span><b className="serif">{l.count}</b></div>
                  <div className={`lane-note ${l.noteTone}`} style={{ top: (f.narrow ? 10 : 14) + 26 + 10 + f.chipH + 6, left: f.narrow ? 10 : 14, right: f.narrow ? 10 : 14, opacity: l.noteOpacity }}>{l.note}</div>
                </div>
              ))}
              {f.ghosts.map((g, i) => <span key={i} className="chip-ghost" style={{ left: g.x, top: g.y, width: g.w, height: f.chipH, opacity: g.opacity }} />)}
              <span className="bracket" style={{ left: f.bracket.x, top: f.bracket.y, width: f.bracket.w, opacity: f.bracket.opacity }} />
              {f.dots.map((d, i) => (
                <span key={i} className="dot" style={{ width: d.size, height: d.size, background: d.color, opacity: d.opacity, transform: `translate3d(${Math.round(d.x)}px,${Math.round(d.y)}px,0)` }} />
              ))}

              {f.panels.map((pn) => (
                <section key={pn.key} className={`loupe ${pn.full ? "full" : ""}`} aria-hidden={pn.opacity < 0.5}
                  style={{ left: pn.x, top: pn.y, width: pn.w, height: pn.h, opacity: pn.opacity, transform: `translateY(${pn.dy}px)`, visibility: pn.opacity > 0.01 ? "visible" : "hidden", padding: pn.full ? (f.narrow ? 12 : 16) : 10 }}>
                  <div className="loupe-head" style={{ paddingLeft: pn.titleIndent }}>
                    <b>{pn.title}</b><span className="mono muted">{pn.cols}</span>
                  </div>
                  {pn.rows.map((r) => (
                    <div key={r.label} className="loupe-row" style={{ height: pn.rowH, opacity: r.opacity, transform: `translateX(${r.dx}px)`, gridTemplateColumns: f.narrow ? "74px 1fr 22px 1fr" : "110px 1fr 22px 1fr" }}>
                      <span className="eyebrow">{r.label}</span><span className="cell">{r.a}</span>
                      <span className={`mark ${MARK[r.mark]}`}>{r.mark}</span><span className="cell">{r.b}</span>
                    </div>
                  ))}
                  <div className="loupe-verdict" style={{ opacity: pn.whyOpacity, transform: `scale(${0.92 + 0.08 * pn.whyOpacity})` }}>
                    <span className={`verdict ${pn.verdictTone}`}>{pn.verdict}</span><span>{pn.why}</span>
                  </div>
                </section>
              ))}

              <div className="brief-card" style={{ left: f.card.x, top: f.card.y, width: f.card.w, height: f.card.h, opacity: f.card.opacity, borderRadius: f.card.radius }}>
                <div className="brief-inner" style={{ left: f.card.pad, top: f.card.pad, right: f.card.padRight, bottom: f.card.padBottom, opacity: f.card.content, transform: `translateY(${(1 - f.card.content) * 8}px)` }}>
                  {f.card.kicker && <span className="eyebrow">Brief · predictive</span>}
                  <b className="serif" style={{ fontSize: f.card.fontSize, lineHeight: 1.15 }}>{scene.headline}</b>
                  {f.card.body && <span className="brief-body">{scene.exact.length} exact records. {scene.counts.broader} broader records shown apart; {scene.counts.set_aside} set aside, each with its reason.</span>}
                </div>
              </div>

              {f.chips.map((c) => (
                <span key={c.key} className="chip-wrap" style={{ transform: `translate3d(${Math.round(c.x)}px,${Math.round(c.y)}px,0) scale(${c.scale})`, zIndex: c.z }}>
                  <span className={`chip scene-chip t-${c.tone} ${c.flare ? "flare" : ""}`} style={{ boxShadow: c.shadow, fontSize: f.fsChip, padding: `0 ${f.padX}px` }}>{c.label}</span>
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
