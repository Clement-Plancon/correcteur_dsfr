import { fr } from "@codegouvfr/react-dsfr";
import { CATEGORIES, CATEGORY_ORDER } from "../lib/categories";
import type { Category } from "../types";

/** Filtres par catégorie (cases à cocher), avec le nombre de signalements et le style de soulignement. */
export function CategoryFilters({
  counts,
  hidden,
  onToggle,
  legend = "Catégories affichées",
}: {
  counts: Partial<Record<Category, number>>;
  hidden: ReadonlySet<Category>;
  onToggle(c: Category): void;
  legend?: string;
}) {
  const cats = CATEGORY_ORDER.filter((c) => (counts[c] ?? 0) > 0 || hidden.has(c));
  if (!cats.length) return null;
  return (
    <fieldset className={fr.cx("fr-fieldset", "fr-mb-0")}>
      <legend className={fr.cx("fr-fieldset__legend", "fr-text--sm", "fr-pb-1v")}>{legend}</legend>
      <div className="cat-filters">
        {cats.map((c) => (
          <label key={c} className={`cat-filter ${hidden.has(c) ? "is-off" : ""}`}>
            <input type="checkbox" checked={!hidden.has(c)} onChange={() => onToggle(c)} />
            <span className={`cat-sample cat-${c}`} aria-hidden="true">
              abc
            </span>
            <span>
              {CATEGORIES[c].label} <span className="cat-count">({counts[c] ?? 0})</span>
              <span className="sr-only">, soulignement {CATEGORIES[c].underline}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
