import { describe, expect, it } from "vitest";
import { type Zone, rectsFor } from "./zones";

const zones: Zone[] = [
  [0, 3, 0, 100, 700, 130, 712], // « Les »
  [4, 10, 0, 135, 700, 195, 712], // « agents »
  [11, 14, 1, 72, 650, 102, 662], // « ont », page suivante
];

describe("rectsFor", () => {
  it("découpe un mot proportionnellement", () => {
    expect(rectsFor(zones, 5, 7)).toEqual([{ page: 0, r: [145, 700, 165, 712] }]);
  });
  it("couvre plusieurs mots et pages", () => {
    const r = rectsFor(zones, 2, 13);
    expect(r.map((x) => x.page)).toEqual([0, 0, 1]);
    expect(r[0].r[0]).toBeCloseTo(120);
  });
  it("marque le caractère suivant pour une insertion", () => {
    expect(rectsFor(zones, 4, 4)).toEqual([{ page: 0, r: [135, 700, 145, 712] }]);
  });
  it("ignore un passage sans zone (espace)", () => {
    expect(rectsFor(zones, 3, 4)).toEqual([]);
  });
});
