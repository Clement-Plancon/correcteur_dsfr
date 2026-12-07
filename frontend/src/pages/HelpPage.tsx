import { fr } from "@codegouvfr/react-dsfr";
import { Accordion } from "@codegouvfr/react-dsfr/Accordion";
import { CATEGORIES, CATEGORY_ORDER } from "../lib/categories";
import { useConfig } from "../lib/config";

export function HelpPage() {
  const { config } = useConfig();
  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Aide</h1>
      <div className={fr.cx("fr-accordions-group")}>
        <Accordion label="Corriger un texte" defaultExpanded>
          <p>
            Saisissez ou collez votre texte : il est analysé automatiquement quelques instants après la frappe (ou en
            cliquant sur « Vérifier »). Seuls les paragraphes modifiés sont réanalysés. Cliquez sur un passage
            souligné pour afficher les propositions, puis choisissez la correction.
          </p>
          <p>
            <strong>Erreur</strong> ou <strong>suggestion facultative</strong> : les erreurs sont des fautes
            objectives (orthographe, accord, conjugaison, typographie) ; les suggestions relèvent du style et peuvent
            être ignorées sans faute.
          </p>
          <p>
            L’indication « signalé par tous les moteurs actifs » est un constat factuel, pas une probabilité : deux
            moteurs indépendants peuvent se tromper ensemble.
          </p>
        </Accordion>
        <Accordion label="Raccourcis clavier">
          <div className={fr.cx("fr-table", "fr-table--no-caption")}>
            <table>
              <caption>Raccourcis clavier</caption>
              <tbody>
                {[
                  ["F8 / Maj+F8", "Signalement suivant / précédent"],
                  ["Alt+↓ / Alt+↑", "Signalement suivant / précédent"],
                  ["Alt+1 à Alt+5", "Appliquer la proposition correspondante"],
                  ["Échap", "Fermer la bulle de proposition"],
                  ["Ctrl+Z / Ctrl+Y", "Annuler / rétablir"],
                  ["Ctrl+F", "Rechercher et remplacer"],
                ].map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">
                      <kbd>{k}</kbd>
                    </th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Accordion>
        <Accordion label="Catégories et soulignements">
          <ul>
            {CATEGORY_ORDER.map((c) => (
              <li key={c}>
                <span className={`cat-sample cat-${c}`}>exemple</span> <strong>{CATEGORIES[c].label}</strong> —
                soulignement {CATEGORIES[c].underline}
              </li>
            ))}
          </ul>
        </Accordion>
        <Accordion label="Profils de correction">
          <dl>
            {config?.profiles.map((p) => (
              <div key={p.id} className={fr.cx("fr-mb-2w")}>
                <dt className={fr.cx("fr-text--bold")}>{p.label}</dt>
                <dd>{p.description}</dd>
              </div>
            ))}
          </dl>
        </Accordion>
        <Accordion label="Documents : formats pris en charge">
          <p>
            Le document original n’est jamais modifié : les corrections retenues sont appliquées à une copie,
            uniquement sur les passages concernés. Un rapport signale tout ce qui n’a pas pu être analysé ou
            réinjecté.
          </p>
          <ul>
            {config?.formats.map((f) => (
              <li key={f.id}>
                <strong>{f.label}</strong> — {f.annotations
                  ? "copie annotée, texte corrigé et rapport"
                  : f.converted_to
                    ? `converti par LibreOffice : document corrigé fourni au format ${f.converted_to.toUpperCase()}, texte et rapport`
                    : f.reinjection
                      ? "document corrigé, texte et rapport"
                      : "texte corrigé et rapport"}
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
          <p>
            Les formats absents de cette liste (par exemple archives, messages Outlook .msg)
            sont refusés. Les limites propres à chaque format sont indiquées ci-dessus et dans le rapport de
            chaque document ; votre administrateur dispose du détail complet dans la documentation
            d’installation.
          </p>
        </Accordion>
        {config?.features.relecture_ia && (
          <Accordion label="Relecture par modèle de langue (expérimental)">
            <p>
              Sur cette instance, un modèle de langue installé sur le serveur de l’organisation peut relire un texte
              ou une sélection (au plus {(config.limits.relecture_ia_max_chars ?? 3000).toLocaleString("fr-FR")}{" "}
              caractères), en complément des moteurs, pour les fautes d’orthographe, de grammaire et d’accord. Il
              place aussi en tête, parmi les suggestions des moteurs, celle qu’il retient. Aucun texte ne quitte le
              réseau. Le style n’est pas relu par le modèle : les essais l’ont montré moins fiable que les moteurs.
            </p>
            <p>
              Ses propositions sont présentées à part et peuvent être fausses : chacune doit être vérifiée avant
              d’être appliquée. Les nombres et les noms propres ne sont jamais modifiés, et une réponse qui
              réécrirait le texte est écartée. La relecture prend quelques secondes par phrase.
            </p>
          </Accordion>
        )}
        <Accordion label="Confidentialité">
          <ul>
            <li>Les textes sont analysés en mémoire et ne sont ni enregistrés ni journalisés.</li>
            <li>
              Les documents sont stockés temporairement dans un répertoire isolé, puis supprimés après le délai de
              conservation ({config ? "défini par l’administrateur" : "configurable"}), à la fermeture de la page ou
              sur demande.
            </li>
            <li>Aucune ressource n’est chargée depuis Internet ; aucune mesure d’audience n’est effectuée.</li>
            <li>Vos paramètres et votre dictionnaire personnel restent dans votre navigateur.</li>
          </ul>
        </Accordion>
      </div>
    </div>
  );
}
