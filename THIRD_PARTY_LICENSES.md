# Composants tiers et licences

Le code propre au projet est sous [EUPL-1.2](LICENSE). Les composants ci-dessous
sont distribués dans les images Docker sous leur propre licence. Les tableaux des
bibliothèques sont produits à partir des métadonnées des paquets installés (versions
du fichier de verrouillage au moment de la rédaction).

## Moteurs linguistiques (conteneurs distincts)

| Composant | Version | Licence | Conteneur | Remarque |
|---|---|---|---|---|
| LanguageTool | 6.6 | LGPL-2.1-or-later | `languagetool` | Distribution officielle, empreinte SHA-256 vérifiée ; contient des dictionnaires et données sous leurs propres licences libres (voir les fichiers de licence de l'archive) ; bibliothèques Java vulnérables remplacées par leur version corrective, sous la même licence (`services/languagetool/bibliotheques.txt`) ; seul le serveur HTTP est livré : interface graphique, ligne de commande, outils et bibliothèques de test, absents de son `Class-Path`, sont retirés de l'image |
| Grammalecte | 2.3.0 | GPL-3.0-or-later (dictionnaire : MPL-2.0) | `grammalecte` | Exécuté dans un conteneur séparé et appelé uniquement par HTTP ; sources jointes au paquet hors ligne (`sources/`) |
| `services/grammalecte/server.py` | — | GPL-3.0-or-later | `grammalecte` | Service HTTP sans état écrit pour ce projet |
| Tesseract et `tesseract-ocr-fra` (paquets Debian) | 5.5 (Debian 13) | Apache-2.0 | `api` | Reconnaissance de caractères locale ; appelé en sous-processus |
| Polices Liberation, Carlito et Caladea (`fonts-liberation`, `fonts-crosextra-carlito`, `fonts-crosextra-caladea`, paquets Debian) | Debian 13 | OFL-1.1 | `api` | Mesure du débordement des zones de texte PowerPoint (métriques d'Arial, Times New Roman, Courier New, Calibri, Cambria) ; non redistribuées hors de l'image |
| llama.cpp (`llama-server`, sources de llama-cpp-python 0.3.38, empreinte vérifiée) | 0.3.38 | MIT | `ia` (facultatif) | Exécution locale d'un modèle de langue ; compilé sans accès réseau (`LLAMA_CURL=OFF`) |
| LibreOffice (paquets Debian `*-nogui`) | 26.8 (Debian 13) | MPL-2.0 (composants tiers sous leurs licences, voir `/usr/share/doc` dans l'image) | `convertisseur` (facultatif) | Conversion des anciens formats ; sources publiées par Debian |

L'API (EUPL-1.2) n'importe aucun code de Grammalecte : les deux programmes
communiquent par le réseau, comme deux œuvres distinctes.

## Données linguistiques du moteur propre (incluses dans l'image `api`)

| Données | Version | Licence | Fichier | Remarques |
|---|---|---|---|---|
| Lexique des formes fléchies (Grammalecte / Dicollecte) | 7.7 | MPL-2.0 | `backend/correcteur/data/lexique/lexique-fr.tsv.gz` | Fichier de données modifié (colonnes retenues), lisible tel quel ; voir le `LISEZMOI.md` voisin |
| Modèle de l'étiqueteur (entraîné sur UD French-GSD r2.15) | — | CC BY-SA 4.0 | `backend/correcteur/data/modeles/etiqueteur-fr.json.gz` | Poids d'un perceptron dérivés du corpus arboré ; attribution aux contributeurs d'UD French-GSD |
| Classifieur de confusions (entraîné sur UD French-GSD r2.15 et WiCoPaCo) | — | CC BY-SA 4.0 | `backend/correcteur/data/modeles/confusions-fr.json.gz` | Poids de perceptrons dérivés de texte correct ; attribution aux contributeurs d'UD French-GSD, aux auteurs de WiCoPaCo et aux contributeurs de Wikipédia |
| Motifs stylistiques du moteur propre | — | EUPL-1.2 | `backend/correcteur/data/style/style-fr.tsv` | Liste rédigée pour le projet ; équivalents recommandés d'après les publications de la Commission d'enrichissement de la langue française |

Ces fichiers de données sont distincts du code de l'API (EUPL-1.2) et gardent leur licence.

## Données facultatives (non incluses dans les images)

| Donnée | Licence | Remarque |
|---|---|---|
| Wiktionnaire francophone (extraction wiktextract, kaikki.org) | CC BY-SA 4.0 | Lexique des définitions et antonymes, construit et monté par l'administrateur (`scripts/construire-lexique.py`, ADR 0013) ; source et licence affichées sous chaque résultat |
| Modèle de langue Qwen3-4B (GGUF, Alibaba Qwen) | Apache-2.0 | Relecture facultative (ADR 0008) ; fourni et monté par l'administrateur, jamais inclus ni téléchargé |

## Environnement d'exécution

| Composant | Licence | Conteneur |
|---|---|---|
| Debian 13 (trixie) | Licences libres diverses (DFSG) | tous |
| Python 3 | PSF-2.0 | `api`, `grammalecte` |
| OpenJDK 21 | GPL-2.0 avec exception « Classpath » | `languagetool` |
| nginx | BSD-2-Clause | `web` |
| tini | MIT | `api` |

## Bibliothèques Python (service `api`)

| Paquet | Version | Licence |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| click | 8.5.1 | BSD-3-Clause |
| defusedxml | 0.7.1 | Python Software Foundation License |
| fastapi | 0.165.1 | MIT |
| filetype | 1.2.0 | MIT License |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| olefile | 0.47 | BSD-2-Clause |
| ldap3 | 2.9.1 | LGPL-3.0 (authentification LDAP facultative, bibliothèque utilisée sans modification) |
| lxml | 6.2.1 | BSD-3-Clause |
| opentelemetry-api | 1.45.3 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pikepdf | 10.18.3 | MPL-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pyasn1 | 0.6.5 | BSD-2-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pypdfium2 | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses |
| python-multipart | 0.0.34 | Apache-2.0 |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uvicorn | 0.55.0 | BSD-3-Clause |

## Bibliothèques JavaScript livrées dans l'interface (service `web`)

| Paquet | Version | Licence |
|---|---|---|
| @codegouvfr/react-dsfr | 1.36.1 | MIT |
| @codemirror/commands | 6.11.2 | MIT |
| @codemirror/language | 6.13.1 | MIT |
| @codemirror/search | 6.7.3 | MIT |
| @codemirror/state | 6.7.6 | MIT |
| @codemirror/streamparser | 6.0.0 | MIT |
| @codemirror/view | 6.44.2 | MIT |
| @lezer/common | 1.5.7 | MIT |
| @lezer/highlight | 1.2.5 | MIT |
| @lezer/lr | 1.4.13 | MIT |
| @marijn/find-cluster-break | 1.0.4 | MIT |
| @scarf/scarf | 1.4.0 | Apache-2.0 |
| cookie | 1.1.1 | MIT |
| crelt | 1.0.7 | MIT |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| react-router | 7.18.7 | MIT |
| react-router-dom | 7.18.7 | MIT |
| scheduler | 0.28.0 | MIT |
| set-cookie-parser | 2.7.3 | MIT |
| style-mod | 4.1.5 | MIT |
| swagger-ui-dist | 5.36.0 | Apache-2.0 |
| tsafe | 1.8.12 | MIT |
| w3c-keyname | 2.2.8 | MIT |
| yargs-parser | 21.1.1 | ISC |

`opentelemetry-api` est une dépendance de FastAPI limitée à l'interface de
programmation : sans SDK ni exportateur installé, aucune donnée n'est collectée ni
envoyée.

`@scarf/scarf` est une dépendance de `swagger-ui-dist` qui envoie des statistiques
d'installation : elle est **désactivée** (`scarfSettings.enabled: false` dans
`frontend/package.json`) et l'image est construite avec `npm ci --ignore-scripts`.
Elle n'est pas incluse dans les fichiers servis.

## Système de design de l'État (DSFR)

Le code du DSFR, embarqué par `@codegouvfr/react-dsfr`, est sous licence MIT. La
**police Marianne** et le **bloc-marque « République française »** sont réservés aux
services de l'État et soumis aux conditions de la charte de marque de l'État :
les autres organismes doivent utiliser le thème `neutre` (`UI_THEME=neutre`).

## Outils de développement (non distribués)

Vite, TypeScript, Vitest, Playwright, axe-core (MPL-2.0), pytest, ruff, uv : utilisés
pour construire et tester, absents des images de production.

## Données et modèles d'évaluation

- Corpus d'erreurs réelles WiCoPaCo (LIMSI-CNRS, texte de Wikipédia en français) : CC BY-SA ;
  attribution et conditions dans `evaluation/corpus/reel/LISEZMOI.md`. Données d'évaluation du
  dépôt, absentes des images.
- Corpus synthétiques du projet : CC0-1.0 (en-tête de chaque fichier).
- Expériences non intégrées (ADR 0016, 0017) : Lexique 3.83 (CC BY-SA 4.0), CamemBERT (MIT),
  spaCy `fr_core_news_md` (LGPL-LR) ; fournis par l'expérimentateur, ni versionnés ni
  distribués.
- Sources des composants copyleft livrés : `docs/SOURCES_COPYLEFT.md`.
