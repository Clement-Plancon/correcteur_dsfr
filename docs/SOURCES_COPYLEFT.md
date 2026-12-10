# Sources correspondantes des composants tiers

Le paquet hors ligne distribue des binaires de composants tiers, dont certains sous licences
copyleft (GPL, LGPL, MPL, EPL) qui imposent de fournir le code source correspondant. Le projet
retient la voie la plus sûre en contexte hors ligne : un **paquet de sources séparé**, distribué
en même temps que le paquet hors ligne, et non une offre écrite (qui exigerait une adresse de
contact du mainteneur, aucune n'étant publiée ; aucune n'a été inventée).

## Production

```bash
scripts/sbom.sh dist/sbom
```

```bash
python3 scripts/export-sources.py dist/sbom dist/sources --strict --archive dist/correcteur-VERSION-sources.tar
```

`scripts/export-sources.py` lit les nomenclatures (CycloneDX) et joint **toutes** les sources,
quelle que soit la licence : une classification erronée ne peut donc pas faire manquer une source
due. Chaque fichier est vérifié par l'empreinte publiée par le dépôt d'origine ; le paquet
contient `MANIFESTE.md`, `MANIFESTE.json` (composant, version, licence, fichiers, état) et
`SHA256SUMS`. La validation de publication (`scripts/validate.sh --release`, étape `sources`)
l'exécute en mode strict : **une source manquante bloque la publication**. Le répertoire peut être
conservé entre deux essais (`VALIDATION_SOURCES=…`) : les fichiers déjà vérifiés ne sont pas
retéléchargés.

| Origine | Source jointe | Dépôt | Vérification |
|---|---|---|---|
| Paquets Debian 13 des images (OpenJDK, LibreOffice, Tesseract, Python, nginx, bibliothèques) | paquet source exact (`.dsc`, archives amont et Debian) à la version des images | deb.debian.org, sinon snapshot.debian.org | SHA-1 du dépôt |
| LanguageTool 6.6 (modules `org.languagetool`) et bibliothèques Java | `-sources.jar` aux mêmes coordonnées Maven ; archives sans métadonnées identifiées par leur SHA-1 (recherche Maven Central) | Maven Central | SHA-1 du dépôt |
| Dépendances Python de l'API (dont ldap3, LGPL-3.0) | distribution source (sdist) | PyPI | SHA-256 publié |
| Dépendances npm livrées dans l'interface | archive du registre | registre npm | intégrité SHA-512 |
| Grammalecte 2.3.0 et `services/grammalecte/server.py` | archive officielle et script | `services/grammalecte/vendor/` | empreinte du Dockerfile |
| Le correcteur (API, interface, scripts de construction du lexique et des modèles) | archive git de la révision publiée | dépôt du projet | — |

## Obligations par licence

| Licence | Composants concernés (exemples) | Obligations lors de la redistribution | Comment le projet s'y conforme |
|---|---|---|---|
| GPL-3.0-or-later | Grammalecte et son service ; paquets Debian sous GPL (outils de base) | Source correspondante complète (y compris scripts de construction) par le même moyen ou un moyen équivalent (§ 6 a/b/d) ; texte de la licence ; pas de restriction supplémentaire. Grammalecte tourne dans un conteneur séparé : il n'est pas lié à l'API (pas d'œuvre combinée). | Archive Grammalecte et `server.py` (paquet hors ligne `sources/` et paquet de sources) ; paquets source Debian ; licences dans `/usr/share/doc/*/copyright` des images et `THIRD_PARTY_LICENSES.md`. |
| GPL-2.0 | paquets Debian sous GPL-2.0 | Source correspondante complète accompagnant les binaires, ou offre écrite valable 3 ans (§ 3 a/b). | Paquets source Debian joints (§ 3 a). |
| LGPL-2.1-or-later | LanguageTool, client MariaDB, Logback (double licence), bibliothèques Debian (glibc…) | Source de la bibliothèque et de ses modifications (§ 6) ; possibilité pour l'utilisateur de remplacer la bibliothèque par une version modifiée ; texte de la licence. | Sources Maven / Debian jointes ; LanguageTool et ses bibliothèques sont des `.jar` non modifiés, remplaçables dans l'image (`/opt/languagetool`) ; liste des bibliothèques remplacées dans `services/languagetool/bibliotheques.txt`. |
| LGPL-3.0 | ldap3 | Comme ci-dessus ; installation d'une version modifiée possible (§ 4 d, e). | sdist joint ; module Python remplaçable dans l'environnement de l'API. |
| MPL-2.0 | dictionnaire Grammalecte (Dicollecte) et lexique dérivé `lexique-fr.sqlite` ; LibreOffice ; pikepdf ; certifi | Source des fichiers couverts disponible par un moyen raisonnable (§ 3.2) ; avis de licence conservés ; fichiers modifiés restent sous MPL. | Archive Grammalecte (dictionnaire d'origine) et scripts de dérivation (`scripts/construire-lexique.py`) dans l'archive du correcteur ; sources Debian, sdist. |
| EPL-1.0 / EPL-2.0 | Logback (double licence), bibliothèques Java | Code source disponible par un moyen raisonnable, avis conservés (§ 3). | `-sources.jar` joints. |
| CC BY-SA 4.0 | modèles du moteur propre (étiqueteur, classifieur de confusions), dérivés d'UD French-GSD et de WiCoPaCo | Attribution, indication des modifications, adaptation sous la même licence ; pas de restriction technique. | Modèles distribués sous CC BY-SA 4.0 (`backend/correcteur/data/modeles/LISEZMOI.md`), scripts d'entraînement publiés. |
| Apache-2.0, MIT, BSD, ISC | majorité des dépendances Python et npm, Tesseract, llama.cpp | Avis de licence et, pour Apache-2.0, fichier NOTICE conservés ; pas d'obligation de source. | `THIRD_PARTY_LICENSES.md`, licences présentes dans les images ; sources jointes malgré tout. |

## État au 2026-12-10 (collecte complète, critère P3 atteint)

Collecte produite par l'étape `sources` de `scripts/validate.sh --release` (commit `d5475c7`),
à partir des nomenclatures du paquet `correcteur-1.0.0` (`MANIFESTE.md` du paquet des sources) :

- **415 composants**, **414 sources jointes**, **0 manquante** ; empreintes vérifiées (SHA-256
  publiée, SHA-1 du dépôt Maven, ou empreinte calculée et consignée quand l'amont n'en publie
  aucune) ; archive `correcteur-1.0.0-sources.tar` de 2,36 Go :
  - paquets source Debian des images (203) ;
  - archives Java (145) : `-sources.jar` de Maven Central, identification des archives sans
    métadonnées par leur SHA-1 ; les dictionnaires de LanguageTool (`*-pos-dict`, `ga-dicts`,
    morfologik ukrainien et tatar de Crimée, grammardb biélorusse) n'ont pas de `-sources.jar` :
    ce sont des archives de données sans code compilé, jointes telles quelles (leur forme source) ;
  - dépendances npm (36) et Python (28) ;
  - projet (2) : Grammalecte et son service, et l'archive du code source du correcteur ;
- **1 composant « sans objet »** : `listenablefuture`, archive Maven vide (aucun code).

Les trois modules LanguageTool sans `-sources.jar` sur Maven Central (`languagetool-standalone`,
`-commandline`, `-tools`), dont la source n'était accessible que sur GitHub (refusé par le
mandataire de l'environnement de développement), **ne sont plus livrés** : l'image ne garde que
le serveur HTTP et les bibliothèques de son `Class-Path` (vérifié à la construction ; voir
`CHANGELOG.md`). Le critère P3 de `docs/RELEASE_CRITERIA.md` est coché.

Reprise : `python3 scripts/export-sources.py <sbom> <sortie> --strict --archive <tar>` reprend
sans retélécharger les fichiers vérifiés ni réinterroger les métadonnées déjà obtenues
(`<sortie>/.metadonnees.json`) ; l'archive ne contient que les fichiers du manifeste.
