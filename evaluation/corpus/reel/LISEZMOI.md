# Corpus d'erreurs humaines réelles (WiCoPaCo)

## Origine et licence

Les phrases proviennent de **WiCoPaCo** (*Wikipedia Correction and Paraphrase Corpus*),
constitué au LIMSI-CNRS à partir de l'historique des révisions de Wikipédia en français :

> Aurélien Max et Guillaume Wisniewski, « Mining Naturally-occurring Corrections and
> Paraphrases from Wikipedia's Revision History », *LREC 2010*.

Jeux utilisés : `wicopaco_phrases` (paires de phrases avant et après correction) et
`wicopaco_mots` (paires de mots avec leur type, `non_word_error` ou `real_word_error`),
diffusés par le CNRS. Le texte provient de Wikipédia et reste sous licence **CC BY-SA**
(attribution : contributeurs de Wikipédia en français). Les fichiers `reel_wicopaco.txt`,
`relecture_*.tsv` et le présent document sont diffusés sous la même licence ; ils sont
distincts du reste du corpus (données synthétiques, CC0-1.0).

Ces erreurs ont été commises par de vraies personnes, dans de vrais textes, et corrigées par
d'autres contributeurs. Elles complètent les données synthétiques rédigées pour le projet.

## Procédure

1. **Extraction reproductible** : `evaluation/wicopaco.py` (voir sa documentation) retient les
   paires de phrases qui ne diffèrent que par un mot présent dans la liste de corrections
   orthographiques validée de WiCoPaCo. Il normalise les artefacts de tokenisation, exclut les
   phrases douteuses et partage les candidats entre dev et test selon l'empreinte de la phrase.
   Il en tire ensuite 1 200 par partie, de façon stable.
2. **Relecture manuelle** (`relecture_{dev,test}.tsv`) de chaque candidat, dans l'ordre :
   - **écarté** (X, avec motif) si la « correction » n'en est pas une objectivement :
     - changement de temps ou de sens, correction factuelle, nom propre ou titre ;
     - les deux graphies admises, y compris l'orthographe rectifiée de 1990 ;
     - accord ou nombre ambigu ;
     - fragment, vandalisme, texte étranger ou artefact ;
   - **gardé** (K) sinon. Toutes les autres erreurs objectives de la phrase sont alors annotées :
     - accents sur les capitales, ligatures, élisions ;
     - accords, conjugaison, espaces des nombres, ordinaux ;
     - les artefacts de tokenisation sont corrigés à la main (apostrophe perdue, espace parasite).

     Les corrections admettent plusieurs formes lorsque l'usage le permet (`abîme||abime`).
     Les conventions discutables ne sont pas annotées (majuscules de prestige, par exemple) :
     un signalement sur ces points compte comme un faux positif. L'espace ordinaire entre
     un nombre et son unité abrégée est annotée, comme dans le corpus synthétique.
3. **Construction** : `evaluation/reel_construire.py` valide chaque annotation et écrit
   `corpus/{dev,test}/reel_wicopaco.txt` (domaine `encyclopedie`, étiquette `humain`,
   plus `multi` si la phrase contient plusieurs erreurs). Il vérifie aussi qu'aucune phrase
   n'apparaît dans les deux parties sous deux révisions différentes. Un élément dev de ce type a
   été écarté (dev n° 190).

La partie **test** a été relue et figée **avant toute mesure**, sans consulter la sortie des
moteurs. Elle ne sert jamais à ajuster les règles ; seule la partie **dev** y sert.

## Contenu figé

| Partie | Candidats relus | Gardés | Écartés | Erreurs annotées |
|---|---|---|---|---|
| test | 410 (n° 1 à 410) | 296 | 114 | 421 |
| dev | 240 (n° 1 à 240) | 156 | 84 | 218 |

Empreinte SHA-256 de `corpus/test/reel_wicopaco.txt` au gel : `72a82f06d24ec9fe6772f3bd2d55a51eb92d6a358511ac4801e0355816a72012`.

**Harmonisation avant la première mesure du test (7 décembre 2026)** : deux conventions du corpus
synthétique, constatées lors des réglages sur dev, ont été appliquées aux deux parties réelles.
Le test n'avait alors jamais été mesuré.
- L'espace ordinaire entre un nombre et son unité abrégée est une faute de typographie ;
  l'insécable est attendue (« 5~km », « 30~% »). Six annotations au total.
- L'ordinal en exposant est accepté au même titre que l'abréviation (« XVIIe » ou « XVIIᵉ »).

## Limites

- La relecture est celle d'une seule personne : quelques erreurs non annotées ou des
  décisions discutables peuvent subsister. Un faux positif sur une telle erreur pénalise la
  précision mesurée. Tout signalement corrigé est consigné ici avec sa date.
- Style encyclopédique : beaucoup de noms propres et de termes techniques, peu de dialogue.

## Corpus `test2` et `dev2` (2026-12-09, ADR 0018)

Constitués **avant** le développement du moteur linguistique propre, pour le mesurer sur des
données qu'aucune règle n'a vues.

- **Candidats** :
  - `test2_ortho` : candidats n° 411 à 710 de la partie test de `wicopaco.py`, jamais relus
    jusque-là ;
  - `test2_gram` et `dev2_gram` : `wicopaco_grammaire.py` (graine 20261209). Il retient les fautes
    « réelles », où les deux mots existent dans le lexique : formes d'un même lemme (accord,
    conjugaison, participe ou infinitif) ou homophones grammaticaux (au plus un tiers). Ces fautes
    sont invisibles pour un simple vérificateur d'orthographe.
- **Relecture** : cinq lots de 300 relus par des relecteurs distincts. Chaque relecteur suit le
  protocole ci-dessus et n'a accès à aucune sortie de moteur ; les décisions et les motifs sont
  dans `relecture_{test2_ortho,test2_gram,dev2_gram}.tsv`. Une relecture par lot : les limites
  ci-dessous s'appliquent.
- **Fuites** : trois éléments de `dev2` (n° 58, 306, 431) étaient d'autres révisions de phrases de
  `test2`. Ils ont été écartés de `dev2`, et `reel_construire.py` vérifie désormais l'absence de
  fuite entre `dev`/`dev2` et `test`/`test2`.

| Partie | Relus | Gardés | Écartés | Erreurs annotées |
|---|---|---|---|---|
| test2 (orthographe) | 300 | 234 | 66 | voir le banc |
| test2 (grammaire) | 600 | 464 | 136 | voir le banc |
| dev2 (grammaire) | 600 | 447 | 153 | voir le banc |

Empreintes SHA-256 au gel (2026-12-09) :
- `corpus/test2/reel_wicopaco_gram.txt` : `26fa6aa6169c57c536bdf68e31e4abdf3864210ccb78f2437b377ebf53d7bba0`
- `corpus/test2/reel_wicopaco_ortho.txt` : `fdc044677f55473dedff3d0ecc9ea469876b5ce0e9d45962812586ffac592d07`

Le développeur du moteur a vu cinq candidats grammaticaux de `test2` (les cinq premières lignes
du fichier de candidats) lors du contrôle de l'extraction, avant la relecture. Aucune règle ne
vise ces phrases.
