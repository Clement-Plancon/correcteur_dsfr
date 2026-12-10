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
        <li>
          Tests automatisés à chaque modification (axe-core, critères WCAG 2.1 A et AA) sur toutes les pages, y
          compris l’éditeur et l’espace de travail d’un document avec des signalements ouverts.
        </li>
        <li>
          Parcours testés au clavier seul : lien d’évitement, saisie, passage d’un signalement à l’autre, application
          d’une proposition et téléchargement ; ouverture d’un document déposé, choix d’un signalement, correction et
          export.
        </li>
      </ul>
      <h2 className={fr.cx("fr-h5")}>Limites connues</h2>
      <ul>
        <li>
          Dans l’éditeur, le soulignement des passages n’est pas restitué par les lecteurs d’écran ; la liste des
          signalements, à droite, donne la même information de manière accessible.
        </li>
        <li>L’aperçu des documents ne restitue pas la mise en page d’origine.</li>
        <li>
          Les tests automatisés ne couvrent qu’une partie des critères du RGAA ; aucun essai n’a été mené avec des
          lecteurs d’écran (NVDA, JAWS, VoiceOver) ni avec des utilisateurs en situation de handicap.
        </li>
        <li>
          La copie annotée d’un PDF reprend le fichier d’origine : elle n’est pas plus accessible que lui (balisage,
          ordre de lecture), et les surlignages ajoutés ne sont pas restitués par tous les lecteurs de PDF.
        </li>
      </ul>
    </div>
  );
}
