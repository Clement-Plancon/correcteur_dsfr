import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { RadioButtons } from "@codegouvfr/react-dsfr/RadioButtons";
import type { EditorView } from "@codemirror/view";
import { useRef, useState } from "react";
import { relecture, type RelectureMode } from "../api";
import { visibleSpaces } from "../editor/suggestions";

interface Item {
  id: number;
  start: number;
  end: number;
  original: string;
  replacement: string;
}

/** Retrouve le passage d'une proposition dans le texte actuel (il a pu changer depuis la relecture). */
function locate(doc: string, it: Item): number | null {
  if (doc.slice(it.start, it.end) === it.original) return it.start;
  let best: number | null = null;
  for (let i = doc.indexOf(it.original, Math.max(0, it.start - 200)); i >= 0 && i <= it.start + 200; i = doc.indexOf(it.original, i + 1)) {
    if (best === null || Math.abs(i - it.start) < Math.abs(best - it.start)) best = i;
    if (!it.original) break;
  }
  return best;
}

/**
 * Relecture complémentaire par un modèle de langue local (facultative, ADR 0008).
 * Présentée à part des signalements des moteurs : chaque proposition est validée une à une.
 */
export function RelectureIA({
  view,
  maxChars,
  say,
  onResult,
}: {
  view: () => EditorView | null;
  maxChars: number;
  say(msg: string): void;
  /** Reçoit les propositions (positions dans le document) ; renvoie le nombre de signalements reclassés. */
  onResult?(mods: { start: number; end: number; replacement: string }[]): number;
}) {
  const [items, setItems] = useState<Item[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [mode, setMode] = useState<RelectureMode>("grammaire");
  const abort = useRef<AbortController | null>(null);

  const run = async () => {
    const v = view();
    if (!v) return;
    const sel = v.state.selection.main;
    const from = sel.empty ? 0 : sel.from;
    const text = sel.empty ? v.state.doc.toString() : v.state.sliceDoc(sel.from, sel.to);
    setError(null);
    if (!text.trim()) {
      setError("Saisissez un texte, ou sélectionnez le passage à relire.");
      return;
    }
    if (text.length > maxChars) {
      setError(
        `La relecture est limitée à ${maxChars.toLocaleString("fr-FR")} caractères : sélectionnez un passage plus court.`,
      );
      return;
    }
    abort.current = new AbortController();
    setBusy(true);
    setItems(null);
    say("Relecture en cours.");
    try {
      const res = await relecture(text, mode, abort.current.signal);
      const list = res.modifications.map((m, id) => ({ ...m, id, start: m.start + from, end: m.end + from }));
      setItems(list);
      const reranked = onResult?.(list) ?? 0;
      setNote(
        `${list.length === 0 ? "Aucune proposition" : list.length === 1 ? "1 proposition" : `${list.length} propositions`}` +
          ` en ${res.secondes.toLocaleString("fr-FR")} s` +
          (res.paragraphes_ignores ? ` ; ${res.paragraphes_ignores} paragraphe(s) écarté(s) : réponse trop éloignée du texte` : "") +
          (reranked
            ? ` ; ${reranked === 1 ? "1 signalement des moteurs" : `${reranked} signalements des moteurs`} : proposition retenue par le modèle placée en tête`
            : "") +
          ".",
      );
      say(list.length ? `Relecture terminée : ${list.length} proposition(s).` : "Relecture terminée : aucune proposition.");
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      setBusy(false);
      abort.current = null;
    }
  };

  const apply = (it: Item) => {
    const v = view();
    if (!v || !items) return;
    const pos = locate(v.state.doc.toString(), it);
    if (pos === null) {
      setError(`Le passage « ${it.original} » a changé depuis la relecture : proposition retirée.`);
      setItems(items.filter((x) => x.id !== it.id));
      return;
    }
    v.dispatch({ changes: { from: pos, to: pos + it.original.length, insert: it.replacement }, userEvent: "input.relecture" });
    const delta = it.replacement.length - it.original.length;
    setItems(items.filter((x) => x.id !== it.id).map((x) => (x.start >= pos + it.original.length ? { ...x, start: x.start + delta, end: x.end + delta } : x)));
    say(`Remplacé par « ${it.replacement} ».`);
  };

  const show = (it: Item) => {
    const v = view();
    if (!v) return;
    const pos = locate(v.state.doc.toString(), it);
    if (pos === null) return;
    v.dispatch({ selection: { anchor: pos, head: pos + it.original.length }, scrollIntoView: true });
    v.focus();
  };

  return (
    <section className="fr-mt-3w" aria-labelledby="titre-relecture-ia">
      <h2 className={fr.cx("fr-h6", "fr-mb-1w")} id="titre-relecture-ia">
        Relecture par modèle de langue (expérimental)
      </h2>
      <p className={fr.cx("fr-text--xs", "fr-mb-1w")}>
        Propositions complémentaires d’un modèle exécuté sur le serveur de l’organisation, sans service extérieur. Elles
        peuvent être fausses : vérifiez chacune avant de l’appliquer. Sans sélection, tout le texte est relu.
      </p>
      <RadioButtons
        legend="Type de relecture"
        small
        name="relecture-mode"
        disabled={busy}
        options={[
          {
            label: "Fautes",
            hintText: "orthographe, grammaire, accords",
            nativeInputProps: { checked: mode === "grammaire", onChange: () => setMode("grammaire") },
          },
          {
            label: "Style",
            hintText: "pléonasmes, anglicismes, tours critiqués",
            nativeInputProps: { checked: mode === "style", onChange: () => setMode("style") },
          },
        ]}
      />
      {busy ? (
        <Button size="small" priority="secondary" onClick={() => abort.current?.abort()}>
          Interrompre la relecture
        </Button>
      ) : (
        <Button size="small" priority="secondary" iconId="fr-icon-sparkling-2-line" onClick={() => void run()}>
          Relire le texte ou la sélection
        </Button>
      )}
      {busy && (
        <p className={fr.cx("fr-text--sm", "fr-mt-1w")} role="status">
          Relecture en cours (quelques secondes par phrase)…
        </p>
      )}
      {error && <Alert severity="warning" small className="fr-mt-1w" description={error} closable onClose={() => setError(null)} />}
      {items && (
        <>
          <p className={fr.cx("fr-text--sm", "fr-mt-1w", "fr-mb-1w")}>{note}</p>
          {items.length > 0 && (
            <ol className="sugg-list">
              {items.map((it) => (
                <li key={it.id} className="relecture-item">
                  <button type="button" className="sugg-item" onClick={() => show(it)} title="Afficher le passage dans le texte">
                    <span className="sugg-item__text">
                      <q>{visibleSpaces(it.original) || "∅"}</q> → {visibleSpaces(it.replacement) || "(supprimer)"}
                    </span>
                  </button>
                  <span className="relecture-item__actions">
                    <Button size="small" priority="primary" onClick={() => apply(it)} nativeButtonProps={{ "aria-label": `Appliquer : remplacer « ${it.original} » par « ${it.replacement} »` }}>
                      Appliquer
                    </Button>
                    <Button size="small" priority="tertiary" onClick={() => setItems(items.filter((x) => x.id !== it.id))} nativeButtonProps={{ "aria-label": `Ignorer la proposition sur « ${it.original} »` }}>
                      Ignorer
                    </Button>
                  </span>
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}
