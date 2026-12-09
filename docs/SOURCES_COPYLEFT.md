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

## État au 2026-12-09 (collecte complète)

Collecte complète lancée depuis l'environnement de développement de la boucle autonome (réseau
filtré par un mandataire), à partir des nomenclatures des images (`dist/sbom`) :

- **417 sources jointes**, empreintes vérifiées (SHA-256 publiée, SHA-1 du dépôt Maven, ou
  empreinte calculée et consignée quand l'amont n'en publie aucune) ; 2,3 Go :
  - dépendances Python (28) et npm (36) ;
  - paquets source Debian des images (199) ;
  - archives Java : `-sources.jar` de Maven Central, identification des archives sans
    métadonnées par leur SHA-1 ; les dictionnaires de LanguageTool (`*-pos-dict`, `ga-dicts`,
    morfologik ukrainien et tatar de Crimée, grammardb biélorusse) n'ont pas de `-sources.jar` :
    ce sont des archives de données sans code compilé, jointes telles quelles (leur forme
    source) ; une archive vide (`listenablefuture`) est notée « sans objet » ;
- **3 sources manquantes** : `org.languagetool:languagetool-standalone`, `-commandline` et
  `-tools` 6.6. Maven Central ne publie pas de `-sources.jar` pour ces modules ; leur source est
  l'archive de l'étiquette `v6.6` du dépôt LanguageTool sur GitHub, que le script télécharge,
  mais le mandataire de cet environnement refuse GitHub (HTTP 403, plusieurs essais).

Le critère P3 de `docs/RELEASE_CRITERIA.md` **n'est donc pas coché** : sur le poste de
publication (accès à GitHub), relancer `python3 scripts/export-sources.py <sbom> <sortie>`, qui
reprend sans retélécharger les fichiers vérifiés et joint l'archive amont ; l'étape `sources` de
`validate.sh --release` l'exige (`--strict`). Si la version finale ajoute des paquets Debian
(polices de l'image de l'API, commit `79abc3a70f`), la nomenclature régénérée par `--release` les
fait entrer dans la collecte.
