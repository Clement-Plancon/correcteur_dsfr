import { describe, expect, it } from "vitest";
import { overlaps } from "./overlaps";

const r = (start: number, end: number) => ({ start, end });

describe("overlaps (mêmes règles que plan_edits côté API)", () => {
  it("remplacements qui se recouvrent", () => {
    expect(overlaps(r(2, 5), r(4, 6))).toBe(true);
    expect(overlaps(r(2, 5), r(5, 7))).toBe(false);
  });
  it("insertion dans un passage remplacé, ou au bord", () => {
    expect(overlaps(r(3, 3), r(2, 5))).toBe(true);
    expect(overlaps(r(2, 5), r(3, 3))).toBe(true);
    expect(overlaps(r(2, 2), r(2, 5))).toBe(false);
    expect(overlaps(r(5, 5), r(2, 5))).toBe(false);
  });
  it("deux insertions au même endroit", () => {
    expect(overlaps(r(4, 4), r(4, 4))).toBe(true);
    expect(overlaps(r(4, 4), r(5, 5))).toBe(false);
  });
});
