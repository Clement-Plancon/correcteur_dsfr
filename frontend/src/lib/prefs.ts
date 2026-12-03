/**
 * Préférences personnelles, conservées uniquement dans le navigateur (localStorage).
 * Elles sont envoyées avec chaque requête d'analyse et ne sont jamais stockées par le serveur.
 */
import { useSyncExternalStore } from "react";
import type { DictionaryEntry } from "../types";

export interface Prefs {
  profile: string;
  spellingVariant: "" | "toutes" | "classique" | "rectifiee";
  personalDictionary: DictionaryEntry[];
  ignoredRules: { id: string; label: string }[];
  ignoredWords: string[];
  disabledCategories: string[];
  autoCheck: boolean;
  debounceMs: number;
  browserSpellcheck: boolean;
  showStyle: boolean;
  fontSize: number;
}

export const DEFAULT_PREFS: Prefs = {
  profile: "standard",
  spellingVariant: "",
  personalDictionary: [],
  ignoredRules: [],
  ignoredWords: [],
  disabledCategories: [],
  autoCheck: true,
  debounceMs: 800,
  browserSpellcheck: false,
  showStyle: true,
  fontSize: 17,
};

const KEY = "correcteur.preferences.v1";
const listeners = new Set<() => void>();
let current: Prefs = load();

function load(): Prefs {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    return { ...DEFAULT_PREFS, ...(typeof parsed === "object" && parsed ? parsed : {}) };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function getPrefs(): Prefs {
  return current;
}

export function setPrefs(patch: Partial<Prefs> | ((p: Prefs) => Partial<Prefs>)) {
  const delta = typeof patch === "function" ? patch(current) : patch;
  current = { ...current, ...delta };
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    /* stockage indisponible (navigation privée stricte) : préférences de session seulement */
  }
  listeners.forEach((l) => l());
}

export function resetPrefs() {
  current = { ...DEFAULT_PREFS };
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignoré */
  }
  listeners.forEach((l) => l());
}

export function usePrefs(): Prefs {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => current,
  );
}

export function addPersonalWord(term: string, note = "") {
  const t = term.trim();
  if (!t) return;
  setPrefs((p) =>
    p.personalDictionary.some((e) => e.term === t)
      ? {}
      : { personalDictionary: [...p.personalDictionary, { term: t, status: "autorise", replacement: "", note }] },
  );
}

export function checkOptionsFromPrefs(p: Prefs, ignoredKeys: string[] = []) {
  return {
    profile: p.profile,
    spelling_variant: p.spellingVariant || null,
    disabled_rules: p.ignoredRules.map((r) => r.id),
    disabled_categories: p.disabledCategories,
    ignored_keys: ignoredKeys,
    ignored_words: p.ignoredWords,
    personal_dictionary: p.personalDictionary,
  };
}
