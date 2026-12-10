import { fr } from "@codegouvfr/react-dsfr";
import { useConfig } from "../lib/config";

const COMPONENTS: [string, string, string][] = [
  ["LanguageTool", "LGPL-2.1-or-later", "Moteur de vérification grammaticale et orthographique (service séparé)"],
  ["Grammalecte", "GPL-3.0-or-later", "Moteur de vérification, conjugueur et thésaurus (service séparé)"],
  ["Dictionnaires Dicollecte", "MPL-2.0", "Dictionnaires orthographiques français"],
  ["FastAPI, Pydantic, Uvicorn, HTTPX", "MIT / BSD", "Service d’API"],
  ["lxml, defusedxml", "BSD / PSF", "Traitement sûr des documents XML"],
  ["pypdfium2, pikepdf", "Apache-2.0 / BSD / MPL-2.0", "Lecture et annotation des PDF"],
  ["Tesseract", "Apache-2.0", "Reconnaissance de caractères locale"],
  ["LibreOffice", "MPL-2.0", "Conversion des anciens formats et aperçus de mise en page (service facultatif)"],
  ["Pillow, olefile", "MIT-CMU / BSD", "Lecture des images et des anciens formats"],
  ["Swagger UI", "Apache-2.0", "Documentation de l’API"],
  ["React, React Router", "MIT", "Interface"],
  ["CodeMirror 6", "MIT", "Éditeur de texte"],
  ["PDF.js", "Apache-2.0", "Aperçu de la mise en page des documents (servi localement)"],
  ["@codegouvfr/react-dsfr, DSFR", "MIT (code) ; Marianne et logo à usage réservé", "Système de design de l’État"],
];

export function AboutPage() {
  const { config } = useConfig();
  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>À propos et licences</h1>
      <p>
        Ce correcteur est un logiciel libre publié sous la licence publique de l’Union européenne{" "}
        <strong>EUPL-1.2</strong>. Il fonctionne entièrement sur l’infrastructure de l’organisation qui le déploie,
        sans connexion à Internet, sans télémétrie ni clé d’API.
      </p>
      <h2 className={fr.cx("fr-h5")}>Moteurs de cette instance</h2>
      <ul>
        {config &&
          Object.entries(config.engines).map(([k, v]) => (
            <li key={k}>
              {k} : {v.enabled ? (v.ok ? "actif" : "indisponible") : "désactivé par l’administrateur"}
            </li>
          ))}
      </ul>
      <h2 className={fr.cx("fr-h5")}>Composants tiers</h2>
      <div className={fr.cx("fr-table")}>
        <table>
          <caption>Principaux composants et leurs licences</caption>
          <thead>
            <tr>
              <th scope="col">Composant</th>
              <th scope="col">Licence</th>
              <th scope="col">Rôle</th>
            </tr>
          </thead>
          <tbody>
            {COMPONENTS.map(([n, l, r]) => (
              <tr key={n}>
                <td>{n}</td>
                <td>{l}</td>
                <td>{r}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        L’inventaire complet (avec versions) figure dans <code>THIRD_PARTY_LICENSES.md</code> et dans la nomenclature
        logicielle (SBOM) publiée avec chaque version. Le code source de Grammalecte utilisé est fourni avec l’image du
        service correspondant, conformément à la GPL.
      </p>
      <h2 className={fr.cx("fr-h5")}>Fonctions non disponibles</h2>
      <p>
        Définitions et antonymes : aucune source libre et hors ligne n’est intégrée à ce jour. Ces fonctions ne sont
        pas proposées plutôt que d’être simulées.
      </p>
    </div>
  );
}
