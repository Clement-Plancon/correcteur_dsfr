import { fr } from "@codegouvfr/react-dsfr";
import { Badge } from "@codegouvfr/react-dsfr/Badge";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { AGREEMENT_LABEL, CATEGORIES, ENGINE_LABEL, kindLabel } from "../lib/categories";
import { visibleSpaces } from "../editor/suggestions";
import type { Suggestion } from "../types";

export interface DetailActions {
  apply?(r: string): void;
  ignore?(): void;
  ignoreRule?(): void;
  ignoreWord?(): void;
  addToDictionary?(): void;
}

function sevSeverity(s: Suggestion): "error" | "warning" | "info" {
  return s.severity === "erreur" ? "error" : s.severity === "avertissement" ? "warning" : "info";
}

/** Fiche détaillée d'une suggestion : explication, propositions, provenance, actions. */
export function SuggestionDetail({
  s,
  actions,
  headingId,
  decided,
}: {
  s: Suggestion;
  actions: DetailActions;
  headingId?: string;
  decided?: string | null;
}) {
  const isSpelling = s.category === "orthographe" && /^Mot inconnu|^Sigle/.test(s.subcategory);
  return (
    <div className="sugg-detail">
      <h3 className={fr.cx("fr-h6", "fr-mb-1w")} id={headingId} tabIndex={-1}>
        <span className={`cat-dot cat-${s.category}`} aria-hidden="true" />
        {CATEGORIES[s.category]?.label ?? s.category} — {s.subcategory}
      </h3>
      <p className={fr.cx("fr-mb-1w")}>
        <Badge small severity={sevSeverity(s)} noIcon={false}>
          {kindLabel(s)}
        </Badge>{" "}
        <Badge small noIcon>
          {s.agreement === "unanime" ? "Accord des moteurs" : s.agreement === "divergent" ? "Divergence" : "Un moteur"}
        </Badge>
        {s.conflicts.length > 0 && (
          <>
            {" "}
            <Badge small severity="warning">
              Chevauchement
            </Badge>
          </>
        )}
      </p>
      <p className={fr.cx("fr-mb-1w")}>
        <span className="sr-only">Passage : </span>
        <q className="sugg-original">{visibleSpaces(s.original) || "(insertion)"}</q>
      </p>
      <p className={fr.cx("fr-mb-1w")}>{s.message}</p>
      {s.explanation && <p className={fr.cx("fr-text--sm", "fr-mb-2w")}>{s.explanation}</p>}
      {s.replacements.length > 0 && actions.apply ? (
        <div className={fr.cx("fr-mb-2w")}>
          <p className={fr.cx("fr-text--sm", "fr-mb-1v")} id={`${headingId}-repl`}>
            Propositions{s.replacements.length > 1 ? " (la plus probable en premier)" : ""} :
          </p>
          <ul className="repl-list" aria-labelledby={`${headingId}-repl`}>
            {s.replacements.slice(0, 8).map((r, i) => (
              <li key={r + i}>
                <Button
                  size="small"
                  priority={i === 0 ? "primary" : "secondary"}
                  onClick={() => actions.apply!(r)}
                  title={`Remplacer « ${s.original} » par « ${r} »`}
                  aria-pressed={decided === r ? true : undefined}
                >
                  {r === "" ? "(supprimer)" : visibleSpaces(r)}
                </Button>
              </li>
            ))}
          </ul>
        </div>
      ) : s.replacements.length === 0 ? (
        <p className={fr.cx("fr-text--sm", "fr-mb-2w")}>Aucune correction automatique : à reformuler manuellement.</p>
      ) : null}
      <ul className={fr.cx("fr-btns-group", "fr-btns-group--sm", "fr-btns-group--inline-md", "fr-btns-group--icon-left", "fr-mb-1w")}>
        {actions.ignore && (
          <li>
            <Button size="small" priority="tertiary" iconId="fr-icon-close-line" onClick={actions.ignore}>
              Ignorer cette occurrence
            </Button>
          </li>
        )}
        {actions.ignoreRule && (
          <li>
            <Button size="small" priority="tertiary" iconId="fr-icon-eye-off-line" onClick={actions.ignoreRule}>
              Ignorer cette règle
            </Button>
          </li>
        )}
        {isSpelling && actions.addToDictionary && (
          <li>
            <Button size="small" priority="tertiary" iconId="fr-icon-book-2-line" onClick={actions.addToDictionary}>
              Ajouter au dictionnaire personnel
            </Button>
          </li>
        )}
        {isSpelling && actions.ignoreWord && (
          <li>
            <Button size="small" priority="tertiary" iconId="fr-icon-eye-off-line" onClick={actions.ignoreWord}>
              Ignorer ce mot
            </Button>
          </li>
        )}
      </ul>
      <details className="sugg-sources">
        <summary className={fr.cx("fr-text--sm")}>Provenance : {AGREEMENT_LABEL[s.agreement].toLowerCase()}</summary>
        <ul className={fr.cx("fr-text--xs", "fr-mt-1w")}>
          {s.sources.map((src) => (
            <li key={src.engine + src.rule_id}>
              <strong>{ENGINE_LABEL[src.engine] ?? src.engine}</strong> — règle <code>{src.rule_id}</code>
              {src.message && src.message !== s.message ? <> : {src.message}</> : null}
              {src.replacements.length > 0 && <> (propose : {src.replacements.map((r) => `« ${r} »`).join(", ")})</>}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
