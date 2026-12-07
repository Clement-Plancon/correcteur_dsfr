/* Zones d'un segment dans un aperçu PDF : [début, fin, page, x0, y0, x1, y1]
   (positions UTF-16 dans le texte du segment, page à partir de 0, rectangle en points PDF). */
export type Zone = [number, number, number, number, number, number, number];
export type ZoneMap = Record<string, Zone[]>;

/** Rectangles (points PDF) couverts par le passage [start, end) d'un segment, par page. */
export function rectsFor(zones: Zone[], start: number, end: number): { page: number; r: [number, number, number, number] }[] {
  const out: { page: number; r: [number, number, number, number] }[] = [];
  const s0 = start;
  const e0 = end > start ? end : start + 1; // insertion : on marque le caractère suivant
  for (const [zs, ze, page, x0, y0, x1, y1] of zones) {
    const s = Math.max(s0, zs);
    const e = Math.min(e0, ze);
    if (s >= e) continue;
    // Largeur des caractères supposée uniforme dans un mot.
    const w = (x1 - x0) / (ze - zs);
    out.push({ page, r: [x0 + (s - zs) * w, y0, x0 + (e - zs) * w, y1] });
  }
  return out;
}
