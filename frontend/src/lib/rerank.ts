/**
 * Classement des propositions des moteurs d'après la relecture par modèle de langue : lorsque le
 * modèle corrige le même passage comme l'une des propositions (autre que la première), celle-ci passe
 * en tête. Mesure sur le corpus de développement (evaluation/llm_benchmark.py, configuration
 * « reclassement ») : première proposition exacte 0,817 → 0,889, sans changer les signalements.
 */
export interface Span {
  from: number;
  to: number;
}
export interface Modification {
  start: number;
  end: number;
  replacement: string;
}

/** Indice de la proposition de ``item`` qui produit localement la correction ``m`` (-1 sinon). */
export function matchingReplacement(doc: string, item: Span & { replacements: string[] }, m: Modification): number {
  if (!(m.start < item.to && item.from < m.end) && !(m.start === m.end && item.from <= m.end && m.start <= item.to)) {
    return -1;
  }
  const a = Math.min(item.from, m.start);
  const b = Math.max(item.to, m.end);
  const target = doc.slice(a, m.start) + m.replacement + doc.slice(m.end, b);
  return item.replacements.findIndex((r) => doc.slice(a, item.from) + r + doc.slice(item.to, b) === target);
}

/** Nouvel ordre des propositions (clé → propositions) pour les signalements reclassés. */
export function rerank<T extends Span & { key: string; replacements: string[] }>(
  doc: string,
  items: T[],
  mods: Modification[],
): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const it of items) {
    for (const m of mods) {
      const k = matchingReplacement(doc, it, m);
      if (k > 0) {
        out.set(it.key, [it.replacements[k], ...it.replacements.slice(0, k), ...it.replacements.slice(k + 1)]);
        break;
      }
      if (k === 0) break;
    }
  }
  return out;
}
