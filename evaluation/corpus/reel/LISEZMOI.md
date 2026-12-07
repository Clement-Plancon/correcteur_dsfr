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
     Les conventions discutables ne sont pas annotées : majuscules de prestige, NBSP devant
     les unités. Un signalement sur ces points compte donc comme un faux positif.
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

Empreinte SHA-256 de `corpus/test/reel_wicopaco.txt` au gel : `4374cc71c009c364c04346ffef5e9dd55a4f423df112f1b5c673c83b04f5dca4`.

## Limites

- La relecture est celle d'une seule personne : quelques erreurs non annotées ou des
  décisions discutables peuvent subsister. Un faux positif sur une telle erreur pénalise la
  précision mesurée. Tout signalement corrigé est consigné ici avec sa date.
- Style encyclopédique : beaucoup de noms propres et de termes techniques, peu de dialogue.
