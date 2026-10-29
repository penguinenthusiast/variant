import { describe, expect, it } from "vitest";
import { captionText, pickRef } from "./sceneLayout";

describe("pickRef", () => {
  it("uses the default stage on a desktop window", () => {
    expect(pickRef(1000, 760).ref).toEqual({ w: 1000, h: 700 });
  });
  it("uses the wide stage on a short laptop", () => {
    expect(pickRef(900, 420).ref).toEqual({ w: 900, h: 460 });
  });
  it("uses the tall stage on a phone and never scales past 1.15", () => {
    const { ref, scale } = pickRef(360, 700);
    expect(ref).toEqual({ w: 400, h: 760 });
    expect(scale).toBeLessThanOrEqual(1.15);
  });
});

describe("captionText", () => {
  const raw = "A level {level} record in lung cancer for this gene is about a different variant.";
  it("fills the level from the data (F-2)", () => {
    expect(captionText(raw, "A")).toBe("A level A record in lung cancer for this gene is about a different variant.");
  });
  it("drops the level when there is none", () => {
    expect(captionText(raw, "")).toBe("A record in lung cancer for this gene is about a different variant.");
  });
});
