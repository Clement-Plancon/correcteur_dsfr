import { ApiError, api } from "../api";
import type { Job, JobResult } from "../types";
import { downloadBlob } from "./download";

const h = (token: string) => ({ "X-Document-Token": token });

export function uploadDocuments(files: File[], options: object) {
  const body = new FormData();
  for (const f of files) body.append("files", f, f.name);
  body.append("options", JSON.stringify(options));
  return api<Job[]>("/documents", { method: "POST", body });
}

export const jobStatus = (j: Job) => api<Job>(`/documents/${j.id}`, { headers: h(j.token!) });
export const jobResult = (j: Job) => api<JobResult>(`/documents/${j.id}/result`, { headers: h(j.token!) });
export const cancelJob = (j: Job) => api<Job>(`/documents/${j.id}/cancel`, { method: "POST", headers: h(j.token!) });
export const deleteJob = (j: Job) => api<void>(`/documents/${j.id}`, { method: "DELETE", headers: h(j.token!) });
export const reanalyzeJob = (j: Job, options: object) =>
  api<Job>(`/documents/${j.id}/analyze`, { method: "POST", headers: h(j.token!), body: JSON.stringify({ options }) });

export interface DecisionPayload {
  segment_id: string;
  suggestion_id: string;
  start: number;
  end: number;
  replacement: string;
}

/** Zones des segments dans l'aperçu de mise en page (voir components/PdfPreview.tsx). */
export const previewZones = (j: Job) =>
  api<{ zones: Record<string, [number, number, number, number, number, number, number][]>; found: number; total: number }>(
    `/documents/${j.id}/apercu/zones`,
    { headers: h(j.token!) },
  );
export const previewUrl = (j: Job, version: "original" | "corrige") =>
  `/api/v1/documents/${j.id}/apercu.pdf?version=${version}`;

export interface ExportWarning {
  code: string;
  message: string;
  level: string;
}

/** Mode d'export du document : PDF « directe » (texte remplacé lorsque c'est fiable, sinon copie annotée) ;
 * Word « suivi » (corrections enregistrées comme modifications suivies, à accepter ou refuser). */
export type ExportMode = "directe" | "suivi";

export async function exportJob(j: Job, kind: string, decisions: DecisionPayload[], mode?: ExportMode) {
  const extra = mode === "directe" ? { mode_pdf: "directe" } : mode === "suivi" ? { mode_docx: "suivi" } : {};
  const info = await api<{ name: string; applied: number; skipped: unknown[]; warnings: ExportWarning[] }>(
    `/documents/${j.id}/export`,
    {
      method: "POST",
      headers: h(j.token!),
      body: JSON.stringify({ kind, decisions, ...extra }),
    },
  );
  // Téléchargement par requête authentifiée : le jeton n'apparaît jamais dans une adresse.
  const r = await fetch(`/api/v1/documents/${j.id}/download/${kind}`, { headers: h(j.token!), cache: "no-store" });
  if (!r.ok) throw new ApiError(r.status, "Le téléchargement a échoué.");
  downloadBlob(await r.blob(), info.name);
  return info;
}
