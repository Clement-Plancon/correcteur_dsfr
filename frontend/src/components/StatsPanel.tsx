import { fr } from "@codegouvfr/react-dsfr";
import { computeStats, readabilityLabel } from "../lib/stats";
import { useMemo } from "react";

export function StatsSummary({ text }: { text: string }) {
  const s = useMemo(() => computeStats(text), [text]);
  return (
    <p className={fr.cx("fr-text--sm", "fr-mb-0")} aria-live="off">
      {s.words.toLocaleString("fr-FR")} mots · {s.characters.toLocaleString("fr-FR")} caractères ·{" "}
      {s.sentences.toLocaleString("fr-FR")} phrases
    </p>
  );
}

export function StatsTable({ text }: { text: string }) {
  const s = useMemo(() => computeStats(text), [text]);
  const rows: [string, string][] = [
    ["Mots", s.words.toLocaleString("fr-FR")],
    ["Caractères (espaces compris)", s.characters.toLocaleString("fr-FR")],
    ["Caractères (hors espaces)", s.charactersNoSpaces.toLocaleString("fr-FR")],
    ["Phrases", s.sentences.toLocaleString("fr-FR")],
    ["Paragraphes", s.paragraphs.toLocaleString("fr-FR")],
    ["Mots par phrase (moyenne)", s.avgWordsPerSentence.toLocaleString("fr-FR", { maximumFractionDigits: 1 })],
    ["Phrases de plus de 30 mots", s.longSentences.toLocaleString("fr-FR")],
    ["Temps de lecture estimé", s.words ? `${Math.max(1, Math.round(s.readingMinutes))} min` : "—"],
    [
      "Lisibilité (indice de Kandel et Moles)",
      s.kandelMoles === null ? readabilityLabel(null) : `${s.kandelMoles} — ${readabilityLabel(s.kandelMoles)}`,
    ],
  ];
  return (
    <div className={fr.cx("fr-table", "fr-table--no-caption", "fr-mb-1w")}>
      <table>
        <caption>Statistiques de rédaction</caption>
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}>
              <th scope="row">{k}</th>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className={fr.cx("fr-text--xs")}>
        L’indice de Kandel et Moles adapte au français la formule de Flesch (0 = très difficile, 100 = très facile).
        Il repose sur la longueur des phrases et le nombre de syllabes écrites : c’est une indication, pas une
        mesure de la qualité du texte.
      </p>
    </div>
  );
}
