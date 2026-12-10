/** Statistiques de rédaction calculées localement. */

export interface TextStats {
  characters: number;
  charactersNoSpaces: number;
  words: number;
  sentences: number;
  paragraphs: number;
  syllables: number;
  avgWordsPerSentence: number;
  longSentences: number;
  readingMinutes: number;
  /** Indice de lisibilité de Kandel et Moles (adaptation française de Flesch). */
  kandelMoles: number | null;
}

const WORD = /[\p{L}\p{N}]+(?:[’'-][\p{L}\p{N}]+)*/gu;
const VOWELS = /[aeiouyàâäéèêëîïôöùûüÿæœ]+/gi;

export function countSyllables(word: string): number {
  const w = word.toLowerCase().replace(/[^a-zàâäéèêëîïôöùûüÿæœç]/g, "");
  if (!w) return 0;
  let n = (w.match(VOWELS) || []).length;
  // « e » muet final (hors mots d'une syllabe) : « table » = 2 syllabes écrites, 1 prononcée.
  if (n > 1 && /[^aeiouy]es?$/.test(w)) n -= 1;
  if (n > 1 && /[^aeiouy]ent$/.test(w)) n -= 1;
  return Math.max(1, n);
}

export function splitSentences(text: string): string[] {
  return text
    .split(/(?<=[.!?…])\s+|\n+/u)
    .map((s) => s.trim())
    .filter((s) => /[\p{L}\p{N}]/u.test(s));
}

export function computeStats(text: string): TextStats {
  const words = text.match(WORD) || [];
  const sentences = splitSentences(text);
  const paragraphs = text.split(/\n\s*\n|\n/).filter((p) => p.trim()).length;
  const syllables = words.reduce((a, w) => a + countSyllables(w), 0);
  const nw = words.length;
  const ns = Math.max(1, sentences.length);
  const longSentences = sentences.filter((s) => (s.match(WORD) || []).length > 30).length;
  const km = nw >= 30 ? 207 - 1.015 * (nw / ns) - 73.6 * (syllables / nw) : null;
  return {
    characters: [...text].length,
    charactersNoSpaces: [...text.replace(/\s/g, "")].length,
    words: nw,
    sentences: sentences.length,
    paragraphs,
    syllables,
    avgWordsPerSentence: sentences.length ? nw / sentences.length : 0,
    longSentences,
    readingMinutes: nw / 230,
    kandelMoles: km === null ? null : Math.round(km),
  };
}

export function readabilityLabel(score: number | null): string {
  if (score === null) return "Texte trop court pour une estimation";
  if (score >= 80) return "Très facile";
  if (score >= 70) return "Facile";
  if (score >= 60) return "Assez facile";
  if (score >= 50) return "Standard";
  if (score >= 40) return "Assez difficile";
  if (score >= 30) return "Difficile";
  return "Très difficile";
}
