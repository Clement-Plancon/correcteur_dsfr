import { fr } from "@codegouvfr/react-dsfr";
import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className={fr.cx("fr-container", "fr-pt-6w")}>
      <h1 className={fr.cx("fr-h3")}>Page introuvable</h1>
      <p>La page demandée n’existe pas.</p>
      <Link to="/" className={fr.cx("fr-btn")}>
        Revenir à la correction de texte
      </Link>
    </div>
  );
}
