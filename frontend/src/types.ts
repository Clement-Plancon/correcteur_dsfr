export type Category =
  | "orthographe"
  | "grammaire"
  | "conjugaison"
  | "typographie"
  | "style"
  | "terminologie"
  | "autre";

export interface Source {
  engine: string;
  rule_id: string;
  engine_category: string;
  message: string;
  replacements: string[];
}

export interface Suggestion {
  id: string;
  ignore_key: string;
  category: Category;
  subcategory: string;
  kind: "erreur" | "suggestion";
  severity: "erreur" | "avertissement" | "information";
  original: string;
  start: number;
  end: number;
  start_utf16: number;
  end_utf16: number;
  replacements: string[];
  message: string;
  explanation: string;
  rule_id: string;
  sources: Source[];
  agreement: "unanime" | "unique" | "divergent";
  unambiguous: boolean;
  conflicts: { id: string; type: string }[];
  location?: { segment_id: string; label: string; page: number | null } | null;
}

export interface EngineStatus {
  name: string;
  label: string;
  status: "ok" | "desactive" | "indisponible" | "erreur";
  duration_ms: number;
  version: string;
  detail: string;
}

export interface CheckResponse {
  text_length: number;
  degraded: boolean;
  engines: EngineStatus[];
  suggestions: Suggestion[];
  stats: { by_category: Record<string, number>; errors: number; suggestions: number };
  duration_ms: number;
}

export interface Profile {
  id: string;
  label: string;
  description: string;
  categories: Category[];
  technical_filter: boolean;
  dictionaries: string[];
}

export interface FormatInfo {
  id: string;
  label: string;
  extensions: string[];
  reinjection: boolean;
  /** La copie produite surligne et commente les corrections (PDF) au lieu de modifier le texte. */
  annotations?: boolean;
  /** Ancien format converti par LibreOffice : format du fichier corrigé (docx, xlsx, pptx). */
  converted_to?: string;
  limitations: string[];
}

export interface InstanceConfig {
  instance_name: string;
  theme: "dsfr" | "neutre";
  limits: { max_text_chars: number; max_upload_mb: number; relecture_ia_max_chars?: number };
  features: { documents: boolean; ocr: boolean; admin: boolean; lexique?: boolean; relecture_ia?: boolean };
  engines: Record<string, { ok: boolean; enabled: boolean }>;
  categories: Category[];
  profiles: Profile[];
  formats: FormatInfo[];
}

export interface DictionaryEntry {
  term: string;
  status: "autorise" | "deconseille";
  replacement: string;
  note: string;
}

export interface DictionaryInfo {
  id: string;
  label: string;
  description: string;
  builtin: boolean;
  enabled: boolean;
  profiles: string[];
  source: string;
  license: string;
  count: number | null;
}

export type JobStatus = "en_attente" | "extraction" | "analyse" | "pret" | "erreur" | "annule";

export interface DocWarning {
  code: string;
  message: string;
  level: "information" | "avertissement" | "bloquant";
}

export interface ExportInfo {
  kind: string;
  name: string;
  mime: string;
  applied: number;
  skipped: { id?: string; reason?: string }[] | unknown[];
  warnings: DocWarning[] | string[];
}

export interface Job {
  id: string | null;
  token?: string;
  filename: string;
  format: string;
  format_label: string;
  reinjection: boolean;
  annotations?: boolean;
  limitations: string[];
  status: JobStatus;
  step: string;
  progress: number;
  error: string | null;
  warnings: DocWarning[];
  not_analyzed: string[];
  meta: Record<string, unknown>;
  engines: EngineStatus[];
  degraded: boolean;
  counts: Record<string, number>;
  exports: ExportInfo[];
}

export interface Segment {
  id: string;
  text: string;
  label: string;
  group: string;
  group_label: string;
  editable: boolean;
  kind: string;
  page: number | null;
  meta?: Record<string, unknown>;
}

export interface JobResult {
  job: Job;
  segments: Segment[];
  suggestions: Record<string, Suggestion[]>;
}
