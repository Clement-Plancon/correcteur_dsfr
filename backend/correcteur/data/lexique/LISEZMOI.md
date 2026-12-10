# Lexique morphologique du moteur propre

`lexique-fr.tsv.gz` : formes fléchies du français avec lemme, étiquettes morphologiques,
nombre d'occurrences et sous-dictionnaire. 515 609 entrées.

- **Source** : « Lexique des formes fléchies du français », version 7.7, Grammalecte / Dicollecte
  (Olivier R.), https://grammalecte.net/dic/lexique-grammalecte-fr-v7.7.zip
  (SHA-256 de l'archive : `bdccf2065e252010253171000a38de84581407896b6bc60aca7d4d69dab7e4d2`).
- **Licence** : Mozilla Public License 2.0 (https://mozilla.org/MPL/2.0/). Ce fichier est une
  modification du fichier source : seules les colonnes forme, lemme, étiquettes, total des
  occurrences et sous-dictionnaire sont gardées, les doublons retirés, les lignes triées. Il reste
  sous MPL-2.0. Sa forme compressée est sa forme source : il est lisible avec `zcat`.
- **Reproduction** : `scripts/lexique-deriver.py ARCHIVE` (résultat identique octet pour octet).
- **Usage** : lu par `correcteur/linguistique/lexique.py` (code du projet, EUPL-1.2), converti
  en base SQLite au premier usage (`lexique-fr.sqlite`, non versionné). Le code de Grammalecte
  (GPL) n'est ni importé ni nécessaire.
