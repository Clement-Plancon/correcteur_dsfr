# Architecture

Ce document présente l'étude technique préalable, l'architecture retenue et le
modèle de données. Les décisions structurantes sont détaillées dans les
[Architecture Decision Records](adr/). Les mesures citées proviennent de
[BENCHMARKS.md](BENCHMARKS.md) et sont reproductibles.

## 1. Étude technique préalable

### 1.1 Moteurs linguistiques

| Solution | Licence | Version étudiée | Activité | Nature | Constat |
|---|---|---|---|---|---|
| **LanguageTool** | LGPL-2.1-or-later | 6.6 (mars 2025) | Très active, publications régulières | Serveur Java, règles XML et Java, ~7 700 règles françaises (`grammar.xml` + `style.xml`), correcteur orthographique Morfologik (dictionnaire Dicollecte), données n-grammes optionnelles | Excellente précision sur les accords, les confusions et la typographie ; serveur HTTP officiel prêt à l'emploi ; fonctionne hors ligne ; ~1,5 Go de mémoire |
| **Grammalecte** | GPL-3.0 | 2.3.0 | Maintenu par un auteur unique, publications espacées | Bibliothèque Python pure, moteur à règles et graphe de tokens, dictionnaires Dicollecte (classique, réforme 1990, toutes variantes), conjugueur, thésaurus | Très bon en accords, participes, modes verbaux et typographie française ; 0,3 s de chargement ; quelques dizaines de Mo de mémoire ; serveur fourni à état global (cookies) inadapté au multi-utilisateur |
| **Hunspell** | MPL/LGPL/GPL | 1.7 | Stable | Correcteur orthographique seul | Redondant : LanguageTool et Grammalecte embarquent déjà les dictionnaires Dicollecte |
| **Dicollecte** (dictionnaires) | MPL-2.0 | 7.7 | Stable | Dictionnaires français classique/réforme 1990 | Déjà intégrés dans les deux moteurs ; variantes exploitées via Grammalecte |
| **Données n-grammes LanguageTool** | Données Google Books (CC BY 3.0) | 2015 | Figées | 1,8 Go compressés | Améliorent peu la détection des confusions : +1 détection sur 878 erreurs du corpus `dev` ; facultatives (ADR 0006) |
| **LLM locaux** (Mistral, Lucie, Qwen…) | Apache-2.0 selon les modèles | — | — | Génératif | Optionnels, séparés, phase 8 (ADR 0008) |

**Essai reproductible.** Les deux moteurs ont été exécutés localement sur un corpus
annoté (voir [BENCHMARKS.md](BENCHMARKS.md)). Sur le corpus de test (673 erreurs) :

| Configuration | Précision | Rappel | F0.5 |
|---|---|---|---|
| LanguageTool seul | 0,936 | 0,787 | 0,902 |
| Grammalecte seul | 0,852 | 0,767 | 0,833 |
| Orchestrateur optimisé | 0,912 | 0,859 | 0,901 |

Les deux moteurs sont **complémentaires** : LanguageTool manque surtout les erreurs
typographiques fines et certaines conjugaisons (« vous faisez », impératif) ;
Grammalecte manque des homophones et accords que LanguageTool détecte. La
combinaison détecte 48 erreurs de plus que LanguageTool seul, à F0.5 équivalente
(précision plus faible) : elle est retenue pour ce rappel, la précision restant le
critère d'arbitrage des règles.

Une observation importante pour l'exploitation : **sans configuration, le serveur
LanguageTool reconstruit son pipeline à chaque requête** (environ 800 ms par
requête, même pour une phrase). Activer `pipelineCaching` ramène la latence
médiane à environ 50 ms par élément du corpus (`docs/BENCHMARKS.md`).

### 1.2 Traitement documentaire

| Composant | Licence | Rôle retenu |
|---|---|---|
| Manipulation XML ciblée (lxml, zipfile) | BSD / PSF | Modification chirurgicale des documents OOXML et OpenDocument : seules les parties XML modifiées sont réécrites, les autres entrées de l'archive sont recopiées octet pour octet |
| python-docx / python-pptx / openpyxl | MIT | Écartés pour l'écriture : ils reconstruisent le document et peuvent perdre des éléments non modélisés |
| Apache POI / Tika | Apache-2.0 | Écartés : ajout d'une JVM supplémentaire sans gain sur la modification ciblée |
| LibreOffice headless | MPL-2.0 | Conversion des formats historiques (DOC, XLS, PPT) et rendus de contrôle — jamais pour les formats modernes |
| pypdfium2 (PDFium) | Apache-2.0 / BSD | Extraction du texte des PDF avec coordonnées des caractères |
| pikepdf (qpdf) | MPL-2.0 | Annotations PDF, nettoyage des contenus actifs, modifications structurelles |
| PyMuPDF | AGPL-3.0 | Écarté : la licence AGPL imposerait ses conditions à l'ensemble du service |
| Tesseract + données `fra` | Apache-2.0 | OCR local |
| OCRmyPDF | MPL-2.0 | Non retenu en 1.0.0 : OCR direct par Tesseract sur les pages rendues par PDFium ; pas de redressement ni de détection d'orientation |
| PDF.js | Apache-2.0 | Non intégré en 1.0.0 (visualisation envisagée, voir ROADMAP) |

### 1.3 Interface

| Composant | Licence | Choix |
|---|---|---|
| `@codegouvfr/react-dsfr` | MIT | Composants DSFR pour React, ressources servies localement |
| DSFR (`@gouvfr/dsfr`) | MIT (code) ; police Marianne et logo à usage réservé | Thème institutionnel, désactivable au profit d'un thème neutre |
| **CodeMirror 6** | MIT | Éditeur retenu : modèle texte brut (positions identiques à celles de l'API), décorations performantes sur de grands textes, accessibilité clavier, correction native désactivable (`spellcheck=false`) |
| ProseMirror | MIT | Écarté pour l'éditeur de texte : modèle riche inutile pour du texte brut, complexité de correspondance des positions |
| Textarea recouverte | — | Écartée (fragile, décalages, accessibilité) |

## 2. Architecture retenue

```
                 navigateur (React + DSFR + CodeMirror, aucune ressource distante)
                                         │ HTTPS (reverse proxy de l'organisation)
                                         ▼
┌──── réseau « front » (port publié, sans traduction d'adresse sortante) ─────┐
│  web : nginx — fichiers statiques, en-têtes de sécurité, CSP, limitation    │
│        de débit, seul port exposé                                            │
└───────────────────────────────────────┬──────────────────────────────────────┘
                                        │ /api — réseau « liaison_api » (internal)
┌───────────────────────────────────────┴──────────────────────────────────────┐
│  api : FastAPI — orchestrateur, profils, dictionnaires (SQLite), tâches       │
│        documentaires ; adaptateurs en sous-processus limités et confinés      │
│        (Landlock : fichiers de la tâche seuls, aucune connexion TCP)          │
└──────────┬──────────────────────────────────────────────────┬────────────────┘
           │ réseau « moteurs » (internal)                    │ « conversion » (internal)
   languagetool (Java, LGPL)   grammalecte (Python, GPL)      convertisseur (facultatif,
                                                              LibreOffice : DOC, XLS, PPT…)
```

* **4 conteneurs** en configuration standard (web, api, languagetool, grammalecte),
  un 5ᵉ facultatif pour la conversion des anciens formats. L'API intègre en outre un
  moteur linguistique propre, déterministe et sans IA (`backend/correcteur/linguistique/` :
  lexique, étiqueteur, règles, classifieur de confusions, style ; ADR 0018), troisième source
  de la fusion, actif par défaut. Un service `ia` de relecture par modèle de langue local
  existe à titre expérimental (complément `deploy/docker-compose.ia.yml`, désactivé par
  défaut, modèle non fourni ; ADR 0008 et 0018) : aucune fonction principale n'en dépend.
  Pas de base de données serveur, pas de courtier de messages, pas de Kubernetes.
* Réseaux cloisonnés : `liaison_api`, `moteurs` et `conversion` sont déclarés
  `internal: true` ; `front`, nécessaire à la publication du port, n'effectue
  aucune traduction d'adresse sortante. Aucun conteneur ne joint Internet, `web`
  ne joint ni les moteurs ni le convertisseur (vérifié par `verify-airgap.sh`).
* Grammalecte (GPL-3.0) s'exécute dans un conteneur dédié et ne communique que
  par HTTP : le reste du projet peut rester sous EUPL-1.2 (ADR 0003).

### 2.1 Orchestrateur

1. Découpage du texte en segments de 20 000 caractères au plus, **uniquement
   entre paragraphes** (ou entre phrases pour un paragraphe très long) : aucun
   contexte grammatical n'est coupé.
2. Interrogation parallèle des moteurs actifs (LanguageTool, Grammalecte, moteur propre),
   avec délai maximal ; un moteur en échec passe le résultat en **mode dégradé** signalé à
   l'utilisateur.
3. Conversion des positions : LanguageTool (Java) renvoie des positions UTF-16,
   converties en points de code ; l'API renvoie les deux.
4. Normalisation : catégorie unifiée (orthographe, grammaire, conjugaison,
   typographie, style, terminologie, autre), sous-catégorie, nature (**erreur**
   ou **suggestion facultative**), sévérité, explication pédagogique.
5. Filtrage : profil, catégories et règles désactivées, dictionnaires (qui ne
   neutralisent **que** les signalements orthographiques du mot), URL et
   adresses, notations techniques (profil scientifique).
6. Fusion : deux signalements décrivent le même problème si leurs corrections,
   réduites à la modification minimale, produisent le même texte. Les doublons
   sont fusionnés en conservant toutes les provenances ; les corrections
   proposées par plusieurs moteurs sont classées en premier.
7. Divergences (même passage, corrections différentes) et chevauchements sont
   signalés comme conflits ; ces suggestions ne sont jamais « non ambiguës ».
8. Politique « optimisée » (P1, P2), calibrée sur le corpus de développement.

Aucun **score de confiance** n'est présenté : l'interface affiche un accord factuel
entre moteurs (`unanime`, `unique`, `divergent`). Une probabilité calibrée exigerait
un corpus d'évaluation bien plus grand (voir [LIMITATIONS.md](LIMITATIONS.md)).

### 2.2 Documents

Chaque format dispose d'un **adaptateur** implémentant une interface commune
(`backend/correcteur/documents/base.py`) : détection, extraction de segments
localisés, réinjection ciblée, vérification. Les adaptateurs s'exécutent dans un
**sous-processus** distinct, sans environnement hérité, avec limites de mémoire,
de temps CPU, de taille de fichier et de descripteurs. Le moteur linguistique
ignore tout du format : il reçoit des segments.

Cycle d'une tâche : dépôt (taille limitée) → identification du format réel →
contrôles (zip bomb, chemins, chiffrement, macros) → extraction isolée → analyse
par lots respectant les groupes (pages, diapositives, feuilles) → décisions de
l'utilisateur → réinjection isolée dans une copie → vérification de réouverture →
téléchargement → suppression.

Aperçu de mise en page : un PDF est affiché tel quel ; les autres formats sont
convertis en PDF par le service LibreOffice (facultatif). Les zones des segments
(`[début, fin, page, x0, y0, x1, y1]`, UTF-16, points PDF) sont calculées dans le
sous-processus confiné (`documents/zones.py`) : à l'extraction pour un PDF, par
alignement du texte des segments sur le rendu pour les autres formats. L'interface
dessine les pages avec PDF.js (servi localement) et superpose les signalements.

### 2.3 Modèle de données

* **Suggestion** (API) : `id`, `ignore_key`, `category`, `subcategory`, `kind`,
  `severity`, `original`, `start`/`end` (points de code), `start_utf16`/`end_utf16`,
  `replacements`, `message`, `explanation`, `rule_id`, `sources[]`, `agreement`,
  `unambiguous`, `conflicts[]`, `location` (segment, libellé, page).
* **SQLite** (`/data/correcteur.sqlite3`) : `dictionaries`, `entries`, `settings`.
  Aucun texte d'utilisateur n'y est stocké.
* **Tâches** : en mémoire, fichiers dans `/work/jobs/<id>` (0700), supprimés à
  l'expiration et au redémarrage.
* **Préférences personnelles** (dictionnaire personnel, règles ignorées, profil) :
  stockées dans le navigateur (`localStorage`) en l'absence d'authentification ;
  envoyées avec chaque requête, jamais conservées côté serveur.

## 3. Sécurité

Voir [SECURITY.md](SECURITY.md).

## 4. Déploiement

Voir [AIRGAP.md](AIRGAP.md) et `deploy/`.
