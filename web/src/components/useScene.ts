import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { useAnimationFrame, useInView, useMotionValueEvent, useReducedMotion, useScroll, useSpring } from "motion/react";

export type Box = { ref: { w: number; h: number }; scale: number; aw: number; ah: number };

/**
 * Drives a pinned, scroll-scrubbed scene (Plan 08, item 4): progress through the section with
 * inertia, a clock for ambient motion that runs only while the scene is on screen, and the stage's
 * measured size mapped to one of the scene's reference compositions. With reduced motion the
 * progress follows the scroll exactly and the clock stands still.
 */
export function useScene(section: RefObject<HTMLElement | null>, pick: (aw: number, ah: number) => { ref: { w: number; h: number }; scale: number }) {
  const area = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion() ?? false;
  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end end"] });
  const smooth = useSpring(scrollYProgress, { stiffness: 140, damping: 30, mass: 0.4 });
  const [p, setP] = useState(0);
  useMotionValueEvent(smooth, "change", (v) => { if (!reduce) setP(v); });
  useMotionValueEvent(scrollYProgress, "change", (v) => { if (reduce) setP(v); });
  const visible = useInView(section);
  const [tm, setTm] = useState(0);
  useAnimationFrame((t) => { if (visible && !reduce) setTm(t / 1000); });
  const [box, setBox] = useState<Box>(() => ({ ...pick(1000, 640), aw: 1000, ah: 640 }));
  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    const measure = () => setBox({ ...pick(el.clientWidth, el.clientHeight), aw: el.clientWidth, ah: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [pick]);
  const stage = {
    left: Math.round((box.aw - box.ref.w * box.scale) / 2), top: Math.round((box.ah - box.ref.h * box.scale) / 2),
    width: box.ref.w, height: box.ref.h, transform: `scale(${box.scale})`, transformOrigin: "0 0",
  };
  return { area, p, tm, box, stage, reduce };
}

/** Caption opacity and offset for a stage range: crossfades in 2% of the scroll, never overlapping. */
export function captionStyle(p: number, [a, b]: [number, number], first: boolean, last: boolean) {
  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  const fin = first ? 1 : clamp((p - a) / 0.02), fout = last ? 1 : clamp((b - p) / 0.02);
  return { opacity: Math.min(fin, fout), transform: `translateY(${(1 - fin) * 12 - (1 - fout) * 12}px)` };
}
