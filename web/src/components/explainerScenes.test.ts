import { describe, expect, it } from "vitest";
import type { Explainer } from "../api/client";
import fixture from "../test-fixtures/explainer.json";
import { howCaptions, howFrame } from "./howLayout";
import { archFrame } from "./archLayout";

const x = fixture as unknown as Explainer;
const bad = (v: unknown) => /NaN|undefined|Infinity/.test(JSON.stringify(v));

describe("How it works scene (Plan 08)", () => {
  it.each([[1000, 640], [400, 760]])("gives valid values at every scroll position (%i × %i)", (w, h) => {
    for (let i = 0; i <= 100; i += 1) expect(bad(howFrame(i / 100, w, h, 2.3, x))).toBe(false);
  });
  it("lands every record: the counters end on the API's numbers", () => {
    const f = howFrame(0.7, 1000, 640, 0, x);
    expect([f.legend.exact, f.legend.broader, f.legend.aside]).toEqual([x.counts.exact, x.counts.broader, x.counts.set_aside]);
  });
  it("draws the conflict from the API: an arrow, a bar and a dotted line", () => {
    const f = howFrame(0.86, 1000, 640, 0, x);
    expect(f.edges.map((e) => e.kind)).toEqual(["arrow", "arrow", "arrow", "bar", "dot"]);
    expect(f.edges.map((e) => e.label)).toContain(`${x.conflict!.resistance[0]} ⊣`);
  });
  it("states the counts in its captions", () => {
    const text = howCaptions(x).map((c) => c[1]).join(" ");
    expect(text).toContain(`the other ${x.counts.set_aside}`);
  });
});

describe("Architecture scene (Plan 08)", () => {
  it.each([[1240, 720], [420, 960]])("gives valid values at every scroll position (%i × %i)", (w, h) => {
    for (let i = 0; i <= 100; i += 1) expect(bad(archFrame(i / 100, w, h, 2.3, x))).toBe(false);
  });
  it("walks the eight packages in order", () => {
    const seen = [...new Set(Array.from({ length: 101 }, (_, i) => archFrame(i / 100, 1240, 720, 0, x).cur))];
    expect(seen).toEqual([0, 1, 2, 3, 4, 5, 6, 7]);
  });
  it("hides moving type tags on the phone layout, where they would cover the agent box", () => {
    expect(archFrame(0.45, 420, 960, 0, x).mols.every((m) => m.lo === 0)).toBe(true);
    expect(archFrame(0.45, 1240, 720, 0, x).mols.some((m) => m.lo > 0)).toBe(true);
  });
});
