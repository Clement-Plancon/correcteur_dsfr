import { fr } from "@codegouvfr/react-dsfr";

export function AccessibilityPage() {
  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Accessibilité</h1>
      <h2 className={fr.cx("fr-h5")}>État de conformité</h2>
      <p>
        Ce logiciel <strong>n’a pas fait l’objet d’un audit de conformité</strong> au référentiel général
        d’amélioration de l’accessibilité (RGAA). Il est donc déclaré <strong>non conforme</strong>, comme le
        prévoit le référentiel en l’absence d’audit. Chaque organisation qui le déploie reste responsable de sa
        propre déclaration d’accessibilité.
      </p>
      <h2 className={fr.cx("fr-h5")}>Mesures prises</h2>
      <ul>
        <li>Composants du système de design de l’État (DSFR) ; thème clair et sombre.</li>
        <li>Navigation complète au clavier, y compris entre les signalements (F8 et Maj+F8).</li>
        <li>
          Les catégories de signalement ne sont pas distinguées par la seule couleur : chaque catégorie a un style de
          soulignement propre et son nom est affiché dans la liste.
        </li>
        <li>Annonces des actions aux technologies d’assistance (zone d’état).</li>
        <li>Tests automatisés avec axe-core sur les pages principales (voir le dépôt).</li>
      </ul>
      <h2 className={fr.cx("fr-h5")}>Limites connues</h2>
      <ul>
        <li>
          Dans l’éditeur, le soulignement des passages n’est pas restitué par les lecteurs d’écran ; la liste des
          signalements, à droite, donne la même information de manière accessible.
        </li>
        <li>L’aperçu des documents ne restitue pas la mise en page d’origine.</li>
      </ul>
    </div>
  );
}
