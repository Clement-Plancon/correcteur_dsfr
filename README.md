# Correcteur — correction linguistique du français, libre et hors ligne

[English version](README.en.md)

Application web de correction orthographique, grammaticale, typographique et
stylistique du français, destinée aux administrations et organisations qui ne
peuvent pas envoyer leurs textes à un service en ligne.

- **Libre** : licence EUPL-1.2 ; moteurs LanguageTool (LGPL) et Grammalecte (GPL,
  conteneur séparé).
- **Souveraine et hors ligne** : aucune ressource distante, aucune télémétrie,
  aucune clé d'API ; installation possible sur un serveur sans Internet.
- **Confidentielle** : les textes sont analysés en mémoire ; ils ne sont ni
  journalisés ni enregistrés. Les documents déposés sont supprimés automatiquement.
- **Interface fondée sur le DSFR** (composants react-dsfr ; thème neutre disponible pour
  les organismes qui ne relèvent pas de l'État). Accessibilité : non conforme au RGAA tant
  qu'aucun audit n'est fait ([docs/ACCESSIBILITE.md](docs/ACCESSIBILITE.md)).

> État : version 1.0.0 en préparation (non publiée). Voir [ROADMAP.md](ROADMAP.md)
> et les [limites connues](docs/LIMITATIONS.md).

## Fonctionnalités

- Éditeur de texte avec soulignements par catégorie (orthographe, grammaire,
  conjugaison, typographie, style), navigation au clavier, explications,
  application individuelle ou groupée, comparaison avant/après, statistiques.
- Trois sources analysées en parallèle puis **fusionnées** (doublons, divergences,
  provenance de chaque signalement) : LanguageTool, Grammalecte et un moteur linguistique
  propre, déterministe, sans IA. Mode dégradé si un moteur est indisponible.
- **Sans IA générative** : toutes les fonctions reposent sur des règles et des modèles
  statistiques légers. Une relecture expérimentale par modèle de langue local existe
  (image `correcteur/ia` livrée sans modèle dans le paquet), désactivée par défaut.
- Correction de documents **en préservant leur mise en forme** : seul le texte
  corrigé est réécrit dans le fichier (cas limites signalés, voir
  `docs/FORMAT_SUPPORT.md`), l'original n'est jamais modifié.
  Formats : TXT, Markdown, CSV, Word (DOCX), PowerPoint (PPTX), Excel (XLSX),
  OpenDocument (ODT, ODP, ODS), HTML, EPUB, courriels EML, PDF (copie annotée ou correction directe lorsqu’elle est fiable), images et PDF numérisés par OCR local ; DOC, XLS, PPT et RTF par conversion (service
  facultatif, fichier corrigé au format moderne). Détail et limites :
  [docs/FORMAT_SUPPORT.md](docs/FORMAT_SUPPORT.md).
- Dictionnaire personnel (dans le navigateur) et dictionnaires d'instance.
- Outils : conjugaison, synonymes, analyse d'un mot, lisibilité.
- Administration : état des moteurs, activation, dictionnaires d'instance.

## Qualité mesurée

Les scores sont mesurés sur un corpus annoté, avec séparation stricte entre
corpus de développement et corpus de test, et publiés sans retouche :
[docs/BENCHMARKS.md](docs/BENCHMARKS.md) (résultats bruts :
`evaluation/results/*.json`). Le corpus est encore petit : les chiffres
indiquent une tendance.

## Installation rapide (serveur connecté)

Guide pas à pas pour un premier déploiement (paquet hors ligne, Portainer ou sources) :
[docs/INSTALLATION_RAPIDE.md](docs/INSTALLATION_RAPIDE.md). Recette fonctionnelle :
[docs/RECETTE.md](docs/RECETTE.md). Grille RGAA, sécurité et RGPD (contrôles réalisés et
restant à faire) : [docs/CONFORMITE.md](docs/CONFORMITE.md).

Prérequis : Docker Engine 24+ avec Compose v2 (Debian 13 recommandé), 2 cœurs et
8 Go de mémoire avec la configuration d'exemple, qui active le service de conversion
(limites cumulées des conteneurs : environ 6,8 Go) ; 6 Go sans ce service (environ 5,3 Go).

```bash
cp deploy/.env.example deploy/.env
```

```bash
scripts/init-secrets.sh
```

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

```bash
scripts/verify-airgap.sh
```

L'interface est alors servie sur `http://127.0.0.1:8080` : placer devant le
mandataire inverse HTTPS de l'organisation. Installation hors ligne, mise à jour,
sauvegarde : [docs/AIRGAP.md](docs/AIRGAP.md). Exploitation :
[docs/ADMINISTRATION.md](docs/ADMINISTRATION.md). Portainer : importer
`deploy/portainer/correcteur-stack.yml` comme « stack » et renseigner `ADMIN_TOKEN_PATH`
(voir [docs/AIRGAP.md](docs/AIRGAP.md), section Portainer).

## Architecture

```
navigateur ──► web (nginx, CSP stricte, seul port exposé)
                 └─► api (FastAPI : orchestrateur, moteur propre, documents, dictionnaires)
                       ├─► languagetool (LanguageTool 6.6)
                       ├─► grammalecte (Grammalecte 2.3.0, GPL, isolé)
                       └─► convertisseur (LibreOffice, facultatif : DOC, XLS, PPT, RTF)
            réseau interne sans accès à Internet
```

Détails : [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), décisions :
[docs/adr/](docs/adr/), sécurité : [docs/SECURITY.md](docs/SECURITY.md).

## Développement

Voir [CONTRIBUTING.md](CONTRIBUTING.md). En résumé :

```bash
cd backend && uv run pytest -q
```

```bash
cd frontend && npm ci && npm run build && npm test
```

## Licence

Code du projet : [EUPL-1.2](LICENSE). Composants tiers : [NOTICE](NOTICE) et
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Le service Grammalecte
(`services/grammalecte/`) est distribué sous GPL-3.0-or-later dans un conteneur
distinct, appelé uniquement par HTTP.

Le bloc-marque « République française » et la police Marianne sont réservés aux
services de l'État : les autres organismes doivent utiliser le thème `neutre`
(`UI_THEME=neutre`).
