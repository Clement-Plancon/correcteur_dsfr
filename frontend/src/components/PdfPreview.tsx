/*
 * Aperçu de mise en page d'un document (PDF.js, Apache-2.0, servi localement).
 *
 * Le PDF (original ou rendu LibreOffice d'un document bureautique) est dessiné page par page ;
 * les signalements sont superposés à l'emplacement de leurs caractères, à partir des zones
 * calculées par l'API ([début, fin, page, x0, y0, x1, y1], positions UTF-16, points PDF).
 * Chaque signalement est un bouton : il est atteignable au clavier et sélectionne la suggestion.
 * Aucune ressource distante ; les scripts contenus dans les PDF ne sont jamais exécutés.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { CATEGORIES } from "../lib/categories";
import type { Suggestion } from "../types";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

import { type ZoneMap, rectsFor } from "../lib/zones";

export type { ZoneMap };

const BASE = `${import.meta.env.BASE_URL}pdfjs/`;

interface Mark {
  id: string;
  label: string;
  className: string;
  rects: { page: number; r: [number, number, number, number] }[];
}

function PageView({
  doc,
  index,
  scale,
  marks,
  selected,
  onSelect,
}: {
  doc: PDFDocumentProxy;
  index: number;
  scale: number;
  marks: Mark[];
  selected: string | null;
  onSelect(id: string): void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState<PDFPageProxy | null>(null);
  const [visible, setVisible] = useState(index < 2);

  useEffect(() => {
    let alive = true;
    doc.getPage(index + 1).then((p) => alive && setPage(p));
    return () => {
      alive = false;
    };
  }, [doc, index]);

  // Rendu paresseux : une page n'est dessinée qu'à l'approche de la zone visible.
  useEffect(() => {
    const el = box.current;
    if (!el || visible) return;
    const obs = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setVisible(true), { rootMargin: "600px" });
    obs.observe(el);
    return () => obs.disconnect();
  }, [visible]);

  const viewport = useMemo(() => page?.getViewport({ scale }), [page, scale]);

  useEffect(() => {
    if (!page || !viewport || !visible || !canvas.current) return;
    const ratio = window.devicePixelRatio || 1;
    const c = canvas.current;
    c.width = Math.floor(viewport.width * ratio);
    c.height = Math.floor(viewport.height * ratio);
    const task = page.render({
      canvas: c,
      canvasContext: c.getContext("2d")!,
      viewport,
      transform: ratio !== 1 ? [ratio, 0, 0, ratio, 0, 0] : undefined,
    });
    task.promise.catch(() => undefined);
    return () => task.cancel();
  }, [page, viewport, visible]);

  const placed = useMemo(() => {
    if (!viewport) return [];
    return marks.flatMap((m) =>
      m.rects
        .filter((x) => x.page === index)
        .map((x, k) => {
          const [ax, ay] = viewport.convertToViewportPoint(x.r[0], x.r[1]);
          const [bx, by] = viewport.convertToViewportPoint(x.r[2], x.r[3]);
          return { m, k, left: Math.min(ax, bx), top: Math.min(ay, by), width: Math.abs(bx - ax), height: Math.abs(by - ay) };
        }),
    );
  }, [marks, viewport, index]);

  return (
    <div
      ref={box}
      className="pdf-page"
      style={viewport ? { width: viewport.width, height: viewport.height } : { minHeight: 200 }}
      data-page={index + 1}
    >
      <canvas ref={canvas} aria-hidden="true" style={viewport ? { width: viewport.width, height: viewport.height } : undefined} />
      {placed.map(({ m, k, left, top, width, height }) =>
        k === 0 ? (
          <button
            key={`${m.id}-${k}`}
            type="button"
            className={`pdf-mark ${m.className} ${m.id === selected ? "is-selected" : ""}`}
            style={{ left, top, width: Math.max(width, 4), height }}
            aria-label={m.label}
            data-suggestion={m.id}
            onClick={() => onSelect(m.id)}
          />
        ) : (
          <span
            key={`${m.id}-${k}`}
            aria-hidden="true"
            className={`pdf-mark ${m.className} ${m.id === selected ? "is-selected" : ""}`}
            style={{ left, top, width: Math.max(width, 4), height }}
            onClick={() => onSelect(m.id)}
          />
        ),
      )}
      <span className="pdf-page__num" aria-hidden="true">
        {index + 1}
      </span>
    </div>
  );
}

export default function PdfPreview({
  url,
  token,
  zones,
  suggestions,
  decided,
  selected,
  zoom,
  onSelect,
  onState,
}: {
  url: string;
  token: string;
  zones: ZoneMap;
  /** Signalements à afficher, par segment. */
  suggestions: Record<string, Suggestion[]>;
  decided: Set<string>;
  selected: string | null;
  zoom: number;
  onSelect(id: string): void;
  onState?(s: { pages: number; error?: string }): void;
}) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fit, setFit] = useState<number | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  // Largeur disponible : à 100 %, la page occupe toute la largeur de l'aperçu.
  useEffect(() => {
    const el = host.current?.parentElement;
    if (!el) return;
    const obs = new ResizeObserver(() => setWidth(el.clientWidth));
    obs.observe(el);
    setWidth(el.clientWidth);
    return () => obs.disconnect();
  }, [doc]);
  useEffect(() => {
    if (!doc || !width) return;
    doc.getPage(1).then((p) => {
      const w = p.getViewport({ scale: 1 }).width;
      setFit(Math.max(0.3, (width - 40) / w));
    });
  }, [doc, width]);

  useEffect(() => {
    setDoc(null);
    setError(null);
    const task = pdfjs.getDocument({
      url,
      httpHeaders: { "X-Document-Token": token },
      withCredentials: false,
      enableXfa: false,
      cMapUrl: `${BASE}cmaps/`,
      cMapPacked: true,
      standardFontDataUrl: `${BASE}standard_fonts/`,
      wasmUrl: `${BASE}wasm/`,
      iccUrl: `${BASE}iccs/`,
    });
    task.promise.then(
      (d) => {
        setDoc(d);
        onState?.({ pages: d.numPages });
      },
      (e: Error) => {
        const msg = e?.name === "PasswordException" ? "PDF protégé par mot de passe." : "L’aperçu n’a pas pu être affiché.";
        setError(msg);
        onState?.({ pages: 0, error: msg });
      },
    );
    return () => {
      task.destroy();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, token]);

  const marks = useMemo(() => {
    const out: Mark[] = [];
    for (const [sid, list] of Object.entries(suggestions)) {
      const z = zones[sid];
      if (!z) continue;
      for (const s of list) {
        const rects = rectsFor(z, s.start_utf16, s.end_utf16);
        if (!rects.length) continue;
        const d = decided.has(s.id);
        out.push({
          id: s.id,
          rects,
          label: `${s.original || "insertion"} — ${CATEGORIES[s.category].label} : ${s.message}${d ? " (correction retenue)" : ""}`,
          className: `pdf-mark-${s.category} ${s.kind === "suggestion" ? "is-optional" : ""} ${d ? "is-decided" : ""}`,
        });
      }
    }
    return out;
  }, [zones, suggestions, decided]);

  // La suggestion sélectionnée (liste ou navigation) est amenée dans la zone visible.
  useEffect(() => {
    if (!selected || !host.current) return;
    const m = marks.find((x) => x.id === selected);
    if (!m) return;
    const pageEl = host.current.querySelector<HTMLElement>(`.pdf-page[data-page="${m.rects[0].page + 1}"]`);
    if (!pageEl) return;
    const target = () => host.current?.querySelector<HTMLElement>(`[data-suggestion="${CSS.escape(selected)}"]`);
    const t = target();
    if (t) t.scrollIntoView({ block: "center", behavior: "smooth" });
    else {
      pageEl.scrollIntoView({ block: "start" });
      requestAnimationFrame(() => target()?.scrollIntoView({ block: "center" }));
    }
  }, [selected, marks]);

  if (error) return <p className="fr-error-text">{error}</p>;
  if (!doc) return <p ref={host}>Chargement de l’aperçu…</p>;
  const scale = (zoom / 100) * (fit ?? 1.25);
  return (
    <div ref={host} className="pdf-pages">
      {Array.from({ length: doc.numPages }, (_, i) => (
        <PageView key={i} doc={doc} index={i} scale={scale} marks={marks} selected={selected} onSelect={onSelect} />
      ))}
    </div>
  );
}
