import { fr } from "@codegouvfr/react-dsfr";
import { useMemo } from "react";
import { diffWords } from "../lib/diff";

/** Comparaison mot à mot : suppressions barrées, ajouts soulignés (pas seulement colorés). */
export function CompareView({ before, after }: { before: string; after: string }) {
  const parts = useMemo(() => diffWords(before, after), [before, after]);
  const changes = parts.filter((p) => p.type !== "same").length;
  return (
    <section aria-labelledby="titre-comparaison">
      <h2 className={fr.cx("fr-h6")} id="titre-comparaison">
        Comparaison avec le texte de référence
      </h2>
      <p className={fr.cx("fr-text--sm")}>
        {changes === 0
          ? "Aucune différence."
          : `${changes} modification${changes > 1 ? "s" : ""}. Les passages supprimés sont barrés, les ajouts soulignés.`}
      </p>
      <div className="compare" lang="fr">
        {parts.map((p, i) =>
          p.type === "same" ? (
            <span key={i}>{p.text}</span>
          ) : p.type === "del" ? (
            <del key={i}>
              <span className="sr-only">[supprimé : </span>
              {p.text}
              <span className="sr-only">]</span>
            </del>
          ) : (
            <ins key={i}>
              <span className="sr-only">[ajouté : </span>
              {p.text}
              <span className="sr-only">]</span>
            </ins>
          ),
        )}
      </div>
    </section>
  );
}
