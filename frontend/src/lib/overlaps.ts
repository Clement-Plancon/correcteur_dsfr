/**
 * Deux corrections incompatibles dans un même segment : mêmes règles que l'API
 * (`plan_edits`, backend/correcteur/documents/base.py).
 * - deux remplacements dont les passages se recouvrent ;
 * - une insertion (passage vide) à l'intérieur d'un passage remplacé ;
 * - deux insertions au même endroit.
 * Une insertion au bord d'un passage remplacé est compatible.
 */
export interface Span {
  start: number;
  end: number;
}

export function overlaps(a: Span, b: Span): boolean {
  const ia = a.start === a.end;
  const ib = b.start === b.end;
  if (ia && ib) return a.start === b.start;
  if (ia) return b.start < a.start && a.start < b.end;
  if (ib) return a.start < b.start && b.start < a.end;
  return a.start < b.end && b.start < a.end;
}
