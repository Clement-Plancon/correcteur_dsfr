import { overlaps } from "../lib/overlaps";
import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Badge } from "@codegouvfr/react-dsfr/Badge";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Input } from "@codegouvfr/react-dsfr/Input";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { type DragEvent, Fragment, Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CategoryFilters } from "../components/CategoryFilters";
import { EngineStatusAlert } from "../components/EngineStatusAlert";
import type { ZoneMap } from "../components/PdfPreview";
import { SuggestionDetail } from "../components/SuggestionDetail";
import { CATEGORIES, CATEGORY_ORDER, plural } from "../lib/categories";
import { useConfig } from "../lib/config";
import {
  type DecisionPayload,
  cancelJob,
  deleteJob,
  exportJob,
  type ExportMode,
  jobResult,
  jobStatus,
  previewUrl,
  previewZones,
  reanalyzeJob,
  uploadDocuments,
} from "../lib/documents";
import { checkOptionsFromPrefs, getPrefs, setPrefs, usePrefs } from "../lib/prefs";
import type { Category, Job, JobResult, Segment, Suggestion } from "../types";

// PDF.js n'est chargé qu'à l'ouverture d'un aperçu de mise en page.
const PdfPreview = lazy(() => import("../components/PdfPreview"));

const ACTIVE = new Set(["en_attente", "extraction", "analyse"]);
const STATUS_LABEL: Record<string, string> = {
  en_attente: "En attente",
  extraction: "Extraction",
  analyse: "Analyse",
  pret: "Prêt",
  erreur: "Échec",
  annule: "Annulé",
};


/* ---------------------------------------------------------------- dépôt */

function Dropzone({ onFiles, maxMb, accept }: { onFiles(f: File[]): void; maxMb: number; accept: string }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const files = [...e.dataTransfer.files];
    if (files.length) onFiles(files);
  };
  return (
    <div
      className={`dropzone ${over ? "is-over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <span className="fr-icon-upload-2-line fr-icon--lg" aria-hidden="true" />
      <p className={fr.cx("fr-mb-1w")}>Glissez-déposez vos documents ici, ou</p>
      <Button onClick={() => input.current?.click()}>Choisir des fichiers</Button>
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept={accept}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
      <p className={fr.cx("fr-text--xs", "fr-mt-1w", "fr-mb-0")}>
        {maxMb} Mo au maximum par fichier, 20 fichiers par envoi. Les fichiers sont supprimés automatiquement après
        traitement.
      </p>
    </div>
  );
}

/* ---------------------------------------------------------------- aperçu d'un segment */

interface MarkProps {
  sugg: Suggestion[];
  decisions: Map<string, DecisionPayload>;
  selected: string | null;
  showCorrected: boolean;
  onSelect(id: string): void;
}

/** Texte d'un segment découpé en passages simples et signalés (positions UTF-16). */
function markedParts(text: string, { sugg, decisions, selected, showCorrected, onSelect }: MarkProps): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  let pos = 0;
  const sorted = [...sugg].sort((a, b) => a.start_utf16 - b.start_utf16 || a.end_utf16 - b.end_utf16);
  for (const s of sorted) {
    if (s.start_utf16 < pos) continue; // chevauchement : affiché dans la liste seulement
    parts.push(text.slice(pos, s.start_utf16));
    const d = decisions.get(s.id);
    const label = `${CATEGORIES[s.category].label} : ${s.message}`;
    if (showCorrected && d) {
      parts.push(
        <ins key={s.id} className="doc-applied" title={`Remplace « ${s.original} »`}>
          {d.replacement || "∅"}
        </ins>,
      );
    } else {
      parts.push(
        <button
          key={s.id}
          type="button"
          data-suggestion={s.id}
          className={`doc-mark cm-sugg cm-sugg-${s.category} ${s.kind === "suggestion" ? "cm-sugg-optional" : ""} ${
            s.id === selected ? "cm-sugg-selected" : ""
          } ${d ? "is-decided" : ""}`}
          aria-label={`${text.slice(s.start_utf16, s.end_utf16) || "insertion"} — ${label}${d ? " (correction retenue)" : ""}`}
          onClick={() => onSelect(s.id)}
        >
          {text.slice(s.start_utf16, s.end_utf16) || "⁁"}
        </button>,
      );
    }
    pos = s.end_utf16;
  }
  parts.push(text.slice(pos));
  return parts.map((p, i) => <Fragment key={i}>{p}</Fragment>);
}

function SegmentView({ seg, ...marks }: MarkProps & { seg: Segment }) {
  return (
    <div className={`doc-segment ${seg.editable ? "" : "is-readonly"}`} data-kind={seg.kind}>
      <p className="doc-segment__label">
        {seg.label}
        {!seg.editable &&
          ` — lecture seule${typeof seg.meta?.reason === "string" ? ` (${seg.meta.reason})` : ""}`}
      </p>
      <p className="doc-segment__text" lang="fr">
        {markedParts(seg.text, marks)}
      </p>
    </div>
  );
}

/* ---------------------------------------------------------------- vue en grille (classeurs) */

// Fenêtre de la grille affichée d'un coup ; les feuilles plus grandes se parcourent par pages.
const MAX_GRID_ROWS = 500;
const MAX_GRID_COLS = 60;

function colIndex(letters: string) {
  let n = 0;
  for (const ch of letters) n = n * 26 + (ch.charCodeAt(0) - 64);
  return n;
}
function colLetters(n: number) {
  let out = "";
  while (n > 0) {
    const r = (n - 1) % 26;
    out = String.fromCharCode(65 + r) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}
const REF = /^([A-Z]{1,3})(\d{1,7})$/;

function SheetGrid({
  caption,
  segments,
  values,
  suggestions,
  ...marks
}: Omit<MarkProps, "sugg"> & {
  caption: string;
  segments: Segment[];
  values: Record<string, string>;
  suggestions: Record<string, Suggestion[]>;
}) {
  const cells = new Map<string, { segs: Segment[]; value?: string }>();
  let maxR = 1;
  let maxC = 1;
  const note = (ref: string) => {
    const m = REF.exec(ref);
    if (!m) return null;
    maxR = Math.max(maxR, Number(m[2]));
    maxC = Math.max(maxC, colIndex(m[1]));
    if (!cells.has(ref)) cells.set(ref, { segs: [] });
    return cells.get(ref)!;
  };
  for (const seg of segments) {
    const ref = typeof seg.meta?.cell === "string" ? seg.meta.cell : "";
    note(ref)?.segs.push(seg);
  }
  for (const [ref, v] of Object.entries(values)) {
    const c = note(ref);
    if (c && !c.segs.length) c.value = v;
  }
  const [r0, setR0] = useState(0);
  const [c0, setC0] = useState(0);
  // Cellule sélectionnée hors de la fenêtre (depuis la liste des suggestions) : la fenêtre la suit.
  useEffect(() => {
    const seg = marks.selected ? segments.find((x) => (suggestions[x.id] ?? []).some((g) => g.id === marks.selected)) : undefined;
    const m = REF.exec(typeof seg?.meta?.cell === "string" ? seg.meta.cell : "");
    if (!m) return;
    const r = Number(m[2]) - 1;
    const c = colIndex(m[1]) - 1;
    setR0((v) => (r < v || r >= v + MAX_GRID_ROWS ? Math.floor(r / MAX_GRID_ROWS) * MAX_GRID_ROWS : v));
    setC0((v) => (c < v || c >= v + MAX_GRID_COLS ? Math.floor(c / MAX_GRID_COLS) * MAX_GRID_COLS : v));
  }, [marks.selected, segments, suggestions]);
  const rows = Math.max(0, Math.min(maxR - r0, MAX_GRID_ROWS));
  const cols = Math.max(0, Math.min(maxC - c0, MAX_GRID_COLS));
  const paged = maxR > MAX_GRID_ROWS || maxC > MAX_GRID_COLS;
  return (
    <>
      {paged && (
        <nav className="sheet-grid__pager" aria-label="Parcourir la feuille">
          <p className={fr.cx("fr-text--xs", "fr-mb-1w")} aria-live="polite">
            Lignes {r0 + 1} à {r0 + rows} sur {maxR}, colonnes {colLetters(c0 + 1)} à {colLetters(c0 + cols)} sur{" "}
            {colLetters(maxC)}.
          </p>
          <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline", "fr-btns-group--sm")}>
            <li>
              <Button priority="tertiary" size="small" disabled={r0 === 0} onClick={() => setR0(Math.max(0, r0 - MAX_GRID_ROWS))}>
                Lignes précédentes
              </Button>
            </li>
            <li>
              <Button priority="tertiary" size="small" disabled={r0 + MAX_GRID_ROWS >= maxR} onClick={() => setR0(r0 + MAX_GRID_ROWS)}>
                Lignes suivantes
              </Button>
            </li>
            <li>
              <Button priority="tertiary" size="small" disabled={c0 === 0} onClick={() => setC0(Math.max(0, c0 - MAX_GRID_COLS))}>
                Colonnes précédentes
              </Button>
            </li>
            <li>
              <Button priority="tertiary" size="small" disabled={c0 + MAX_GRID_COLS >= maxC} onClick={() => setC0(c0 + MAX_GRID_COLS)}>
                Colonnes suivantes
              </Button>
            </li>
          </ul>
        </nav>
      )}
      <div className="sheet-grid__wrap">
        <table className="sheet-grid">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <td />
              {Array.from({ length: cols }, (_, i) => (
                <th key={i} scope="col">
                  {colLetters(c0 + i + 1)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: rows }, (_, i) => r0 + i).map((r) => (
              <tr key={r}>
                <th scope="row">{r + 1}</th>
                {Array.from({ length: cols }, (_, i) => c0 + i).map((c) => {
                  const ref = `${colLetters(c + 1)}${r + 1}`;
                  const cell = cells.get(ref);
                  if (!cell) return <td key={c} />;
                  if (!cell.segs.length) return <td key={c} className="is-value">{cell.value}</td>;
                  return (
                    <td key={c} className={cell.segs.some((x) => !x.editable) ? "is-readonly" : ""} lang="fr">
                      {cell.segs.map((seg, k) => (
                        <Fragment key={seg.id}>
                          {k > 0 && <br />}
                          {markedParts(seg.text, { ...marks, sugg: suggestions[seg.id] ?? [] })}
                        </Fragment>
                      ))}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ---------------------------------------------------------------- espace de travail */

function Workspace({ job, onClose }: { job: Job; onClose(): void }) {
  const [data, setData] = useState<JobResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [group, setGroup] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [decisions, setDecisions] = useState<Map<string, DecisionPayload>>(new Map());
  const [hidden, setHidden] = useState<Set<Category>>(new Set());
  const [showCorrected, setShowCorrected] = useState(false);
  const [search, setSearch] = useState("");
  const [zoom, setZoom] = useState(100);
  const [busy, setBusy] = useState<string | null>(null);
  const [exportMsg, setExportMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // Aperçu de mise en page (PDF.js) : « rendu » pour les documents bureautiques, « pdf » pour les PDF.
  const [view, setView] = useState<"page" | "grille" | "texte" | null>(null);
  const [zones, setZones] = useState<ZoneMap | null>(null);
  const [zoneInfo, setZoneInfo] = useState<{ found: number; total: number } | null>(null);
  const [layoutErr, setLayoutErr] = useState<string | null>(null);
  const [exportedDoc, setExportedDoc] = useState(0);

  useEffect(() => {
    jobResult(job)
      .then((d) => {
        setData(d);
        setGroup(d.segments[0]?.group ?? null);
        if (d.job.exports.some((e) => e.kind === "document")) setExportedDoc(1);
      })
      .catch((e: Error) => setErr(e.message));
  }, [job]);

  const segById = useMemo(() => new Map((data?.segments ?? []).map((s) => [s.id, s])), [data]);
  const all = useMemo(() => {
    const out: Suggestion[] = [];
    if (!data) return out;
    for (const seg of data.segments) for (const s of data.suggestions[seg.id] ?? []) out.push(s);
    return out;
  }, [data]);
  const visible = all.filter((s) => !hidden.has(s.category));
  const counts = useMemo(() => {
    const c: Partial<Record<Category, number>> = {};
    for (const s of all) c[s.category] = (c[s.category] ?? 0) + 1;
    return c;
  }, [all]);
  const groups = useMemo(() => {
    const g: { id: string; label: string; count: number }[] = [];
    for (const seg of data?.segments ?? []) {
      let e = g.find((x) => x.id === seg.group);
      if (!e) g.push((e = { id: seg.group, label: seg.group_label, count: 0 }));
      e.count += (data?.suggestions[seg.id] ?? []).filter((s) => !hidden.has(s.category)).length;
    }
    return g;
  }, [data, hidden]);

  const layoutKind = (data?.job.meta?.apercu as string | null | undefined) ?? null;
  const gridValues = (data?.job.meta?.cellules as Record<string, Record<string, string>> | undefined) ?? null;
  // Vue par défaut : grille pour un classeur, mise en page si disponible, sinon texte extrait.
  const currentView = view ?? (gridValues ? "grille" : layoutKind ? "page" : "texte");
  const layoutOn = layoutKind !== null && currentView === "page";
  const gridOn = gridValues !== null && currentView === "grille";
  useEffect(() => {
    if (!gridOn || !selected) return;
    document.querySelector<HTMLElement>(`.sheet-grid [data-suggestion="${CSS.escape(selected)}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [gridOn, selected, group]);
  useEffect(() => {
    if (!layoutOn || zones || layoutErr) return;
    previewZones(job)
      .then((z) => {
        setZones(z.zones);
        setZoneInfo({ found: z.found, total: z.total });
      })
      .catch((e: Error) => setLayoutErr(e.message));
  }, [layoutOn, zones, layoutErr, job]);
  const visibleBySeg = useMemo(() => {
    const out: Record<string, Suggestion[]> = {};
    for (const [sid, list] of Object.entries(data?.suggestions ?? {})) out[sid] = list.filter((s) => !hidden.has(s.category));
    return out;
  }, [data, hidden]);
  const decidedIds = useMemo(() => new Set(decisions.keys()), [decisions]);

  if (err) return <Alert severity="error" description={err} small />;
  if (!data) return <p>Chargement des résultats…</p>;

  const segOf = (s: Suggestion) => segById.get(s.location?.segment_id ?? "");
  const current = selected ? all.find((s) => s.id === selected) : undefined;
  const q = search.trim().toLowerCase();
  const groupSegments = data.segments.filter(
    (s) => (q ? s.text.toLowerCase().includes(q) : s.group === group),
  );

  const decide = (s: Suggestion, replacement: string | null) => {
    const seg = segOf(s);
    if (!seg || !seg.editable) return;
    setDecisions((prev) => {
      const next = new Map(prev);
      if (replacement === null) next.delete(s.id);
      else {
        // Une seule correction par passage : les décisions en chevauchement sont annulées.
        for (const other of data.suggestions[seg.id] ?? []) if (other.id !== s.id && overlaps(other, s)) next.delete(other.id);
        next.set(s.id, { segment_id: seg.id, suggestion_id: s.id, start: s.start, end: s.end, replacement });
      }
      return next;
    });
  };

  const acceptAll = (cat: Category) => {
    setDecisions((prev) => {
      const next = new Map(prev);
      for (const seg of data.segments) {
        if (!seg.editable) continue;
        const taken: Suggestion[] = (data.suggestions[seg.id] ?? []).filter((s) => next.has(s.id));
        for (const s of data.suggestions[seg.id] ?? []) {
          if (s.category !== cat || !s.unambiguous || !s.replacements.length || next.has(s.id)) continue;
          if (taken.some((t) => overlaps(t, s))) continue;
          next.set(s.id, { segment_id: seg.id, suggestion_id: s.id, start: s.start, end: s.end, replacement: s.replacements[0] });
          taken.push(s);
        }
      }
      return next;
    });
  };

  const select = (id: string) => {
    setSelected(id);
    const s = all.find((x) => x.id === id);
    const seg = s && segOf(s);
    if (seg && !q) setGroup(seg.group);
  };

  const step = (dir: 1 | -1) => {
    if (!visible.length) return;
    const i = visible.findIndex((s) => s.id === selected);
    const n = i < 0 ? (dir === 1 ? 0 : visible.length - 1) : (i + dir + visible.length) % visible.length;
    select(visible[n].id);
  };

  const doExport = async (kind: string, mode?: ExportMode) => {
    setBusy(mode ?? kind);
    setExportMsg(null);
    try {
      const info = await exportJob(job, kind, [...decisions.values()], mode);
      if (kind === "document") setExportedDoc((n) => n + 1);
      const skipped = Array.isArray(info.skipped) ? info.skipped.length : 0;
      const all = Array.isArray(info.warnings) ? info.warnings : [];
      // Bilan de la correction directe d'un PDF : affiché tel quel (corrections appliquées, annotées et motifs).
      const pdfNotes = all.filter((w) => w.code === "pdf-directe" || (mode === "directe" && w.code === "pdf-annotation"));
      const warnings = all.filter((w) => w.level !== "information").length;
      setExportMsg({
        ok: true,
        text:
          `« ${info.name} » téléchargé.` +
          (kind === "document" || kind === "texte" ? ` ${plural(info.applied, "correction appliquée", "corrections appliquées")}.` : "") +
          (skipped ? ` ${plural(skipped, "correction n’a pas pu être appliquée", "corrections n’ont pas pu être appliquées")} (détail dans le rapport).` : "") +
          (warnings ? ` ${plural(warnings, "avertissement", "avertissements")} de fidélité.` : "") +
          (pdfNotes.length ? ` ${pdfNotes.map((w) => w.message).join(" ")}` : ""),
      });
    } catch (e) {
      setExportMsg({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const unamb: Partial<Record<Category, number>> = {};
  for (const s of visible) if (s.unambiguous && s.replacements.length && !decisions.has(s.id)) unamb[s.category] = (unamb[s.category] ?? 0) + 1;
  const editableCurrent = current ? segOf(current)?.editable !== false : false;

  return (
    <section aria-labelledby="titre-espace" className="workspace">
      <div className="workspace__head">
        <h2 className={fr.cx("fr-h4", "fr-mb-1w")} id="titre-espace">
          {job.filename}
        </h2>
        <Button size="small" priority="tertiary" iconId="fr-icon-arrow-left-line" onClick={onClose}>
          Retour à la liste
        </Button>
      </div>
      <p className={fr.cx("fr-text--sm")}>
        {data.job.format_label} · {plural(data.segments.length, "segment", "segments")} ·{" "}
        {plural(all.length, "signalement", "signalements")} · {plural(decisions.size, "correction retenue", "corrections retenues")}
      </p>
      <EngineStatusAlert engines={data.job.engines} degraded={data.job.degraded} />
      {(data.job.warnings.length > 0 || data.job.not_analyzed.length > 0 || data.job.limitations.length > 0) && (
        <details className="fidelity fr-mb-2w" open={data.job.warnings.some((w) => w.level !== "information")}>
          <summary>
            Rapport de fidélité et limites ({data.job.warnings.length + data.job.not_analyzed.length + data.job.limitations.length})
          </summary>
          <ul className={fr.cx("fr-text--sm")}>
            {data.job.warnings.map((w, i) => (
              <li key={`w${i}`}>
                <Badge small severity={w.level === "information" ? "info" : w.level === "bloquant" ? "error" : "warning"}>
                  {w.level}
                </Badge>{" "}
                {w.message}
              </li>
            ))}
            {data.job.not_analyzed.map((n, i) => (
              <li key={`n${i}`}>Non analysé : {n}</li>
            ))}
            {data.job.limitations.map((n, i) => (
              <li key={`l${i}`}>Limite du format : {n}</li>
            ))}
          </ul>
        </details>
      )}

      <div className="workspace__grid">
        {/* Navigation */}
        <nav className="workspace__nav" aria-label="Parties du document">
          <Input
            label="Rechercher dans le document"
            nativeInputProps={{ type: "search", value: search, onChange: (e) => setSearch(e.target.value) }}
          />
          {!q && (
            <ul className="group-list">
              {groups.map((g) => (
                <li key={g.id}>
                  <button
                    type="button"
                    className={`group-item ${g.id === group ? "is-current" : ""}`}
                    aria-current={g.id === group ? "page" : undefined}
                    onClick={() => setGroup(g.id)}
                  >
                    <span>{g.label}</span>
                    {g.count > 0 && <span className="group-count">{g.count}<span className="sr-only"> signalements</span></span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </nav>

        {/* Aperçu */}
        <div className="workspace__preview">
          <div className="preview-toolbar">
            {(layoutKind || gridValues) && (
              <>
                {gridValues && (
                  <Button size="small" priority={currentView === "grille" ? "primary" : "secondary"} aria-pressed={currentView === "grille"} onClick={() => setView("grille")}>
                    Grille
                  </Button>
                )}
                {layoutKind && (
                  <Button size="small" priority={currentView === "page" ? "primary" : "secondary"} aria-pressed={currentView === "page"} onClick={() => setView("page")}>
                    Mise en page
                  </Button>
                )}
                <Button size="small" priority={currentView === "texte" ? "primary" : "secondary"} aria-pressed={currentView === "texte"} onClick={() => setView("texte")}>
                  Texte extrait
                </Button>
                <span className="preview-toolbar__sep" aria-hidden="true" />
              </>
            )}
            <Button size="small" priority={showCorrected ? "secondary" : "primary"} aria-pressed={!showCorrected} onClick={() => setShowCorrected(false)}>
              Original
            </Button>
            <Button size="small" priority={showCorrected ? "primary" : "secondary"} aria-pressed={showCorrected} onClick={() => setShowCorrected(true)}>
              Après corrections
            </Button>
            <Button size="small" priority="tertiary" iconId="fr-icon-zoom-out-line" title="Réduire" onClick={() => setZoom((z) => Math.max(70, z - 10))}>
              <span className="sr-only">Réduire</span>
            </Button>
            <span className={fr.cx("fr-text--sm", "fr-mb-0")} aria-live="polite">
              {zoom} %
            </span>
            <Button size="small" priority="tertiary" iconId="fr-icon-zoom-in-line" title="Agrandir" onClick={() => setZoom((z) => Math.min(200, z + 10))}>
              <span className="sr-only">Agrandir</span>
            </Button>
          </div>
          {layoutOn ? (
            <p className={fr.cx("fr-text--xs", "fr-mb-1w")}>
              {layoutKind === "rendu"
                ? "Aperçu de la mise en page produit par LibreOffice : de légers écarts avec Microsoft Office sont possibles."
                : "Aperçu du PDF."}
              {!showCorrected && zoneInfo && zoneInfo.found < zoneInfo.total &&
                ` ${plural(zoneInfo.total - zoneInfo.found, "passage n’est pas localisé", "passages ne sont pas localisés")} dans l’aperçu (texte masqué, notes, hors zone d’impression) : ses signalements restent dans la liste et dans la vue « Texte extrait ».`}
              {showCorrected && " Fichier corrigé tel qu’exporté en dernier."}
            </p>
          ) : (
          <p className={fr.cx("fr-text--xs", "fr-mb-1w")}>
            {gridOn && !q
              ? "Vue en grille : cellules de texte analysées et, en gris, valeurs des autres cellules telles qu’enregistrées dans le fichier (sans format d’affichage pour les nombres et dates Excel)."
              : "Aperçu du texte extrait : la mise en page n’est pas représentée."}
            {job.annotations
              ? " La copie annotée conserve le contenu de l’original et y ajoute les corrections en commentaires."
              : job.reinjection
                ? " Le fichier exporté conserve la mise en forme de l’original."
                : " Ce format ne permet que l’export du texte corrigé et du rapport."}
          </p>
          )}
          {layoutOn ? (
            <div className="preview-body preview-body--page">
              {layoutErr ? (
                <Alert severity="warning" small description={`${layoutErr} La vue « Texte extrait » reste disponible.`} />
              ) : showCorrected && !exportedDoc ? (
                <p>Produisez le fichier corrigé (bouton « Télécharger le document corrigé ») pour afficher son aperçu.</p>
              ) : !zones ? (
                <p>Préparation de l’aperçu…</p>
              ) : (
                <Suspense fallback={<p>Chargement de l’aperçu…</p>}>
                <PdfPreview
                  url={previewUrl(job, showCorrected ? "corrige" : "original") + (showCorrected ? `&n=${exportedDoc}` : "")}
                  token={job.token!}
                  zones={showCorrected ? {} : zones}
                  suggestions={visibleBySeg}
                  decided={decidedIds}
                  selected={selected}
                  zoom={zoom}
                  onSelect={select}
                />
                </Suspense>
              )}
            </div>
          ) : gridOn && !q ? (
            <div className="preview-body preview-body--grid" style={{ fontSize: `${zoom}%` }}>
              <SheetGrid
                caption={groups.find((g) => g.id === group)?.label ?? ""}
                segments={groupSegments}
                values={gridValues?.[group ?? ""] ?? {}}
                suggestions={visibleBySeg}
                decisions={decisions}
                selected={selected}
                showCorrected={showCorrected}
                onSelect={select}
              />
            </div>
          ) : (
          <div className="preview-body" style={{ fontSize: `${zoom}%` }}>
            {groupSegments.length === 0 && <p>Aucun segment {q ? "ne contient ce texte" : "dans cette partie"}.</p>}
            {groupSegments.map((seg) => (
              <SegmentView
                key={seg.id}
                seg={seg}
                sugg={(data.suggestions[seg.id] ?? []).filter((s) => !hidden.has(s.category))}
                decisions={decisions}
                selected={selected}
                showCorrected={showCorrected}
                onSelect={select}
              />
            ))}
          </div>
          )}
        </div>

        {/* Corrections */}
        <aside className="workspace__side" aria-label="Corrections">
          <CategoryFilters
            counts={counts}
            hidden={hidden}
            onToggle={(c) =>
              setHidden((h) => {
                const n = new Set(h);
                if (n.has(c)) n.delete(c);
                else n.add(c);
                return n;
              })
            }
          />
          <div className="side-nav fr-mt-1w">
            <Button size="small" priority="secondary" iconId="fr-icon-arrow-up-line" onClick={() => step(-1)} disabled={!visible.length}>
              Précédent
            </Button>
            <Button size="small" priority="secondary" iconId="fr-icon-arrow-down-line" iconPosition="right" onClick={() => step(1)} disabled={!visible.length}>
              Suivant
            </Button>
          </div>
          {CATEGORY_ORDER.filter((c) => (unamb[c] ?? 0) > 0).map((c) => (
            <Button key={c} size="small" priority="tertiary" className="fr-mt-1w fr-mr-1w" onClick={() => acceptAll(c)}>
              {unamb[c] === 1 ? "Retenir la correction sûre en" : `Retenir les ${unamb[c]} corrections sûres en`} {CATEGORIES[c].label.toLowerCase()}
            </Button>
          ))}
          {current ? (
            <div className="detail-card fr-mt-2w">
              <p className={fr.cx("fr-text--xs", "fr-mb-1w")}>{current.location?.label}</p>
              <SuggestionDetail
                s={current}
                headingId="doc-detail"
                decided={decisions.get(current.id)?.replacement ?? null}
                actions={
                  editableCurrent
                    ? {
                        apply: (r) => {
                          decide(current, r);
                          step(1);
                        },
                      }
                    : {}
                }
              />
              {!editableCurrent && (
                <p className={fr.cx("fr-text--sm")}>Ce passage est en lecture seule : la correction n’est pas réinjectable.</p>
              )}
              {decisions.has(current.id) && (
                <Button size="small" priority="tertiary" iconId="fr-icon-arrow-go-back-line" onClick={() => decide(current, null)}>
                  Annuler la décision
                </Button>
              )}
            </div>
          ) : (
            <p className={fr.cx("fr-text--sm", "fr-mt-2w")}>Sélectionnez un passage souligné ou utilisez « Suivant ».</p>
          )}
          {decisions.size > 0 && (
            <Button size="small" priority="tertiary no outline" className="fr-mt-1w" onClick={() => setDecisions(new Map())}>
              Annuler toutes les décisions
            </Button>
          )}
          <h3 className={fr.cx("fr-h6", "fr-mt-3w")}>Exporter</h3>
          <ul className="export-list">
            <li>
              <Button
                size="small"
                iconId="fr-icon-file-download-line"
                disabled={!job.reinjection || busy !== null}
                onClick={() => void doExport("document")}
                title={
                  !job.reinjection
                    ? "Réinjection non disponible pour ce format"
                    : job.annotations
                      ? "Copie de l’original où les corrections retenues sont surlignées et commentées ; le texte n’est pas modifié"
                      : "Copie de l’original avec les corrections retenues"
                }
              >
                {job.annotations ? "Copie annotée" : "Document corrigé"} ({data.job.format.toUpperCase()})
              </Button>
              {job.annotations && (
                <p className={fr.cx("fr-text--xs")}>
                  Le texte n’est pas modifié : les corrections retenues y sont surlignées et commentées.
                </p>
              )}
              {!job.reinjection && <p className={fr.cx("fr-text--xs")}>Réinjection non disponible pour ce format.</p>}
            </li>
            {job.format === "pdf" && (
              <li>
                <Button
                  size="small"
                  priority="secondary"
                  iconId="fr-icon-file-download-line"
                  disabled={busy !== null}
                  onClick={() => void doExport("document", "directe")}
                  title="Le texte des corrections est remplacé dans le PDF lorsque c’est sans risque pour la mise en page ; les autres sont surlignées et commentées"
                >
                  PDF corrigé (correction directe)
                </Button>
                <p className={fr.cx("fr-text--xs")}>
                  Chaque correction est appliquée dans le texte du PDF seulement si la police contient déjà les
                  caractères nécessaires et si la ligne garde sa mise en page ; les autres restent surlignées et
                  commentées. Le bilan s’affiche après l’export.
                </p>
              </li>
            )}
            {job.format === "docx" && (
              <li>
                <Button
                  size="small"
                  priority="secondary"
                  iconId="fr-icon-file-download-line"
                  disabled={busy !== null}
                  onClick={() => void doExport("document", "suivi")}
                  title="Chaque correction retenue apparaît dans Word comme une modification suivie, à accepter ou refuser"
                >
                  Document avec modifications suivies (DOCX)
                </Button>
                <p className={fr.cx("fr-text--xs")}>
                  Le texte d’origine est conservé : chaque correction est une suppression suivie d’une insertion au nom
                  de « Correcteur », que l’on accepte ou refuse dans le traitement de texte.
                </p>
              </li>
            )}
            <li>
              <Button size="small" priority="secondary" disabled={busy !== null} onClick={() => void doExport("texte")}>
                Texte corrigé (TXT)
              </Button>
            </li>
            <li>
              <Button size="small" priority="secondary" disabled={busy !== null} onClick={() => void doExport("rapport-csv")}>
                Rapport (CSV)
              </Button>
            </li>
            <li>
              <Button size="small" priority="secondary" disabled={busy !== null} onClick={() => void doExport("rapport-json")}>
                Rapport (JSON)
              </Button>
            </li>
          </ul>
          {busy && <p className={fr.cx("fr-text--sm")} aria-live="polite">Préparation de l’export…</p>}
          {exportMsg && (
            <Alert small severity={exportMsg.ok ? "success" : "error"} description={exportMsg.text} className="fr-mt-1w" />
          )}
        </aside>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- page */

export function DocumentsPage() {
  const { config } = useConfig();
  const prefs = usePrefs();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const jobsRef = useRef(jobs);
  jobsRef.current = jobs;

  const update = (j: Job) => setJobs((all) => all.map((x) => (x.id === j.id ? { ...j, token: x.token } : x)));

  // Suivi de l'avancement des traitements en cours.
  useEffect(() => {
    const t = window.setInterval(() => {
      for (const j of jobsRef.current) {
        if (j.id && ACTIVE.has(j.status)) jobStatus(j).then(update).catch(() => {});
      }
    }, 1000);
    return () => window.clearInterval(t);
  }, []);

  // Suppression des documents côté serveur à la fermeture de la page (au mieux).
  useEffect(() => {
    const h = () => {
      for (const j of jobsRef.current) {
        if (j.id && j.token) void fetch(`/api/v1/documents/${j.id}`, { method: "DELETE", headers: { "X-Document-Token": j.token }, keepalive: true });
      }
    };
    window.addEventListener("pagehide", h);
    return () => window.removeEventListener("pagehide", h);
  }, []);

  const onFiles = useCallback(async (files: File[]) => {
    setErr(null);
    setUploading(true);
    try {
      const res = await uploadDocuments(files, checkOptionsFromPrefs(getPrefs()));
      setJobs((all) => [...res.map((j, i) => (j.id ? j : { ...j, id: null, filename: j.filename ?? files[i]?.name })), ...all]);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setUploading(false);
    }
  }, []);

  const remove = async (j: Job) => {
    if (j.id) await deleteJob(j).catch(() => {});
    setJobs((all) => all.filter((x) => x !== j));
    if (open === j.id) setOpen(null);
  };

  const formats = config?.formats ?? [];
  const accept = formats.flatMap((f) => f.extensions).join(",");
  const openJob = jobs.find((j) => j.id === open && j.status === "pret");

  return (
    <div className={fr.cx("fr-container", "fr-container--fluid", "fr-px-2w", "fr-px-md-4w", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Correction de documents</h1>
      {openJob ? (
        <Workspace key={openJob.id} job={openJob} onClose={() => setOpen(null)} />
      ) : (
        <>
          <div className={fr.cx("fr-grid-row", "fr-grid-row--gutters")}>
            <div className={fr.cx("fr-col-12", "fr-col-md-8")}>
              <Dropzone onFiles={onFiles} maxMb={config?.limits.max_upload_mb ?? 50} accept={accept} />
              {uploading && <p aria-live="polite">Envoi en cours…</p>}
              {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
            </div>
            <div className={fr.cx("fr-col-12", "fr-col-md-4")}>
              <Select
                label="Profil de correction"
                hint="Appliqué aux prochains dépôts."
                nativeSelectProps={{ value: prefs.profile, onChange: (e) => setPrefs({ profile: e.target.value }) }}
              >
                {config?.profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </Select>
              <details>
                <summary className={fr.cx("fr-text--sm")}>Formats pris en charge sur cette instance</summary>
                <ul className={fr.cx("fr-text--sm")}>
                  {formats.map((f) => (
                    <li key={f.id}>
                      <strong>{f.label}</strong> ({f.extensions.join(", ")}) —{" "}
                      {f.annotations
                        ? "copie annotée (corrections surlignées et commentées)"
                        : f.reinjection
                          ? "correction réinjectée dans le fichier"
                          : "rapport et texte corrigé seulement"}
                      {f.limitations.length > 0 && (
                        <ul>
                          {f.limitations.map((l) => (
                            <li key={l}>{l}</li>
                          ))}
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            </div>
          </div>

          {jobs.length > 0 && (
            <section aria-labelledby="titre-liste" className="fr-mt-4w">
              <h2 className={fr.cx("fr-h5")} id="titre-liste">
                Documents déposés
              </h2>
              <ul className="job-list">
                {jobs.map((j, i) => (
                  <li key={j.id ?? `err${i}`} className="job-card">
                    <div className="job-card__main">
                      <p className={fr.cx("fr-text--bold", "fr-mb-1v")}>{j.filename}</p>
                      <p className={fr.cx("fr-text--sm", "fr-mb-1v")}>
                        {j.format_label ? `${j.format_label} · ` : ""}
                        <Badge
                          small
                          severity={j.status === "pret" ? "success" : j.status === "erreur" ? "error" : j.status === "annule" ? "warning" : "info"}
                        >
                          {STATUS_LABEL[j.status] ?? j.status}
                        </Badge>{" "}
                        {ACTIVE.has(j.status) && j.step}
                      </p>
                      {ACTIVE.has(j.status) && (
                        <progress max={1} value={j.progress} aria-label={`Avancement du traitement de ${j.filename}`}>
                          {Math.round(j.progress * 100)} %
                        </progress>
                      )}
                      {j.error && <p className={fr.cx("fr-error-text", "fr-mt-0")}>{j.error}</p>}
                      {j.status === "pret" && (
                        <p className={fr.cx("fr-text--sm", "fr-mb-0")}>
                          {Object.values(j.counts).reduce((a, b) => a + b, 0) === 0
                            ? "Aucun signalement."
                            : CATEGORY_ORDER.filter((c) => j.counts[c])
                                .map((c) => `${CATEGORIES[c].label} : ${j.counts[c]}`)
                                .join(" · ")}
                          {j.warnings.length > 0 && ` · ${plural(j.warnings.length, "avertissement", "avertissements")}`}
                        </p>
                      )}
                    </div>
                    <div className="job-card__actions">
                      {j.status === "pret" && (
                        <Button size="small" onClick={() => setOpen(j.id)}>
                          Ouvrir<span className="sr-only"> {j.filename}</span>
                        </Button>
                      )}
                      {j.status === "pret" && (
                        <Button
                          size="small"
                          priority="secondary"
                          onClick={() => reanalyzeJob(j, checkOptionsFromPrefs(getPrefs())).then(update).catch((e: Error) => setErr(e.message))}
                          title="Relancer l’analyse avec le profil et les paramètres actuels"
                        >
                          Réanalyser
                        </Button>
                      )}
                      {ACTIVE.has(j.status) && (
                        <Button size="small" priority="secondary" onClick={() => cancelJob(j).then(update).catch(() => {})}>
                          Annuler<span className="sr-only"> le traitement de {j.filename}</span>
                        </Button>
                      )}
                      <Button size="small" priority="tertiary" iconId="fr-icon-delete-line" onClick={() => void remove(j)}>
                        Supprimer<span className="sr-only"> {j.filename}</span>
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
