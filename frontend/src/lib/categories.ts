import type { Category, Suggestion } from "../types";

export interface CategoryMeta {
  label: string;
  /** Description du soulignement, pour ne pas reposer sur la couleur seule. */
  underline: string;
  icon: string;
}

export const CATEGORIES: Record<Category, CategoryMeta> = {
  orthographe: { label: "Orthographe", underline: "ondulé", icon: "fr-icon-edit-line" },
  grammaire: { label: "Grammaire", underline: "double", icon: "fr-icon-links-line" },
  conjugaison: { label: "Conjugaison", underline: "tirets", icon: "fr-icon-time-line" },
  typographie: { label: "Typographie", underline: "pointillé", icon: "fr-icon-font-size" },
  style: { label: "Style", underline: "pointillé fin", icon: "fr-icon-lightbulb-line" },
  terminologie: { label: "Terminologie", underline: "continu épais", icon: "fr-icon-book-2-line" },
  autre: { label: "Autre", underline: "continu", icon: "fr-icon-question-line" },
};

export const CATEGORY_ORDER: Category[] = [
  "orthographe",
  "grammaire",
  "conjugaison",
  "typographie",
  "terminologie",
  "style",
  "autre",
];

/** Niveau de confiance affiché : un signalement unanime est nettement plus souvent juste
 * (mesure : evaluation/results/fiabilite-*.json, docs/BENCHMARKS.md). */
export const CONFIANCE_LABEL: Record<Suggestion["agreement"], string> = {
  unanime: "Étayé : accord des moteurs",
  unique: "À vérifier : un seul moteur",
  divergent: "À vérifier : moteurs en désaccord",
};

export const AGREEMENT_LABEL: Record<Suggestion["agreement"], string> = {
  unanime: "Signalé par tous les moteurs actifs",
  unique: "Signalé par un seul moteur",
  divergent: "Moteurs en désaccord sur la correction",
};

export const ENGINE_LABEL: Record<string, string> = {
  languagetool: "LanguageTool",
  grammalecte: "Grammalecte",
  dictionnaires: "Dictionnaires",
  regles: "Règles typographiques intégrées",
  propre: "Moteur linguistique intégré",
};

export function kindLabel(s: Suggestion): string {
  return s.kind === "erreur" ? "Erreur" : "Suggestion facultative";
}

export function plural(n: number, one: string, many: string): string {
  return `${n.toLocaleString("fr-FR")} ${n > 1 ? many : one}`;
}
