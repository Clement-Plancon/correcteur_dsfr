# Sources des composants sous licence copyleft

Le paquet hors ligne distribue des binaires de composants tiers sous licences copyleft (GPL,
LGPL, MPL, EPL). Ces licences imposent de fournir le code source correspondant, ou une offre
écrite de le fournir. Ce document recense, pour la version 1.0.0, les composants concernés et
leurs sources correspondantes exactes. Les nomenclatures (`sbom/` du paquet) donnent la version
de chaque composant.

## État au 2026-12-08

| Composant | Licence | Image | Source correspondante | Jointe au paquet |
|---|---|---|---|---|
| Grammalecte 2.3.0 et `services/grammalecte/server.py` | GPL-3.0-or-later (dictionnaire MPL-2.0) | `grammalecte` | archive officielle (empreinte dans le Dockerfile) et `server.py` | oui (`sources/`) |
| LanguageTool 6.6 (non modifié) | LGPL-2.1-or-later | `languagetool` | étiquette `v6.6` du dépôt `languagetool-org/languagetool` | **non** |
| Bibliothèques Java remplacées (`services/languagetool/bibliotheques.txt`) : Logback (EPL-1.0 / LGPL-2.1), client MariaDB (LGPL-2.1) ; autres sous Apache-2.0 / MIT | selon la bibliothèque | `languagetool` | archives `-sources.jar` de Maven Central, mêmes coordonnées et version | **non** |
| Bibliothèques Java d'origine de LanguageTool (LGPL, EPL, MPL selon la bibliothèque) | selon la bibliothèque | `languagetool` | archives `-sources.jar` de Maven Central (coordonnées dans `image-correcteur_languagetool_*.cdx.json`) | **non** |
| Paquets Debian 13 des images (OpenJDK, LibreOffice, Tesseract, Python, nginx, bibliothèques système) | GPL, LGPL, MPL… selon le paquet | toutes | paquets source Debian aux versions des SBOM (propriétés `debian:source`, `debian:source_version`), archivés sur `snapshot.debian.org` | **non** |
| llama.cpp (sources de llama-cpp-python 0.3.38) | MIT (non copyleft) | `ia` (facultatif) | — | sans objet |
| ldap3 2.9.1 | LGPL-3.0 | `api` | distribution source PyPI (`ldap3-2.9.1.tar.gz`) | **non** |

## Décision attendue du mainteneur (arbitrage)

Pour les composants marqués « non », deux voies conformes existent :

1. **Joindre les sources** au paquet ou à un paquet de sources distribué en même temps
   (préférable en contexte hors ligne : le destinataire ne peut pas aller les chercher). Taille
   estimée : plusieurs centaines de mégaoctets (dépôt LanguageTool, paquets source Debian).
2. **Offre écrite** valable au moins trois ans (LGPL-2.1 § 6 c, GPL-2.0 § 3 b), qui exige une
   adresse de contact du mainteneur. Aucune adresse n'est publiée à ce jour et aucune n'a été
   inventée.

Les sources n'ont pas pu être rassemblées depuis l'environnement de développement de la boucle
autonome (téléchargement depuis GitHub refusé par sa politique réseau). Le critère P3 de
`docs/RELEASE_CRITERIA.md` reste ouvert jusqu'à cette décision.
