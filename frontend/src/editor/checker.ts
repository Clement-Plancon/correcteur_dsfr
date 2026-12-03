/**
 * Pilotage des analyses depuis l'éditeur : analyse complète ou partielle (paragraphes modifiés),
 * annulation des requêtes obsolètes et recalage des résultats sur le texte modifié entre-temps.
 */
import { ChangeSet } from "@codemirror/state";
import type { EditorView, ViewUpdate } from "@codemirror/view";
import { type CheckOptionsPayload, check } from "../api";
import type { CheckResponse } from "../types";
import { type Live, replaceInRanges } from "./suggestions";

export interface CheckCallbacks {
  options(): CheckOptionsPayload;
  maxChars(): number;
  onStart(): void;
  onResult(r: CheckResponse, partial: boolean): void;
  onError(message: string): void;
  onIdle(): void;
}

let keyCounter = 0;

/** Seuil en dessous duquel le texte entier est toujours réanalysé. */
const FULL_BELOW = 4000;

export class CheckController {
  private view: EditorView | null = null;
  private dirty: [number, number][] = [];
  private pending: { abort: AbortController; changes: ChangeSet } | null = null;
  private hasResult = false;
  private timer: number | undefined;

  constructor(private cb: CheckCallbacks) {}

  attach(view: EditorView) {
    this.view = view;
  }

  detach() {
    this.cancel();
    this.view = null;
  }

  /** À appeler pour chaque mise à jour de l'éditeur. */
  onUpdate(u: ViewUpdate) {
    if (!u.docChanged) return;
    this.dirty = this.dirty.map(([a, b]) => [u.changes.mapPos(a, -1), u.changes.mapPos(b, 1)] as [number, number]);
    u.changes.iterChangedRanges((_fa, _ta, fromB, toB) => {
      this.dirty.push([fromB, toB]);
    });
    if (this.pending) this.pending.changes = this.pending.changes.compose(u.changes);
  }

  schedule(delay: number) {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.run(false), delay);
  }

  cancel() {
    window.clearTimeout(this.timer);
    if (this.pending) {
      this.pending.abort.abort();
      this.pending = null;
    }
  }

  /** Oublie les résultats : la prochaine analyse portera sur tout le texte. */
  invalidate() {
    this.hasResult = false;
  }

  async run(full: boolean) {
    const view = this.view;
    if (!view) return;
    this.cancel();
    const doc = view.state.doc;
    const text = doc.toString();
    if (!text.trim()) {
      view.dispatch({ effects: replaceInRanges.of({ ranges: [[0, doc.length]], items: [] }) });
      this.dirty = [];
      this.hasResult = true;
      this.cb.onIdle();
      return;
    }
    const codePoints = [...text].length;
    if (codePoints > this.cb.maxChars()) {
      this.cb.onError(
        `Le texte compte ${codePoints.toLocaleString("fr-FR")} caractères : la limite de cette instance est de ` +
          `${this.cb.maxChars().toLocaleString("fr-FR")}. Utilisez l’onglet Documents pour les textes plus longs.`,
      );
      return;
    }
    // Blocs à analyser : paragraphes touchés depuis la dernière analyse.
    let blocks: [number, number][];
    let partial = false;
    if (full || !this.hasResult || doc.length <= FULL_BELOW) {
      blocks = [[0, doc.length]];
    } else {
      const expanded = this.dirty
        .map(([a, b]) => [doc.lineAt(Math.min(a, doc.length)).from, doc.lineAt(Math.min(b, doc.length)).to] as [number, number])
        .sort((x, y) => x[0] - y[0]);
      blocks = [];
      for (const r of expanded) {
        const last = blocks[blocks.length - 1];
        if (last && r[0] <= last[1] + 1) last[1] = Math.max(last[1], r[1]);
        else blocks.push([r[0], r[1]]);
      }
      if (!blocks.length) {
        this.cb.onIdle();
        return;
      }
      const covered = blocks.reduce((a, [x, y]) => a + (y - x), 0);
      if (covered > doc.length * 0.6) blocks = [[0, doc.length]];
      else partial = true;
    }
    this.dirty = [];
    // Texte envoyé : blocs séparés par un saut de ligne ; table de correspondance des décalages.
    const parts: { from: number; to: number; joined: number }[] = [];
    let joinedText = "";
    for (const [a, b] of blocks) {
      if (joinedText) joinedText += "\n";
      parts.push({ from: a, to: b, joined: joinedText.length });
      joinedText += doc.sliceString(a, b);
    }
    const abort = new AbortController();
    const pending = { abort, changes: ChangeSet.empty(doc.length) };
    this.pending = pending;
    this.cb.onStart();
    try {
      const resp = await check(joinedText, this.cb.options(), abort.signal);
      if (this.pending !== pending || !this.view) return;
      this.pending = null;
      const changes = pending.changes;
      const items: Live[] = [];
      for (const s of resp.suggestions) {
        const part = [...parts].reverse().find((p) => s.start_utf16 >= p.joined);
        if (!part) continue;
        const from0 = part.from + (s.start_utf16 - part.joined);
        const to0 = part.from + (s.end_utf16 - part.joined);
        if (to0 > part.to) continue; // à cheval sur deux blocs : impossible en pratique
        if (changes.touchesRange(from0, to0)) continue; // passage modifié pendant l'analyse
        items.push({ ...s, key: `s${++keyCounter}`, from: changes.mapPos(from0, 1), to: changes.mapPos(to0, -1) });
      }
      const ranges = parts.map((p) => [changes.mapPos(p.from, -1), changes.mapPos(p.to, 1)] as [number, number]);
      this.view.dispatch({ effects: replaceInRanges.of({ ranges, items }) });
      this.hasResult = true;
      this.cb.onResult(resp, partial);
    } catch (e) {
      if (abort.signal.aborted) return;
      if (this.pending === pending) this.pending = null;
      // Les blocs non analysés restent à analyser.
      this.dirty.push(...blocks);
      this.cb.onError(e instanceof Error ? e.message : "Erreur inattendue lors de l’analyse.");
    }
  }
}
