/**
 * Suggestions affichées dans l'éditeur CodeMirror.
 *
 * Les positions de CodeMirror sont des unités UTF-16 (indices de chaînes JavaScript) :
 * on utilise donc `start_utf16`/`end_utf16` renvoyés par l'API, décalés du début du bloc analysé.
 * À chaque modification du texte, les positions sont recalculées (mapPos) et toute suggestion
 * dont le passage a été modifié est retirée : elle ne correspond plus au texte.
 */
import { type EditorState, type Extension, RangeSetBuilder, StateEffect, StateField } from "@codemirror/state";
import {
  Decoration,
  type DecorationSet,
  EditorView,
  type KeyBinding,
  showTooltip,
  type Tooltip,
  WidgetType,
} from "@codemirror/view";
import type { Category, Suggestion } from "../types";
import { CATEGORIES } from "../lib/categories";

export interface Live extends Suggestion {
  /** Identifiant unique dans l'éditeur. */
  key: string;
  from: number;
  to: number;
}

export interface SuggState {
  items: Live[];
  selected: string | null;
  hidden: ReadonlySet<Category>;
  /** Incrémenté à chaque changement, pour la synchronisation avec React. */
  version: number;
}

export const setAll = StateEffect.define<Live[]>();
/** Remplace les suggestions contenues dans des plages (analyse partielle). */
export const replaceInRanges = StateEffect.define<{ ranges: [number, number][]; items: Live[] }>();
export const removeKeys = StateEffect.define<string[]>();
export const select = StateEffect.define<string | null>();
export const setHidden = StateEffect.define<ReadonlySet<Category>>();
/** Nouvel ordre des propositions de certains signalements (clé → propositions), voir lib/rerank.ts. */
export const reorder = StateEffect.define<ReadonlyMap<string, string[]>>();

function sortItems(items: Live[]): Live[] {
  return items.sort((a, b) => a.from - b.from || a.to - b.to);
}

export function visibleItems(s: SuggState): Live[] {
  return s.hidden.size ? s.items.filter((i) => !s.hidden.has(i.category)) : s.items;
}

function itemAt(s: SuggState, pos: number): Live | undefined {
  let best: Live | undefined;
  for (const it of visibleItems(s)) {
    if (it.from > pos) break;
    const inside = it.from === it.to ? pos === it.from : it.from <= pos && pos <= it.to;
    if (inside && (!best || it.to - it.from < best.to - best.from)) best = it;
  }
  return best;
}

export const suggField = StateField.define<SuggState>({
  create: () => ({ items: [], selected: null, hidden: new Set(), version: 0 }),
  update(value, tr) {
    let { items, selected, hidden } = value;
    let changed = false;
    if (tr.docChanged) {
      const next: Live[] = [];
      for (const it of items) {
        // Une suggestion dont le passage est touché par la modification est retirée.
        if (tr.changes.touchesRange(it.from, it.to)) continue;
        const from = tr.changes.mapPos(it.from, 1);
        const to = tr.changes.mapPos(it.to, -1);
        next.push(from === it.from && to === it.to ? it : { ...it, from, to });
      }
      items = next;
      changed = true;
    }
    let explicitSelect = false;
    for (const e of tr.effects) {
      if (e.is(setAll)) {
        items = sortItems([...e.value]);
        changed = true;
      } else if (e.is(replaceInRanges)) {
        const { ranges } = e.value;
        const keep = items.filter((it) => !ranges.some(([a, b]) => it.from >= a && it.to <= b));
        const prev = selected ? items.find((i) => i.key === selected) : undefined;
        items = sortItems([...keep, ...e.value.items]);
        // La sélection survit à une nouvelle analyse si le même signalement est renvoyé.
        if (prev && !items.some((i) => i.key === prev.key)) {
          const same = items.find((i) => i.from === prev.from && i.to === prev.to && i.rule_id === prev.rule_id);
          selected = same ? same.key : selected;
        }
        changed = true;
      } else if (e.is(removeKeys)) {
        const drop = new Set(e.value);
        items = items.filter((it) => !drop.has(it.key));
        changed = true;
      } else if (e.is(select)) {
        selected = e.value;
        explicitSelect = true;
        changed = true;
      } else if (e.is(reorder)) {
        items = items.map((it) => {
          const r = e.value.get(it.key);
          return r ? { ...it, replacements: r } : it;
        });
        changed = true;
      } else if (e.is(setHidden)) {
        hidden = e.value;
        changed = true;
      }
    }
    if (!explicitSelect && (tr.selection || tr.docChanged)) {
      const head = tr.state.selection.main;
      const at = head.empty ? itemAt({ items, selected, hidden, version: 0 }, head.head) : undefined;
      const sel = at ? at.key : null;
      if (sel !== selected) {
        selected = sel;
        changed = true;
      }
    }
    if (selected && !items.some((i) => i.key === selected)) {
      selected = null;
      changed = true;
    }
    return changed ? { items, selected, hidden, version: value.version + 1 } : value;
  },
});

class InsertionMarker extends WidgetType {
  constructor(readonly cls: string) {
    super();
  }
  eq(other: InsertionMarker) {
    return other.cls === this.cls;
  }
  toDOM() {
    const span = document.createElement("span");
    span.className = `cm-sugg-insert ${this.cls}`;
    span.setAttribute("aria-hidden", "true");
    return span;
  }
}

function buildDecorations(s: SuggState): DecorationSet {
  const builder = new RangeSetBuilder<Decoration>();
  const ranges: { from: number; to: number; deco: Decoration }[] = [];
  for (const it of visibleItems(s)) {
    const cls =
      `cm-sugg cm-sugg-${it.category}` +
      (it.kind === "suggestion" ? " cm-sugg-optional" : "") +
      (it.key === s.selected ? " cm-sugg-selected" : "");
    if (it.from === it.to) {
      ranges.push({ from: it.from, to: it.from, deco: Decoration.widget({ widget: new InsertionMarker(cls), side: 1 }) });
    } else {
      ranges.push({
        from: it.from,
        to: it.to,
        deco: Decoration.mark({ class: cls, attributes: { "data-sugg": it.key } }),
      });
    }
  }
  ranges.sort((a, b) => a.from - b.from || a.to - b.to);
  for (const r of ranges) builder.add(r.from, r.to, r.deco);
  return builder.finish();
}

const decorations = EditorView.decorations.compute([suggField], (state) => buildDecorations(state.field(suggField)));

export interface SuggestionHandlers {
  apply(item: Live, replacement: string): void;
  ignore(item: Live): void;
  details(item: Live): void;
}

export function selectedItem(state: EditorState): Live | undefined {
  const s = state.field(suggField);
  return s.selected ? s.items.find((i) => i.key === s.selected) : undefined;
}

function tooltipFor(handlers: { current: SuggestionHandlers }) {
  return showTooltip.compute([suggField], (state): Tooltip | null => {
    const it = selectedItem(state);
    if (!it) return null;
    return {
      pos: it.from,
      above: false,
      strictSide: false,
      arrow: false,
      create: () => {
        const dom = document.createElement("div");
        dom.className = "cm-sugg-tooltip";
        const head = document.createElement("p");
        head.className = "cm-sugg-tooltip__head";
        head.textContent = `${CATEGORIES[it.category]?.label ?? it.category} · ${
          it.kind === "erreur" ? "erreur" : "suggestion facultative"
        }`;
        const msg = document.createElement("p");
        msg.className = "cm-sugg-tooltip__msg";
        msg.textContent = it.message;
        dom.append(head, msg);
        const btns = document.createElement("div");
        btns.className = "cm-sugg-tooltip__actions";
        const mk = (label: string, cls: string, fn: () => void, title?: string) => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = cls;
          b.textContent = label;
          if (title) b.title = title;
          // Le focus reste dans l'éditeur.
          b.addEventListener("mousedown", (e) => e.preventDefault());
          b.addEventListener("click", fn);
          btns.append(b);
        };
        it.replacements.slice(0, 5).forEach((r, i) =>
          mk(
            r === "" ? "(supprimer)" : visibleSpaces(r),
            "fr-btn fr-btn--sm cm-sugg-repl",
            () => handlers.current.apply(it, r),
            `Remplacer par « ${r} » (Alt+${i + 1})`,
          ),
        );
        mk("Ignorer", "fr-btn fr-btn--sm fr-btn--tertiary", () => handlers.current.ignore(it));
        mk("Détails", "fr-btn fr-btn--sm fr-btn--tertiary-no-outline", () => handlers.current.details(it));
        dom.append(btns);
        return { dom };
      },
    };
  });
}

/** Rend visibles les espaces insécables dans un libellé de bouton. */
export function visibleSpaces(s: string): string {
  return s.replace(/[\u00a0\u202f]/g, "⍽").replace(/^ +| +$/g, (m) => "␣".repeat(m.length));
}

export function moveSelection(view: EditorView, dir: 1 | -1): boolean {
  const s = view.state.field(suggField);
  const list = visibleItems(s);
  if (!list.length) return false;
  const head = view.state.selection.main.head;
  let target: Live | undefined;
  if (dir === 1) target = list.find((i) => i.from > head || (i.from === head && i.key !== s.selected)) ?? list[0];
  else target = [...list].reverse().find((i) => i.from < head) ?? list[list.length - 1];
  focusItem(view, target);
  return true;
}

export function focusItem(view: EditorView, it: Live) {
  view.dispatch({
    selection: { anchor: it.from },
    effects: [select.of(it.key), EditorView.scrollIntoView(it.from, { y: "center" })],
  });
}

export function suggestionKeymap(handlers: { current: SuggestionHandlers }): KeyBinding[] {
  const keys: KeyBinding[] = [
    { key: "F8", run: (v) => moveSelection(v, 1), shift: (v) => moveSelection(v, -1) },
    { key: "Alt-ArrowDown", run: (v) => moveSelection(v, 1) },
    { key: "Alt-ArrowUp", run: (v) => moveSelection(v, -1) },
    {
      key: "Escape",
      run: (v) => {
        if (!v.state.field(suggField).selected) return false;
        v.dispatch({ effects: select.of(null) });
        return true;
      },
    },
  ];
  for (let n = 1; n <= 5; n++) {
    keys.push({
      key: `Alt-${n}`,
      run: (v) => {
        const it = selectedItem(v.state);
        if (!it || it.replacements.length < n) return false;
        handlers.current.apply(it, it.replacements[n - 1]);
        return true;
      },
    });
  }
  return keys;
}

export function suggestionsExtension(handlers: { current: SuggestionHandlers }): Extension {
  return [suggField, decorations, tooltipFor(handlers)];
}
