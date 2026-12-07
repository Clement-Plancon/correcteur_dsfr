import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { ToggleSwitch } from "@codegouvfr/react-dsfr/ToggleSwitch";
import type { ViewUpdate } from "@codemirror/view";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CategoryFilters } from "../components/CategoryFilters";
import { CompareView } from "../components/CompareView";
import { EngineStatusAlert } from "../components/EngineStatusAlert";
import { RelectureIA } from "../components/RelectureIA";
import { StatsSummary, StatsTable } from "../components/StatsPanel";
import { SuggestionDetail } from "../components/SuggestionDetail";
import { CheckController } from "../editor/checker";
import { Editor, type EditorHandle } from "../editor/Editor";
import {
  focusItem,
  type Live,
  removeKeys,
  reorder,
  type SuggState,
  setHidden,
  suggField,
  type SuggestionHandlers,
  visibleItems,
  visibleSpaces,
} from "../editor/suggestions";
import { CATEGORIES, CATEGORY_ORDER, plural } from "../lib/categories";
import { useConfig } from "../lib/config";
import { downloadText } from "../lib/download";
import { rerank } from "../lib/rerank";
import { addPersonalWord, checkOptionsFromPrefs, getPrefs, setPrefs, usePrefs } from "../lib/prefs";
import type { Category, EngineStatus } from "../types";

const EMPTY: SuggState = { items: [], selected: null, hidden: new Set(), version: 0 };
const LIST_LIMIT = 300;

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Contexte non sécurisé (HTTP) : repli sur la sélection d'une zone de texte temporaire.
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

export function TextPage() {
  const prefs = usePrefs();
  const { config } = useConfig();
  const editor = useRef<EditorHandle>(null);
  const [sugg, setSugg] = useState<SuggState>(EMPTY);
  const [text, setText] = useState("");
  const [baseline, setBaseline] = useState("");
  const [status, setStatus] = useState<"idle" | "checking" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [engines, setEngines] = useState<EngineStatus[]>([]);
  const [degraded, setDegraded] = useState(false);
  const [lastDuration, setLastDuration] = useState<number | null>(null);
  const [announce, setAnnounce] = useState("");
  const [mode, setMode] = useState<"edition" | "comparaison" | "statistiques">("edition");
  const [showAll, setShowAll] = useState(false);
  const sessionIgnored = useRef<string[]>([]);
  const textTimer = useRef<number | undefined>(undefined);
  const fileInput = useRef<HTMLInputElement>(null);
  const configRef = useRef(config);
  configRef.current = config;

  const say = (msg: string) => {
    // Réinitialisation pour que les lecteurs d'écran annoncent deux messages identiques successifs.
    setAnnounce("");
    window.setTimeout(() => setAnnounce(msg), 30);
  };

  const controller = useMemo(
    () =>
      new CheckController({
        options: () => checkOptionsFromPrefs(getPrefs(), sessionIgnored.current),
        maxChars: () => configRef.current?.limits.max_text_chars ?? 500_000,
        onStart: () => {
          setStatus("checking");
        },
        onResult: (r) => {
          setStatus("idle");
          setError(null);
          setEngines(r.engines);
          setDegraded(r.degraded);
          setLastDuration(r.duration_ms);
        },
        onError: (m) => {
          setStatus("error");
          setError(m);
        },
        onIdle: () => setStatus("idle"),
      }),
    [],
  );

  const view = () => editor.current?.view ?? null;

  const handlers = useRef<SuggestionHandlers>({ apply() {}, ignore() {}, details() {} });
  handlers.current = {
    apply: (it, r) => {
      const v = view();
      if (!v) return;
      v.dispatch({ changes: { from: it.from, to: it.to, insert: r }, userEvent: "input.correction" });
      say(`« ${it.original} » remplacé par « ${r} ».`);
    },
    ignore: (it) => ignoreOccurrence(it),
    details: () => {
      document.getElementById("detail-suggestion")?.focus();
    },
  };

  const removeWhere = (pred: (i: Live) => boolean) => {
    const v = view();
    if (!v) return 0;
    const keys = v.state.field(suggField).items.filter(pred).map((i) => i.key);
    if (keys.length) v.dispatch({ effects: removeKeys.of(keys) });
    return keys.length;
  };

  const ignoreOccurrence = (it: Live) => {
    sessionIgnored.current.push(it.ignore_key);
    removeWhere((i) => i.key === it.key);
    say("Signalement ignoré pour ce texte.");
    editor.current?.focus();
  };

  const ignoreRule = (it: Live) => {
    const ids = it.sources.map((s) => `${s.engine}:${s.rule_id}`);
    setPrefs((p) => ({
      ignoredRules: [
        ...p.ignoredRules,
        ...ids.filter((id) => !p.ignoredRules.some((r) => r.id === id)).map((id) => ({ id, label: it.message })),
      ],
    }));
    const n = removeWhere((i) => i.sources.some((s) => ids.includes(`${s.engine}:${s.rule_id}`)));
    say(`Règle ignorée (${plural(n, "signalement retiré", "signalements retirés")}). Réactivable dans les paramètres.`);
  };

  const ignoreWord = (it: Live) => {
    const w = it.original;
    setPrefs((p) => (p.ignoredWords.includes(w) ? {} : { ignoredWords: [...p.ignoredWords, w] }));
    removeWhere((i) => i.original === w && i.category === "orthographe");
    say(`« ${w} » sera ignoré.`);
  };

  const addWord = (it: Live) => {
    addPersonalWord(it.original);
    removeWhere((i) => i.original === it.original && i.category === "orthographe");
    say(`« ${it.original} » ajouté à votre dictionnaire personnel.`);
  };

  const applyAllUnambiguous = (cat: Category) => {
    const v = view();
    if (!v) return;
    const items = visibleItems(v.state.field(suggField))
      .filter((i) => i.category === cat && i.unambiguous && i.replacements.length > 0)
      .sort((a, b) => a.from - b.from);
    const changes: { from: number; to: number; insert: string }[] = [];
    let lastEnd = -1;
    for (const i of items) {
      if (i.from < lastEnd || (i.from === i.to && i.from === lastEnd)) continue;
      changes.push({ from: i.from, to: i.to, insert: i.replacements[0] });
      lastEnd = i.to;
    }
    if (!changes.length) return;
    // Une seule transaction : une seule action « Annuler » rétablit l'ensemble.
    v.dispatch({ changes, userEvent: "input.correction" });
    say(`${plural(changes.length, "correction appliquée", "corrections appliquées")} en ${CATEGORIES[cat].label.toLowerCase()}.`);
  };

  const onUpdate = useCallback(
    (u: ViewUpdate) => {
      controller.onUpdate(u);
      const f = u.state.field(suggField);
      if (f !== u.startState.field(suggField)) setSugg(f);
      if (u.docChanged) {
        const wasEmpty = u.startState.doc.length === 0;
        const pasted = u.transactions.some((tr) => tr.isUserEvent("input.paste") || tr.isUserEvent("input.drop"));
        if (wasEmpty && (pasted || u.transactions.some((tr) => tr.isUserEvent("load")))) {
          setBaseline(u.state.doc.toString());
        }
        window.clearTimeout(textTimer.current);
        textTimer.current = window.setTimeout(() => setText(u.state.doc.toString()), 250);
        if (getPrefs().autoCheck) controller.schedule(getPrefs().debounceMs);
      }
    },
    [controller],
  );

  useEffect(() => {
    const v = view();
    if (v) controller.attach(v);
    return () => controller.detach();
  }, [controller]);

  // Toute modification des options d'analyse relance une analyse complète.
  const optionsKey = JSON.stringify(checkOptionsFromPrefs(prefs));
  const firstRun = useRef(true);
  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false;
      return;
    }
    controller.invalidate();
    if (view()?.state.doc.length) void controller.run(true);
  }, [optionsKey, controller]);

  // Avertissement avant de quitter la page avec un texte non vide (rien n'est conservé).
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => {
      if (view()?.state.doc.length) e.preventDefault();
    };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, []);

  const toggleHidden = (c: Category) => {
    const v = view();
    if (!v) return;
    const h = new Set(v.state.field(suggField).hidden);
    if (h.has(c)) h.delete(c);
    else h.add(c);
    v.dispatch({ effects: setHidden.of(h) });
  };

  const loadText = (t: string) => {
    const v = view();
    if (!v) return;
    sessionIgnored.current = [];
    controller.invalidate();
    v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: t }, userEvent: "load" });
    setBaseline(t);
    setText(t);
    void controller.run(true);
  };

  const onFile = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) {
      setError("Ce fichier est trop volumineux pour l’éditeur : utilisez l’onglet Documents.");
      return;
    }
    const buf = await f.arrayBuffer();
    let t: string;
    try {
      t = new TextDecoder("utf-8", { fatal: true }).decode(buf);
    } catch {
      t = new TextDecoder("windows-1252").decode(buf);
    }
    loadText(t.replace(/^﻿/, "").replace(/\r\n?/g, "\n"));
  };

  const current = () => view()?.state.doc.toString() ?? "";
  const visible = visibleItems(sugg);
  const selected = sugg.selected ? sugg.items.find((i) => i.key === sugg.selected) : undefined;
  const counts = useMemo(() => {
    const c: Partial<Record<Category, number>> = {};
    for (const i of sugg.items) c[i.category] = (c[i.category] ?? 0) + 1;
    return c;
  }, [sugg.items]);
  const unambiguous = useMemo(() => {
    const c: Partial<Record<Category, number>> = {};
    for (const i of visible) if (i.unambiguous && i.replacements.length) c[i.category] = (c[i.category] ?? 0) + 1;
    return c;
  }, [visible]);
  const errors = visible.filter((i) => i.kind === "erreur").length;
  const optional = visible.length - errors;
  const profiles = config?.profiles ?? [];

  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3", "fr-mb-2w")}>Correction de texte</h1>
      <div className="sr-only" aria-live="polite" role="status">
        {announce}
      </div>

      <div className="toolbar" role="toolbar" aria-label="Actions sur le texte">
        <Select
          label="Profil de correction"
          className="toolbar__profile"
          nativeSelectProps={{
            value: prefs.profile,
            onChange: (e) => setPrefs({ profile: e.target.value }),
          }}
        >
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </Select>
        <div className="toolbar__buttons">
          <Button
            iconId="fr-icon-check-line"
            onClick={() => {
              controller.invalidate();
              void controller.run(true);
            }}
            disabled={status === "checking"}
          >
            {status === "checking" ? "Analyse…" : "Vérifier"}
          </Button>
          <Button priority="secondary" iconId="ri-arrow-go-back-line" onClick={() => editor.current?.undo()} title="Annuler (Ctrl+Z)">
            Annuler
          </Button>
          <Button priority="secondary" iconId="ri-arrow-go-forward-line" onClick={() => editor.current?.redo()} title="Rétablir (Ctrl+Y ou Ctrl+Maj+Z)">
            Rétablir
          </Button>
          <Button priority="tertiary" iconId="fr-icon-search-line" onClick={() => editor.current?.search()} title="Rechercher et remplacer (Ctrl+F)">
            Rechercher
          </Button>
          <Button
            priority="tertiary"
            iconId="fr-icon-clipboard-line"
            onClick={async () => say((await copyToClipboard(current())) ? "Texte copié." : "La copie a échoué.")}
          >
            Copier
          </Button>
          <Button priority="tertiary" iconId="fr-icon-download-line" onClick={() => downloadText(current(), "texte-corrige.txt")}>
            Télécharger
          </Button>
          <Button priority="tertiary" iconId="fr-icon-upload-line" onClick={() => fileInput.current?.click()}>
            Ouvrir un fichier texte
          </Button>
          <input
            ref={fileInput}
            type="file"
            accept=".txt,.md,.markdown,text/plain,text/markdown"
            hidden
            onChange={(e) => {
              void onFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <Button
            priority="tertiary"
            iconId="fr-icon-delete-line"
            onClick={() => {
              if (!current() || window.confirm("Effacer tout le texte ? Il n’est conservé nulle part.")) loadText("");
            }}
          >
            Effacer
          </Button>
        </div>
      </div>

      <div className="mode-tabs" role="group" aria-label="Affichage">
        {(
          [
            ["edition", "Édition"],
            ["comparaison", "Comparer avec la référence"],
            ["statistiques", "Statistiques"],
          ] as const
        ).map(([m, label]) => (
          <Button key={m} size="small" priority={mode === m ? "primary" : "tertiary"} aria-pressed={mode === m} onClick={() => setMode(m)}>
            {label}
          </Button>
        ))}
        <ToggleSwitch
          className="toggle-inline"
          label="Analyse automatique"
          inputTitle="Analyse automatique pendant la saisie"
          checked={prefs.autoCheck}
          onChange={(v) => setPrefs({ autoCheck: v })}
          showCheckedHint={false}
        />
      </div>

      {error && (
        <Alert severity="error" small className="fr-mb-2w" description={error} closable onClose={() => setError(null)} />
      )}
      <EngineStatusAlert engines={engines} degraded={degraded} />

      <div className={fr.cx("fr-grid-row", "fr-grid-row--gutters")}>
        <div className={fr.cx("fr-col-12", "fr-col-lg-8")}>
          <div hidden={mode !== "edition"}>
            <p id="aide-editeur" className="sr-only">
              Les passages signalés sont soulignés. F8 : signalement suivant ; Maj+F8 : précédent ; Alt+1 à Alt+5 :
              appliquer la proposition correspondante ; Échap : fermer la bulle.
            </p>
            <Editor
              ref={editor}
              initialText=""
              spellcheck={prefs.browserSpellcheck}
              fontSize={prefs.fontSize}
              handlers={handlers}
              onUpdate={onUpdate}
              label="Texte à corriger"
              describedBy="aide-editeur"
            />
            <div className="editor-footer">
              <StatsSummary text={text} />
              <p className={fr.cx("fr-text--sm", "fr-mb-0")} aria-live="polite">
                {status === "checking"
                  ? "Analyse en cours…"
                  : lastDuration !== null
                    ? `${plural(errors, "erreur", "erreurs")}, ${plural(optional, "suggestion", "suggestions")}`
                    : ""}
              </p>
            </div>
          </div>
          {mode === "comparaison" && (
            <>
              <CompareView before={baseline} after={current()} />
              <Button size="small" priority="secondary" className="fr-mt-2w" onClick={() => setBaseline(current())}>
                Prendre le texte actuel comme référence
              </Button>
            </>
          )}
          {mode === "statistiques" && <StatsTable text={current()} />}
        </div>

        <aside className={fr.cx("fr-col-12", "fr-col-lg-4")} aria-labelledby="titre-signalements">
          <div className="side-panel">
            <h2 className={fr.cx("fr-h5", "fr-mb-1w")} id="titre-signalements">
              Signalements
            </h2>
            {sugg.items.length === 0 ? (
              <p className={fr.cx("fr-text--sm")}>
                {status === "checking"
                  ? "Analyse en cours…"
                  : lastDuration === null
                    ? "Saisissez ou collez un texte : il est analysé automatiquement."
                    : "Aucun signalement."}
              </p>
            ) : (
              <>
                <CategoryFilters counts={counts} hidden={sugg.hidden} onToggle={toggleHidden} />
                {CATEGORY_ORDER.filter((c) => (unambiguous[c] ?? 0) > 1).map((c) => (
                  <Button
                    key={c}
                    size="small"
                    priority="secondary"
                    className="fr-mt-1w fr-mr-1w"
                    onClick={() => applyAllUnambiguous(c)}
                    title="Applique la première proposition des signalements sur lesquels les moteurs ne divergent pas"
                  >
                    Appliquer les {unambiguous[c]} corrections sûres en {CATEGORIES[c].label.toLowerCase()}
                  </Button>
                ))}
              </>
            )}

            {selected && (
              <section className="detail-card fr-mt-2w" aria-label="Signalement sélectionné">
                <SuggestionDetail
                  s={selected}
                  headingId="detail-suggestion"
                  actions={{
                    apply: (r) => handlers.current.apply(selected, r),
                    ignore: () => ignoreOccurrence(selected),
                    ignoreRule: () => ignoreRule(selected),
                    ignoreWord: () => ignoreWord(selected),
                    addToDictionary: () => addWord(selected),
                  }}
                />
              </section>
            )}

            {visible.length > 0 && (
              <>
                <h3 className={fr.cx("fr-text--md", "fr-mt-2w", "fr-mb-1w")}>Liste ({visible.length})</h3>
                <ol className="sugg-list">
                  {(showAll ? visible : visible.slice(0, LIST_LIMIT)).map((it) => (
                    <li key={it.key}>
                      <button
                        type="button"
                        className={`sugg-item ${it.key === sugg.selected ? "is-selected" : ""}`}
                        aria-current={it.key === sugg.selected ? "true" : undefined}
                        onClick={() => {
                          const v = view();
                          if (v) {
                            focusItem(v, it);
                            v.focus();
                          }
                        }}
                      >
                        <span className={`cat-dot cat-${it.category}`} aria-hidden="true" />
                        <span className="sugg-item__cat">
                          {CATEGORIES[it.category].label}
                          {it.kind === "suggestion" ? " (facultatif)" : ""}
                        </span>
                        <span className="sugg-item__text">
                          <q>{visibleSpaces(it.original) || "∅"}</q>
                          {it.replacements.length > 0 && <> → {visibleSpaces(it.replacements[0]) || "(supprimer)"}</>}
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
                {!showAll && visible.length > LIST_LIMIT && (
                  <Button size="small" priority="tertiary" onClick={() => setShowAll(true)}>
                    Afficher les {visible.length - LIST_LIMIT} autres signalements
                  </Button>
                )}
              </>
            )}
            {engines.length > 0 && (
              <p className={fr.cx("fr-text--xs", "fr-mt-2w", "fr-mb-0")}>
                Moteurs :{" "}
                {engines
                  .filter((e) => e.status !== "desactive")
                  .map((e) => `${e.label}${e.status === "ok" ? "" : " (indisponible)"}`)
                  .join(", ")}
                {lastDuration !== null && ` — dernière analyse en ${(lastDuration / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} s`}
              </p>
            )}
            {config?.features.relecture_ia && (
              <RelectureIA
                view={view}
                maxChars={config.limits.relecture_ia_max_chars ?? 3000}
                say={say}
                onResult={(mods) => {
                  const v = view();
                  if (!v) return 0;
                  const order = rerank(v.state.doc.toString(), v.state.field(suggField).items, mods);
                  if (order.size) v.dispatch({ effects: reorder.of(order) });
                  return order.size;
                }}
              />
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
