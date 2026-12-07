import type { CheckResponse, DictionaryEntry, InstanceConfig } from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(r: Response): Promise<ApiError> {
  let msg = `Erreur ${r.status}`;
  let detail = false;
  try {
    const j = await r.json();
    if (typeof j.detail === "string") {
      msg = j.detail;
      detail = true;
    }
  } catch {
    /* corps non JSON */
  }
  if (!detail && (r.status === 502 || r.status === 503 || r.status === 504)) {
    msg = "Le service de correction est momentanément indisponible.";
  }
  return new ApiError(r.status, msg);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(`/api/v1${path}`, {
    ...init,
    headers: {
      ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(init.headers || {}),
    },
    credentials: "same-origin",
    cache: "no-store",
  });
  if (r.status === 401 && !path.startsWith("/auth/") && !path.startsWith("/admin")) {
    // Session expirée (authentification activée) : l'application affiche la page de connexion.
    window.dispatchEvent(new Event("correcteur:connexion-requise"));
  }
  if (!r.ok) throw await parseError(r);
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export interface CheckOptionsPayload {
  profile: string;
  spelling_variant?: string | null;
  disabled_rules: string[];
  disabled_categories: string[];
  ignored_keys: string[];
  ignored_words: string[];
  personal_dictionary: DictionaryEntry[];
}

export function check(text: string, options: CheckOptionsPayload, signal?: AbortSignal) {
  return api<CheckResponse>("/check", { method: "POST", body: JSON.stringify({ text, options }), signal });
}

export interface RelectureResult {
  modifications: { start: number; end: number; original: string; replacement: string }[];
  paragraphes_ignores: number;
  modele: string;
  secondes: number;
}

export type RelectureMode = "grammaire" | "style";

export function relecture(text: string, mode: RelectureMode, signal?: AbortSignal) {
  return api<RelectureResult>("/relecture", { method: "POST", body: JSON.stringify({ text, mode }), signal });
}

export function getConfig() {
  return api<InstanceConfig>("/config");
}

/** Valeur de « jeton » signifiant : administrateur par sa session (groupe d'administration). */
export const SESSION_ADMIN = "session";

export function adminHeaders(token: string): HeadersInit {
  return token === SESSION_ADMIN ? {} : { Authorization: `Bearer ${token}` };
}
