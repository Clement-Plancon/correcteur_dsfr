/**
 * Préférences personnelles, conservées dans le navigateur (localStorage) et envoyées avec chaque
 * requête d'analyse. Quand l'authentification est activée, l'utilisateur peut choisir de les
 * synchroniser entre ses appareils : elles sont alors aussi enregistrées sur le serveur
 * (`/api/v1/auth/preferences`), sous une empreinte de son compte, et supprimables à tout moment.
 */
import { useSyncExternalStore } from "react";
import { api } from "../api";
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
let sync: SyncState = { active: false, available: false, error: "" };
let pushTimer: ReturnType<typeof setTimeout> | undefined;

export interface SyncState {
  /** Synchronisation activée pour ce compte (préférences présentes sur le serveur). */
  active: boolean;
  /** Authentification activée et utilisateur connecté : la synchronisation est proposée. */
  available: boolean;
  error: string;
}

/** Ne garde que les clés connues, du type attendu (données venues du serveur ou d'un fichier). */
export function sanitizePrefs(data: unknown): Partial<Prefs> {
  const clean: Partial<Prefs> = {};
  if (typeof data !== "object" || data === null) return clean;
  const d = data as Record<string, unknown>;
  for (const k of Object.keys(DEFAULT_PREFS) as (keyof Prefs)[]) {
    if (k in d && typeof d[k] === typeof DEFAULT_PREFS[k] && Array.isArray(d[k]) === Array.isArray(DEFAULT_PREFS[k])) {
      (clean as Record<string, unknown>)[k] = d[k];
    }
  }
  return clean;
}

function notify() {
  listeners.forEach((l) => l());
}

function persist() {
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    /* stockage indisponible (navigation privée stricte) : préférences de session seulement */
  }
}

function schedulePush() {
  if (!sync.active) return;
  clearTimeout(pushTimer);
  pushTimer = setTimeout(() => {
    api("/auth/preferences", { method: "PUT", body: JSON.stringify(current) })
      .then(() => {
        if (sync.error) {
          sync = { ...sync, error: "" };
          notify();
        }
      })
      .catch(() => {
        sync = { ...sync, error: "La dernière modification n’a pas pu être synchronisée." };
        notify();
      });
  }, 800);
}

/** Lit l'état de synchronisation du compte connecté ; adopte les préférences du serveur s'il y en a. */
export async function initSync(connected: boolean): Promise<void> {
  if (!connected) {
    sync = { active: false, available: false, error: "" };
    notify();
    return;
  }
  try {
    const r = await api<{ synchronise: boolean; donnees: unknown }>("/auth/preferences");
    sync = { active: r.synchronise, available: true, error: "" };
    if (r.synchronise && r.donnees) {
      current = { ...DEFAULT_PREFS, ...sanitizePrefs(r.donnees) };
      persist();
    }
  } catch {
    sync = { active: false, available: false, error: "" };
  }
  notify();
}

/** Active (envoie les préférences de ce navigateur) ou désactive (les supprime du serveur). */
export async function setSync(on: boolean): Promise<void> {
  if (on) await api("/auth/preferences", { method: "PUT", body: JSON.stringify(current) });
  else await api("/auth/preferences", { method: "DELETE" });
  sync = { ...sync, active: on, error: "" };
  notify();
}

export function useSync(): SyncState {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => sync,
  );
}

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
  persist();
  notify();
  schedulePush();
}

export function resetPrefs() {
  current = { ...DEFAULT_PREFS };
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignoré */
  }
  notify();
  schedulePush();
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
