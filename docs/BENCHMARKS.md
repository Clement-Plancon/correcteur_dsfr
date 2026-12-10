# Benchmarks

Toutes les valeurs de ce document sont **mesurées** avec `evaluation/benchmark.py`
et proviennent des fichiers `evaluation/results/dev.json`, `dev2.json`, `test.json` et `test2.json` ;
les tableaux sont produits par `evaluation/tableaux.py` à partir de ces fichiers.
Aucune valeur n'a été estimée ou recopiée d'une source externe.

## Objectifs et état

Cibles de recherche (orientation du 2026-12-09, elles ne bloquent plus la publication) :
**précision 0,95** et **rappel 0,90** sur le corpus de test. **Elles ne sont pas atteintes** :
le produit livré (configuration complète : LanguageTool, Grammalecte, moteur propre, politique)
obtient sur le test, mesure unique du 2026-12-09 après gel du moteur, une précision de 0,894 et
un rappel de 0,851 (0,842 et 0,808 sur les erreurs humaines réelles, 0,928 et 0,878 sur les
textes synthétiques) ; sur `test2` (erreurs humaines réelles, gelé avant le moteur propre),
0,755 et 0,748. Voir « Lecture des résultats ».

## Protocole

- **Deux origines de textes**, chacune partagée en développement (`dev`) et test :
  - **erreurs humaines réelles** (`corpus/{dev,test}/reel_wicopaco.txt`, étiquette
    `humain`) : phrases de Wikipédia avant correction par un contributeur, tirées de
    façon reproductible du corpus WiCoPaCo (Max et Wisniewski, LREC 2010 ; CC BY-SA),
    relues et complétées (toutes les fautes de la phrase sont annotées, pas seulement
    celle corrigée par le contributeur). Procédure, éléments écartés et motifs :
    `evaluation/corpus/reel/LISEZMOI.md`. 156 éléments en dev, 296 en test ;
  - **textes synthétiques** rédigés pour le projet (CC0-1.0) : 803 éléments en dev,
    429 en test.
- **Indépendance du test** : le corpus de test réel a été construit, relu et **gelé
  avant toute mesure** (empreinte SHA-256 dans `corpus/reel/LISEZMOI.md`), puis
  mesuré **une seule fois**, le 2026-12-07, après le gel de la politique et des règles.
  Le partage dev / test est fixé par l'empreinte de chaque phrase ; une phrase de dev
  trop proche d'une phrase de test est écartée. Le corpus de test synthétique est
  inchangé depuis sa mesure du 2026-12-05 ; aucune règle n'a été ajustée d'après lui.
- **Développement** : la politique (`orchestrator/policy.py`, P1 à P6) et les règles
  complémentaires (`orchestrator/regles.py`, R1 à R11) ont été conçues d'après les
  erreurs et faux positifs du seul corpus de développement.
- **Moteurs** : LanguageTool 6.6 (serveur HTTP, `pipelineCaching=true`, sans n-grammes),
  Grammalecte 2.3.0 (service du projet), dans leurs conteneurs de production (limites
  de ressources par défaut). Profil `standard`.
- **Détection** : une erreur de référence est détectée si un signalement de nature
  « erreur » recouvre son passage. Un signalement « erreur » ne recouvrant aucune erreur
  de référence est un **faux positif** (y compris un signalement « en cascade » sur le
  mot voisin d'une vraie erreur). Les suggestions « à vérifier » (noms propres
  inconnus, recommandations facultatives) ne sont pas des erreurs : elles ne comptent
  ni comme détection ni comme faux positif. Les suggestions de style sont comptées à part.
- **F0.5** privilégie la précision : un correcteur qui signale à tort des passages
  corrects érode la confiance plus vite qu'un oubli.
- **Machine** : 4 vCPU (Xeon 2,3 GHz), sans GPU, 16 Go.

Reproduire (pile démarrée) :

```bash
evaluation/benchmark-docker.sh --split test --perf --output /out/test.json
python3 evaluation/tableaux.py evaluation/results/test.json
```

(Hors conteneur, moteurs locaux : `cd backend && uv run python ../evaluation/benchmark.py --split test`.
Option `--sous-corpus reel|synthetique` pour une seule origine.)

Texte témoin sans faute (fausses alertes du moteur propre) : `cd backend && uv run python
../evaluation/texte_correct.py` applique le moteur propre à la documentation française du dépôt
(environ 25 000 mots), hors citations entre guillemets, code et tableaux ; chaque signalement est
une faute de la documentation ou une fausse alerte à corriger. Le contrôle a révélé des faux
positifs absents des corpus annotés (« ne les traite pas », « traits d'union insécables », « liste
de révocation ») ; au 2026-12-09 : 0 signalement.

## Résultats sur le corpus de test (évaluation finale)

Mesure unique du 2026-12-09, après le gel du moteur propre (version 16 des règles, commit
« G24, G25 ») : aucun réglage n'a suivi. Ancienne référence : `historique/test-2026-12-07.json`.

Corpus `test` : 725 éléments, 17031 mots, 1100 erreurs objectives, 97 éléments sans erreur ; mesure du 2026-12-09.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,805 | 0,790 | 0,798 | **0,802** | 210 | 231 | 12,33 | 9 | 0,774 | 0,927 | 52,2 ms |
| Grammalecte seul | 0,711 | 0,772 | 0,740 | **0,722** | 345 | 251 | 20,26 | 11 | 0,826 | 0,936 | 56,1 ms |
| Juxtaposition (sans fusion) | 0,634 | 0,875 | 0,735 | **0,671** | 555 | 138 | 32,59 | 16 | 0,789 | 0,928 | 63,8 ms |
| Fusion orchestrée | 0,712 | 0,874 | 0,785 | **0,740** | 388 | 139 | 22,78 | 16 | 0,822 | 0,946 | 63,0 ms |
| Configuration retenue (politique et règles) | 0,893 | 0,836 | 0,863 | **0,881** | 110 | 181 | 6,46 | 10 | 0,840 | 0,957 | 63,7 ms |
| Moteur propre seul | 0,946 | 0,206 | 0,339 | **0,551** | 13 | 873 | 0,76 | 2 | 0,934 | 0,938 | 2,3 ms |
| Configuration complète (avec moteur propre) | 0,894 | 0,851 | 0,872 | **0,885** | 111 | 164 | 6,52 | 12 | 0,848 | 0,959 | 64,9 ms |

Par origine des textes (erreurs humaines réelles, textes synthétiques) :

| Configuration | Origine | Éléments | Précision | Rappel | F1 | Faux positifs | Manqués |
|---|---|---|---|---|---|---|---|
| LanguageTool seul | reel | 296 | 0,661 | 0,794 | 0,721 | 174 | 88 |
| LanguageTool seul | synthetique | 429 | 0,936 | 0,787 | 0,856 | 36 | 143 |
| Grammalecte seul | reel | 296 | 0,566 | 0,780 | 0,656 | 255 | 94 |
| Grammalecte seul | synthetique | 429 | 0,852 | 0,767 | 0,807 | 90 | 157 |
| Juxtaposition (sans fusion) | reel | 296 | 0,457 | 0,845 | 0,593 | 429 | 66 |
| Juxtaposition (sans fusion) | synthetique | 429 | 0,827 | 0,893 | 0,859 | 126 | 72 |
| Fusion orchestrée | reel | 296 | 0,552 | 0,845 | 0,668 | 293 | 66 |
| Fusion orchestrée | synthetique | 429 | 0,863 | 0,891 | 0,877 | 95 | 73 |
| Configuration retenue (politique et règles) | reel | 296 | 0,845 | 0,803 | 0,824 | 63 | 84 |
| Configuration retenue (politique et règles) | synthetique | 429 | 0,925 | 0,856 | 0,889 | 47 | 97 |
| Moteur propre seul | reel | 296 | 0,902 | 0,087 | 0,158 | 4 | 390 |
| Moteur propre seul | synthetique | 429 | 0,955 | 0,282 | 0,436 | 9 | 483 |
| Configuration complète (avec moteur propre) | reel | 296 | 0,842 | 0,808 | 0,824 | 65 | 82 |
| Configuration complète (avec moteur propre) | synthetique | 429 | 0,928 | 0,878 | 0,902 | 46 | 82 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) | Détectées (Moteur propre seul) | Détectées (Configuration complète (avec moteur propre)) |
|---|---|---|---|---|---|---|---|---|
| conjugaison | 135 | 103 (0,76) | 106 (0,79) | 122 (0,90) | 122 (0,90) | 112 (0,83) | 42 (0,31) | 117 (0,87) |
| grammaire | 406 | 279 (0,69) | 256 (0,63) | 320 (0,79) | 319 (0,79) | 302 (0,74) | 135 (0,33) | 312 (0,77) |
| orthographe | 505 | 464 (0,92) | 444 (0,88) | 472 (0,93) | 472 (0,93) | 460 (0,91) | 50 (0,10) | 462 (0,91) |
| typographie | 54 | 23 (0,43) | 43 (0,80) | 48 (0,89) | 48 (0,89) | 45 (0,83) | 0 (0,00) | 45 (0,83) |

Style (facultatif), configuration retenue : 7 des 9 problèmes annotés couverts, 282 suggestions au total.

### Corpus test2 (erreurs humaines réelles, gelé avant le moteur propre)

`test2` a été relu et figé le 2026-12-09 avant tout développement du moteur propre (empreintes
dans `evaluation/corpus/reel/LISEZMOI.md`) ; il n'a servi qu'à cette mesure unique.

Corpus `test2` : 698 éléments, 19449 mots, 995 erreurs objectives, 0 éléments sans erreur ; mesure du 2026-12-09.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,518 | 0,678 | 0,588 | **0,544** | 628 | 320 | 32,29 | 0 | 0,758 | 0,920 | 55,5 ms |
| Grammalecte seul | 0,441 | 0,647 | 0,524 | **0,471** | 817 | 351 | 42,01 | 0 | 0,826 | 0,927 | 72,0 ms |
| Juxtaposition (sans fusion) | 0,346 | 0,768 | 0,477 | **0,389** | 1445 | 231 | 74,30 | 0 | 0,763 | 0,914 | 72,6 ms |
| Fusion orchestrée | 0,452 | 0,767 | 0,568 | **0,492** | 927 | 232 | 47,66 | 0 | 0,810 | 0,929 | 72,0 ms |
| Configuration retenue (politique et règles) | 0,756 | 0,734 | 0,745 | **0,752** | 235 | 265 | 12,08 | 0 | 0,822 | 0,936 | 68,3 ms |
| Moteur propre seul | 0,900 | 0,181 | 0,301 | **0,501** | 20 | 815 | 1,03 | 0 | 0,956 | 0,967 | 2,8 ms |
| Configuration complète (avec moteur propre) | 0,755 | 0,748 | 0,751 | **0,754** | 241 | 251 | 12,39 | 0 | 0,843 | 0,940 | 71,5 ms |

Par origine des textes (erreurs humaines réelles, textes synthétiques) :

| Configuration | Origine | Éléments | Précision | Rappel | F1 | Faux positifs | Manqués |
|---|---|---|---|---|---|---|---|
| LanguageTool seul | reel | 698 | 0,518 | 0,678 | 0,588 | 628 | 320 |
| Grammalecte seul | reel | 698 | 0,441 | 0,647 | 0,524 | 817 | 351 |
| Juxtaposition (sans fusion) | reel | 698 | 0,346 | 0,768 | 0,477 | 1445 | 231 |
| Fusion orchestrée | reel | 698 | 0,452 | 0,767 | 0,568 | 927 | 232 |
| Configuration retenue (politique et règles) | reel | 698 | 0,756 | 0,734 | 0,745 | 235 | 265 |
| Moteur propre seul | reel | 698 | 0,900 | 0,181 | 0,301 | 20 | 815 |
| Configuration complète (avec moteur propre) | reel | 698 | 0,755 | 0,748 | 0,751 | 241 | 251 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) | Détectées (Moteur propre seul) | Détectées (Configuration complète (avec moteur propre)) |
|---|---|---|---|---|---|---|---|---|
| conjugaison | 81 | 50 (0,62) | 41 (0,51) | 59 (0,73) | 59 (0,73) | 54 (0,67) | 18 (0,22) | 58 (0,72) |
| grammaire | 527 | 325 (0,62) | 276 (0,52) | 361 (0,69) | 361 (0,69) | 347 (0,66) | 158 (0,30) | 356 (0,68) |
| orthographe | 338 | 287 (0,85) | 287 (0,85) | 303 (0,90) | 302 (0,89) | 290 (0,86) | 4 (0,01) | 291 (0,86) |
| typographie | 49 | 13 (0,27) | 40 (0,82) | 41 (0,84) | 41 (0,84) | 39 (0,80) | 0 (0,00) | 39 (0,80) |

Style (facultatif), configuration retenue : 0 des 0 problèmes annotés couverts, 708 suggestions au total.

### Gain du moteur propre (critère M3)

| Corpus | Sans moteur propre (P / R / F0.5) | Avec moteur propre (P / R / F0.5) | Détections ajoutées | Faux positifs ajoutés | IC 95 % de la précision (avec) |
|---|---|---|---|---|---|
| test | 0,893 / 0,836 / 0,881 | 0,894 / 0,851 / 0,885 | +17 | +1 | [0,871 ; 0,912] |
| test2 | 0,756 / 0,734 / 0,752 | 0,755 / 0,748 / 0,754 | +14 | +6 | [0,726 ; 0,788] |

Le moteur propre ajoute des détections sur les deux corpus indépendants sans baisse de précision
au-delà de l'intervalle de confiance (variation de −0,001 à +0,001). Seul, il est plus précis sur
le développement (1,000) que sur ces corpus (0,946 sur test, 0,900 sur test2) : l'écart mesure
l'ajustement de ses règles au développement. Ses faux positifs en test2 se répartissent entre
13 règles (au plus 3 pour G1) ; ils ne sont pas corrigés, `test2` ne servant jamais au réglage.

## Résultats sur le corpus de développement

Corpus `dev` : 959 éléments, 10501 mots, 878 erreurs objectives, 124 éléments sans erreur ; mesure du 2026-12-09.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,806 | 0,782 | 0,794 | **0,801** | 165 | 191 | 15,71 | 13 | 0,786 | 0,911 | 55,6 ms |
| Grammalecte seul | 0,762 | 0,782 | 0,772 | **0,766** | 215 | 191 | 20,47 | 6 | 0,795 | 0,908 | 48,2 ms |
| Juxtaposition (sans fusion) | 0,668 | 0,870 | 0,756 | **0,700** | 380 | 114 | 36,19 | 16 | 0,783 | 0,900 | 56,1 ms |
| Fusion orchestrée | 0,748 | 0,870 | 0,805 | **0,770** | 257 | 114 | 24,47 | 16 | 0,811 | 0,915 | 59,3 ms |
| Configuration retenue (politique et règles) | 0,924 | 0,884 | 0,903 | **0,915** | 64 | 102 | 6,09 | 10 | 0,830 | 0,928 | 68,1 ms |
| Moteur propre seul | 1,000 | 0,294 | 0,454 | **0,675** | 0 | 620 | 0,00 | 0 | 0,961 | 0,973 | 1,1 ms |
| Configuration complète (avec moteur propre) | 0,937 | 0,933 | 0,935 | **0,936** | 55 | 59 | 5,24 | 10 | 0,839 | 0,930 | 67,2 ms |

Par origine des textes (erreurs humaines réelles, textes synthétiques) :

| Configuration | Origine | Éléments | Précision | Rappel | F1 | Faux positifs | Manqués |
|---|---|---|---|---|---|---|---|
| LanguageTool seul | reel | 156 | 0,592 | 0,804 | 0,682 | 122 | 43 |
| LanguageTool seul | synthetique | 803 | 0,922 | 0,775 | 0,842 | 43 | 148 |
| Grammalecte seul | reel | 156 | 0,527 | 0,809 | 0,638 | 160 | 42 |
| Grammalecte seul | synthetique | 803 | 0,902 | 0,774 | 0,833 | 55 | 149 |
| Juxtaposition (sans fusion) | reel | 156 | 0,397 | 0,846 | 0,541 | 282 | 34 |
| Juxtaposition (sans fusion) | synthetique | 803 | 0,855 | 0,878 | 0,867 | 98 | 80 |
| Fusion orchestrée | reel | 156 | 0,507 | 0,846 | 0,634 | 181 | 34 |
| Fusion orchestrée | synthetique | 803 | 0,884 | 0,878 | 0,881 | 76 | 80 |
| Configuration retenue (politique et règles) | reel | 156 | 0,873 | 0,814 | 0,842 | 26 | 41 |
| Configuration retenue (politique et règles) | synthetique | 803 | 0,940 | 0,907 | 0,923 | 38 | 61 |
| Moteur propre seul | reel | 156 | 1,000 | 0,096 | 0,174 | 0 | 199 |
| Moteur propre seul | synthetique | 803 | 1,000 | 0,360 | 0,530 | 0 | 421 |
| Configuration complète (avec moteur propre) | reel | 156 | 0,882 | 0,850 | 0,866 | 25 | 33 |
| Configuration complète (avec moteur propre) | synthetique | 803 | 0,955 | 0,961 | 0,958 | 30 | 26 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) | Détectées (Moteur propre seul) | Détectées (Configuration complète (avec moteur propre)) |
|---|---|---|---|---|---|---|---|---|
| conjugaison | 148 | 126 (0,85) | 133 (0,90) | 142 (0,96) | 142 (0,96) | 142 (0,96) | 46 (0,31) | 145 (0,98) |
| grammaire | 291 | 212 (0,73) | 187 (0,64) | 228 (0,78) | 228 (0,78) | 246 (0,85) | 154 (0,53) | 267 (0,92) |
| orthographe | 376 | 316 (0,84) | 309 (0,82) | 334 (0,89) | 334 (0,89) | 327 (0,87) | 57 (0,15) | 346 (0,92) |
| typographie | 63 | 33 (0,52) | 58 (0,92) | 60 (0,95) | 60 (0,95) | 61 (0,97) | 1 (0,02) | 61 (0,97) |

Style (facultatif), configuration retenue : 23 des 33 problèmes annotés couverts, 220 suggestions au total.

### Corpus dev2 (erreurs humaines réelles, développement du moteur propre)

Corpus `dev2` : 447 éléments, 12304 mots, 638 erreurs objectives, 0 éléments sans erreur ; mesure du 2026-12-09.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,487 | 0,572 | 0,526 | **0,502** | 385 | 273 | 31,29 | 0 | 0,732 | 0,929 | 54,4 ms |
| Grammalecte seul | 0,412 | 0,556 | 0,473 | **0,434** | 507 | 283 | 41,21 | 0 | 0,879 | 0,921 | 56,0 ms |
| Juxtaposition (sans fusion) | 0,325 | 0,672 | 0,438 | **0,362** | 892 | 209 | 72,50 | 0 | 0,758 | 0,925 | 62,3 ms |
| Fusion orchestrée | 0,432 | 0,672 | 0,526 | **0,465** | 565 | 209 | 45,92 | 0 | 0,849 | 0,942 | 63,2 ms |
| Configuration retenue (politique et règles) | 0,718 | 0,643 | 0,678 | **0,702** | 161 | 228 | 13,09 | 0 | 0,856 | 0,951 | 62,6 ms |
| Moteur propre seul | 0,994 | 0,252 | 0,403 | **0,626** | 1 | 477 | 0,08 | 0 | 0,925 | 0,950 | 2,8 ms |
| Configuration complète (avec moteur propre) | 0,743 | 0,696 | 0,718 | **0,733** | 154 | 194 | 12,52 | 0 | 0,869 | 0,957 | 64,9 ms |

Par origine des textes (erreurs humaines réelles, textes synthétiques) :

| Configuration | Origine | Éléments | Précision | Rappel | F1 | Faux positifs | Manqués |
|---|---|---|---|---|---|---|---|
| LanguageTool seul | reel | 447 | 0,487 | 0,572 | 0,526 | 385 | 273 |
| Grammalecte seul | reel | 447 | 0,412 | 0,556 | 0,473 | 507 | 283 |
| Juxtaposition (sans fusion) | reel | 447 | 0,325 | 0,672 | 0,438 | 892 | 209 |
| Fusion orchestrée | reel | 447 | 0,432 | 0,672 | 0,526 | 565 | 209 |
| Configuration retenue (politique et règles) | reel | 447 | 0,718 | 0,643 | 0,678 | 161 | 228 |
| Moteur propre seul | reel | 447 | 0,994 | 0,252 | 0,403 | 1 | 477 |
| Configuration complète (avec moteur propre) | reel | 447 | 0,743 | 0,696 | 0,718 | 154 | 194 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) | Détectées (Moteur propre seul) | Détectées (Configuration complète (avec moteur propre)) |
|---|---|---|---|---|---|---|---|---|
| conjugaison | 64 | 36 (0,56) | 37 (0,58) | 41 (0,64) | 41 (0,64) | 40 (0,62) | 17 (0,27) | 44 (0,69) |
| grammaire | 436 | 239 (0,55) | 216 (0,50) | 276 (0,63) | 276 (0,63) | 263 (0,60) | 144 (0,33) | 293 (0,67) |
| orthographe | 111 | 82 (0,74) | 82 (0,74) | 90 (0,81) | 90 (0,81) | 86 (0,77) | 0 (0,00) | 86 (0,77) |
| typographie | 27 | 8 (0,30) | 20 (0,74) | 22 (0,81) | 22 (0,81) | 21 (0,78) | 0 (0,00) | 21 (0,78) |

Style (facultatif), configuration retenue : 0 des 0 problèmes annotés couverts, 414 suggestions au total.

Moteur propre (ADR 0018) : « Moteur propre seul » mesure le moteur linguistique du projet sans
LanguageTool ni Grammalecte ; « Configuration complète » l'ajoute à la configuration retenue :
c'est le produit livré (moteur propre activé par défaut).

Gel du 2026-12-09 (anciennes références `historique/dev-2026-12-09-g22.json` et
`historique/dev2-moteur-propre-2026-12-09.json`) :

- règles G23 (« ou/où » d'interrogation indirecte, « c'est/s'est », « mais/mes », accord de
  « quel » attribut), G24 (subjonctif imposé par « il faut que », « bien que »…), G25 (impératif
  sans « s », locutions figées : « à jeun », « jeu d'échecs », « plus tôt que prévu », « quel que
  soit ») ; G16 « et/est » étendu aux subordonnées ; G10 et G15 tolèrent adverbes et pronoms
  intercalés ;
- arbitrage entre les trois moteurs : politique P9 (un signalement d'accord collé à une erreur sûre
  — confirmée par le moteur propre, ou homophone grammatical confirmé par deux moteurs — en est la
  conséquence et est retiré), signalements du moteur propre exemptés de P2, fusion insensible aux
  variantes d'apostrophe et d'espace (« s’est » et « s'est » : un seul signalement, deux sources) ;
- effet sur dev : configuration complète précision 0,927 → 0,937, rappel 0,920 → 0,933, faux
  positifs 64 → 55 ; dev2 : précision 0,739 → 0,743, rappel 0,688 → 0,696, faux positifs
  155 → 154. Les règles G24 et G25 n'ajoutent aucune détection sur dev2 : leur apport mesuré sur
  dev est optimiste.

Les mesures intermédiaires de mise au point utilisent l'option `--cache-moteurs` de
`benchmark.py` (réponses brutes de LanguageTool et Grammalecte mémorisées, fusion, politique et
moteur propre rejoués) ; les fichiers de référence ci-dessus sont mesurés sans cache.

## Lecture des résultats

1. **Les cibles (précision 0,95, rappel 0,90) ne sont pas atteintes.** Sur le test, le
   produit livré obtient 0,894 et 0,851 ; l'écart est le plus grand sur les erreurs humaines
   réelles (0,842 et 0,808 ; 0,755 et 0,748 sur `test2`).
2. **Sur des textes réels, aucun moteur seul n'est fiable** : LanguageTool seul a une
   précision de 0,661 sur le test réel (174 faux positifs pour 296 phrases),
   Grammalecte seul 0,566. Les faux positifs portent surtout sur des noms propres,
   des sigles et des mots étrangers inconnus des dictionnaires.
3. **La politique est l'apport principal** sur les textes réels : de la fusion à la
   configuration retenue, les faux positifs du test réel passent de 293 à 63, pour un
   rappel de 0,845 à 0,803 (18 erreurs de moins détectées sur 427). Les mots inconnus
   à majuscule restent signalés, comme suggestions « à vérifier ».
4. **Les règles complémentaires R1 à R11 ne se généralisent pas** : elles ajoutent
   21 détections sur le développement (rappel 0,861 → 0,885 ;
   `dev_sans_regles.json`, `benchmark.py --sans-regles`, contre `dev.json`)
   mais aucune de plus sur le test synthétique : 95 erreurs manquées, autant que le
   2026-12-05 avec la seule politique P1/P2 (mesure du 2026-12-07). Elles visent des tournures précises relevées dans
   le développement ; leur gain mesuré sur dev est donc optimiste. Elles sont
   conservées : aucun faux positif ne leur est imputable, ni en développement ni en test
   (champ `false_positives` des fichiers de résultats).
5. **Écart dev / test** : précision 0,937 et rappel 0,933 sur le développement contre
   0,894 et 0,851 sur le test (produit livré). Cet écart mesure la part d'ajustement au développement ;
   seuls les chiffres du test décrivent le comportement attendu.
6. **Erreurs manquées** : surtout des homophones grammaticaux (et/est, ou/où, ces/ses,
   a/à en contexte ambigu), des accords à distance et des fautes de mots existants
   (« tache » pour « tâche ») ; les moteurs à règles ne les repèrent que dans des
   contextes typiques. Les données n-grammes de LanguageTool n'en ont détecté aucune de
   plus sur le développement (ADR 0006).

## Performances

Temps d'analyse complet (deux moteurs, fusion, politique et règles), texte du corpus de
test concaténé (mesure du 2026-12-07, `historique/test-2026-12-07.json`, champ `performance`) :

| Caractères | Durée |
|---|---|
| 1000 | 0,168 s |
| 10000 | 1,054 s |
| 50000 | 2,305 s |
| 200000 | 19,173 s |

Le texte concaténé comprend désormais les phrases encyclopédiques du corpus réel : il
n'est pas comparable à celui de la mesure du 2026-12-05 (9,5 s pour 200 000 caractères,
`evaluation/results/historique/test-2026-12-05.json`).
Un profilage de l'analyse de 200 000 caractères (`cProfile`) attribue moins de 0,5 s au
traitement de l'API (fusion, politique, règles) ; le reste est le temps de réponse des
moteurs.

Coût du moteur propre (critère M5, `evaluation/moteur_propre_cout.py`,
`evaluation/results/moteur_propre_cout.json`, version 16 des règles, mesure du 2026-12-09) sur
un serveur sans GPU (4 cœurs Intel Xeon 2,3 GHz, Python 3.13) : démarrage (lexique, étiqueteur,
classifieur) 0,36 s ; 105 000 caractères analysés par seconde sur un cœur (dev et dev2, 142 756
caractères en 1,4 s) ; 78 Mo de mémoire supplémentaire. Le moteur propre représente moins de 5 %
de la latence médiane de la configuration complète (2 à 3 ms par phrase contre 60 à 70 ms).

Charge multi-utilisateur et dimensionnement : voir
[ADMINISTRATION.md](ADMINISTRATION.md#mesure-de-charge) (`evaluation/results/charge.json`).

## Reconnaissance de caractères (OCR)

Mesure : `cd backend && uv run python ../evaluation/ocr_benchmark.py --tessdata-best … --onnxtr-python …
--onnxtr-models …`, résultats dans `evaluation/results/ocr.json` (2026-12-07). Le corpus compte
28 pages A4 de synthèse à 300 ppp, tirées des phrases du corpus de développement : 4 polices et
7 états (propre, numérisation bruitée et compressée, basse résolution, petite police, page
inclinée, éclairage irrégulier, page pivotée d'un quart de tour). Les durées sont mesurées sur
un fil d'exécution.

| Moteur et modèle | Taille | CER | CER normalisé | WER | s/page |
|---|---|---|---|---|---|
| Tesseract 5, `fra` fast (paquet Debian), avec prétraitement — **défaut** | 1,1 Mo | 0,0091 | 0,0053 | 0,0314 | 4,17 |
| Tesseract 5, `fra` fast, sans prétraitement | 1,1 Mo | 0,1800 | 0,1767 | 0,2192 | 2,37 |
| Tesseract 5, `fra` best, avec prétraitement | 4,0 Mo | 0,0089 | 0,0062 | 0,0233 | 5,16 |
| OnnxTR (docTR) db_resnet50 + crnn_vgg16_bn | 164 Mo | 0,0146 | 0,0077 | 0,0802 | 9,22 |
| OnnxTR (docTR) db_resnet50 + parseq multilingue | 198 Mo | 0,0234 | 0,0174 | 0,1064 | 47,05 |

Lecture :
- Le prétraitement est l'apport principal. Sur les pages inclinées, à éclairage irrégulier ou
  pivotées, le CER normalisé passe de 0,37–0,60 à moins de 0,01. Sur les pages droites, rien ne change.
- Le modèle `best` lit mieux les mots (WER 0,023 contre 0,031) pour un CER équivalent, au prix
  de 24 % de temps en plus. Il est proposé en option (`deploy/docker-compose.ocr-best.yml`).
- Les modèles OnnxTR ne font pas mieux que Tesseract : leur alphabet ne contient ni « ’ », ni
  « « » », ni « œ ». Par rapport au modèle par défaut
  (`fast`), ils sont aussi 2 à 11 fois plus lents et 150 à 180 fois plus lourds.
  Ils ne sont pas retenus (ADR 0015).
- Les durées sont indicatives : elles ont été mesurées sur une machine virtuelle à 4 vCPU
  partagés, pendant que d'autres calculs tournaient. Seul leur ordre de grandeur est significatif.
- Limites : les pages sont synthétiques et dactylographiées. Il n'y a ni écriture manuscrite,
  ni tableau complexe, ni vraie numérisation. Ces chiffres ne remplacent pas une mesure sur
  les documents de l'organisation.

## Relecture par modèle de langue (facultative)

Banc : `evaluation/llm_benchmark.py`. Il relit chaque élément du corpus `dev` avec un serveur
llama.cpp local (température 0, mêmes invite et garde-fous que l'API :
`backend/correcteur/relecture.py`), puis compare cinq configurations aux annotations :
moteurs seuls, modèle seul, union, moteurs filtrés (signalement conservé si le modèle le
corrige aussi) et moteurs reclassés (suggestion retenue par le modèle placée en tête). Les
signalements des moteurs proviennent de `benchmark.py --signalements`. Les réponses sont mises
en cache par modèle, version d'invite et texte.

```bash
cd backend && uv run python ../evaluation/benchmark.py --split dev --signalements S.json
uv run python ../evaluation/llm_benchmark.py --signalements S.json --modele Qwen3-4B-Q4_K_M --cache C.jsonl --output R.json
```

Résultats (2026-12-07) : `evaluation/results/llm-dev-qwen3-4b.json` (959 éléments),
`llm-dev-{qwen3-4b,lucie-7b,mistral-7b}-ech4.json` (un élément sur quatre, 240 éléments) et
`llm-dev-*-style.json` (mode style). Tableaux et décision : `docs/adr/0008-ia-locale.md`.

En bref, avec Qwen3-4B sur tout le corpus `dev` :
- reclassement : 1ʳᵉ suggestion exacte 0,817 → 0,889, précision et rappel inchangés ;
- union : rappel 0,885 → 0,941, précision 0,910 → 0,891, éléments corrects signalés à tort
  10 → 20 ; d'où des propositions présentées à part et validées une à une ;
- modèle seul : précision 0,956, rappel 0,673 ;
- style : aucun des trois modèles ne fait mieux que les moteurs, et tous modifient des
  phrases sans erreur (de 30 à 159 modifications) ; mode non proposé.

Limites : 959 éléments (240 pour la comparaison des modèles) ; durées mesurées sur une machine
partagée, indicatives ; modèles quantifiés en 4 bits ; un seul jeu d'invites par mode.

## Fiabilité par niveau d'accord des moteurs

Part des signalements d'erreur qui couvrent une erreur attendue, selon l'accord des moteurs
(configuration `optimisee`, 2026-12-07 ; `evaluation/results/fiabilite-dev.json` et
`fiabilite-test.json`). L'interface affiche ce niveau sur chaque signalement : « Étayé » pour
un accord des moteurs, « À vérifier » pour un seul moteur ou un désaccord. Aucun signalement
n'est retiré ni déplacé : les mesures globales sont inchangées.

| Niveau | dev : justes / faux | dev : précision | test : justes / faux | test : précision |
|---|---|---|---|---|
| unanime (« Étayé ») | 559 / 24 | 0,959 | 695 / 41 | 0,944 |
| divergent (« À vérifier ») | 24 / 4 | 0,857 | 41 / 6 | 0,872 |
| unique (« À vérifier ») | 223 / 49 | 0,820 | 208 / 97 | 0,682 |

## Classement des variantes par modèle masqué (étudié, non intégré)

Expérience du 2026-12-07 (ADR 0016) : CamemBERT juge en contexte les homophones grammaticaux
et les déterminants (`evaluation/mlm_candidats.py`, `evaluation/mlm_benchmark.py`). Seuil choisi
sur une moitié du `dev`, vérifié sur l'autre, puis `test` mesuré une seule fois.

| Corpus | Signalements | P | R | TP | FP | Exactitude top 1 |
|---|---|---|---|---|---|---|
| dev, moitié B (validation) | moteurs | 0,923 | 0,867 | — | 32 | 0,793 |
| dev, moitié B (validation) | + ajout, reclassement | 0,925 | 0,885 | — | 32 | 0,802 |
| test | moteurs | 0,865 | 0,840 | 924 | 144 | 0,819 |
| test | + ajout | 0,865 | 0,848 | 933 | 146 | 0,821 |

Sources : `evaluation/results/mlm-dev.json`, `mlm-test.json` ; version écartée (toutes les
flexions, nuisible) : `mlm-dev-toutes-variantes.json` ; coût : `mlm-cout.json` (de l'ordre de
14 minutes pour 200 000 caractères sur 4 vCPU en mode restreint, extrapolé). Gain réel mais
faible, coût trop élevé : non intégré.

## Accord sujet-verbe par analyse en dépendances (étudié, non retenu)

ADR 0017 : sur la moitié B du `dev` (validation), +3 détections justes et +4 faux positifs
(précision 0,923 → 0,915) ; méthode écartée, `test` non mesuré
(`evaluation/results/accords-dev.json`).

## Limites de l'évaluation

- Le corpus **réel** provient d'une seule source (corrections de Wikipédia,
  WiCoPaCo) : registre encyclopédique, riche en noms propres et en mots étrangers ;
  une seule erreur annotée par phrase au départ, complétée à la relecture. Il ne
  représente ni le courrier administratif ni les fautes de saisie rapide.
- Le corpus **synthétique** a été rédigé pour le projet : il ne reflète pas la
  distribution réelle des fautes d'un service.
- Les rédacteurs et relecteurs des corpus sont des modèles de langage : des erreurs
  d'annotation subsistent probablement (une erreur d'annotation compte comme un faux
  positif ou un oubli).
- Données n-grammes : mesurées sur le corpus de développement (ADR 0006,
  `evaluation/results/dev_ngrams.json`), non retenues par défaut. Versions plus récentes
  de LanguageTool : ADR 0011 (`dev_lt69.json`). IA locale : ADR 0008.

## Orthographe traditionnelle et rectifiée

Mesure : `SCRIPT=variantes.py evaluation/benchmark-docker.sh --output /out/variantes.json`,
30 paires traditionnelle / rectifiée en contexte (`evaluation/corpus/variantes/paires.tsv`),
résultats dans `evaluation/results/variantes.json` (2026-12-05). Nombre de formes signalées
comme erreur, sur 30 :

| Option | Formes traditionnelles signalées | Formes rectifiées signalées |
|---|---|---|
| Toutes variantes acceptées | 0 | 0 |
| Orthographe classique | 0 | 22 |
| Orthographe rectifiée (1990) | 26 | 0 |

Toutes les détections viennent de Grammalecte : LanguageTool accepte les deux graphies
quelle que soit l'option. Aucune forme de la variante choisie n'est signalée à tort.
Formes non signalées : voir `docs/LIMITATIONS.md`.
