# Benchmarks

Toutes les valeurs de ce document sont **mesurées** avec `evaluation/benchmark.py`
et proviennent des fichiers `evaluation/results/dev.json` et `evaluation/results/test.json` ;
les tableaux sont produits par `evaluation/tableaux.py` à partir de ces fichiers.
Aucune valeur n'a été estimée ou recopiée d'une source externe.

## Objectifs et état

Objectifs fixés pour la configuration retenue : **précision 0,95** et **rappel 0,90**
sur le corpus de test. **Ils ne sont pas atteints** : précision 0,865 et rappel 0,840
sur l'ensemble du test du 2026-12-07 (0,794 et 0,810 sur les erreurs humaines réelles,
0,915 et 0,859 sur les textes synthétiques). Voir « Lecture des résultats ».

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

Corpus `test` : 725 éléments, 17031 mots, 1100 erreurs objectives, 97 éléments sans erreur ; mesure du 2026-12-07.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,805 | 0,790 | 0,798 | **0,802** | 210 | 231 | 12,33 | 9 | 0,774 | 0,927 | 54,3 ms |
| Grammalecte seul | 0,711 | 0,772 | 0,740 | **0,722** | 345 | 251 | 20,26 | 11 | 0,826 | 0,936 | 56,2 ms |
| Juxtaposition (sans fusion) | 0,634 | 0,875 | 0,735 | **0,671** | 555 | 138 | 32,59 | 16 | 0,789 | 0,928 | 64,1 ms |
| Fusion orchestrée | 0,712 | 0,874 | 0,785 | **0,740** | 388 | 139 | 22,78 | 16 | 0,815 | 0,939 | 64,2 ms |
| Configuration retenue (politique et règles) | 0,865 | 0,840 | 0,852 | **0,860** | 144 | 176 | 8,46 | 11 | 0,819 | 0,946 | 64,1 ms |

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
| Configuration retenue (politique et règles) | reel | 296 | 0,794 | 0,810 | 0,802 | 90 | 81 |
| Configuration retenue (politique et règles) | synthetique | 429 | 0,915 | 0,859 | 0,886 | 54 | 95 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) |
|---|---|---|---|---|---|---|
| conjugaison | 135 | 103 (0,76) | 106 (0,79) | 122 (0,90) | 122 (0,90) | 113 (0,84) |
| grammaire | 406 | 279 (0,69) | 256 (0,63) | 320 (0,79) | 319 (0,79) | 301 (0,74) |
| orthographe | 505 | 464 (0,92) | 444 (0,88) | 472 (0,93) | 472 (0,93) | 464 (0,92) |
| typographie | 54 | 23 (0,43) | 43 (0,80) | 48 (0,89) | 48 (0,89) | 46 (0,85) |

Style (facultatif), configuration retenue : 7 des 9 problèmes annotés couverts, 246 suggestions au total.

## Résultats sur le corpus de développement

Corpus `dev` : 959 éléments, 10501 mots, 878 erreurs objectives, 124 éléments sans erreur ; mesure du 2026-12-09.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,806 | 0,782 | 0,794 | **0,801** | 165 | 191 | 15,71 | 13 | 0,786 | 0,911 | 53,0 ms |
| Grammalecte seul | 0,762 | 0,782 | 0,772 | **0,766** | 215 | 191 | 20,47 | 6 | 0,795 | 0,908 | 48,1 ms |
| Juxtaposition (sans fusion) | 0,668 | 0,870 | 0,756 | **0,700** | 380 | 114 | 36,19 | 16 | 0,783 | 0,900 | 55,9 ms |
| Fusion orchestrée | 0,748 | 0,870 | 0,805 | **0,770** | 257 | 114 | 24,47 | 16 | 0,804 | 0,907 | 56,0 ms |
| Configuration retenue (politique et règles) | 0,918 | 0,884 | 0,901 | **0,911** | 69 | 102 | 6,57 | 10 | 0,830 | 0,924 | 56,0 ms |
| Moteur propre seul | 1,000 | 0,259 | 0,411 | **0,635** | 0 | 651 | 0,00 | 0 | 0,960 | 0,974 | 1,3 ms |
| Configuration complète (avec moteur propre) | 0,927 | 0,920 | 0,923 | **0,925** | 64 | 70 | 6,09 | 10 | 0,837 | 0,926 | 59,1 ms |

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
| Configuration retenue (politique et règles) | synthetique | 803 | 0,933 | 0,907 | 0,920 | 43 | 61 |
| Moteur propre seul | reel | 156 | 1,000 | 0,077 | 0,143 | 0 | 203 |
| Moteur propre seul | synthetique | 803 | 1,000 | 0,319 | 0,484 | 0 | 448 |
| Configuration complète (avec moteur propre) | reel | 156 | 0,880 | 0,836 | 0,858 | 25 | 36 |
| Configuration complète (avec moteur propre) | synthetique | 803 | 0,941 | 0,948 | 0,945 | 39 | 34 |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Configuration retenue (politique et règles)) | Détectées (Moteur propre seul) | Détectées (Configuration complète (avec moteur propre)) |
|---|---|---|---|---|---|---|---|---|
| conjugaison | 148 | 126 (0,85) | 133 (0,90) | 142 (0,96) | 142 (0,96) | 142 (0,96) | 29 (0,20) | 142 (0,96) |
| grammaire | 291 | 212 (0,73) | 187 (0,64) | 228 (0,78) | 228 (0,78) | 246 (0,85) | 146 (0,50) | 263 (0,90) |
| orthographe | 376 | 316 (0,84) | 309 (0,82) | 334 (0,89) | 334 (0,89) | 327 (0,87) | 51 (0,14) | 342 (0,91) |
| typographie | 63 | 33 (0,52) | 58 (0,92) | 60 (0,95) | 60 (0,95) | 61 (0,97) | 1 (0,02) | 61 (0,97) |

Style (facultatif), configuration retenue : 23 des 33 problèmes annotés couverts, 224 suggestions au total.

Moteur propre (ADR 0018) : « Moteur propre seul » mesure le moteur linguistique du projet sans
LanguageTool ni Grammalecte ; « Configuration complète » l'ajoute à la configuration retenue.
Changement de référence du 2026-12-09 (`historique/dev-2026-12-07.json` → `dev.json`), décidé
et non subi : la politique P7 (mots inconnus sans proposition proche et fréquente présentés « à
vérifier ») retire 5 faux positifs (noms savants et mots étrangers) et 2 détections
(« hallstatt », « vigipirate », pour lesquels les moteurs proposaient « viviparité » ou
« biopirate ») ; précision 0,910 → 0,915, rappel 0,885 → 0,883, F0.5 0,905 → 0,908. Corpus dev2
(`dev2-moteur-propre.json`) : configuration complète F1 0,713 (précision 0,739, 155 faux positifs)
contre 0,679 sans le moteur propre.

Mise à jour du 2026-12-09 (soir), ancienne référence `historique/dev-2026-12-09-g13.json` : règles
G9 (accords à distance), G14 à G19 (participe avec avoir, adverbes de quantité, homophones
structurels, coordination et pronominaux, participe après « les », sujets inversés) et politique
P8 (indices de contexte des mots inconnus : répétition, prénom ou particule, nom de langue, binôme
latin, sujet sans déterminant, suite de mots capitalisés). Moteur propre seul : rappel 0,208 →
0,259 sans faux positif ; configuration complète : rappel 0,893 → 0,920, faux positifs 67 → 64,
F0.5 0,915 → 0,925 ; dev2 complète : faux positifs 184 → 155, F1 0,696 → 0,713.

## Lecture des résultats

1. **Les objectifs (précision 0,95, rappel 0,90) ne sont pas atteints.** Sur le test,
   la configuration retenue obtient 0,865 et 0,840. L'écart est le plus grand sur les
   erreurs humaines réelles (0,794 et 0,810).
2. **Sur des textes réels, aucun moteur seul n'est fiable** : LanguageTool seul a une
   précision de 0,661 sur le test réel (174 faux positifs pour 296 phrases),
   Grammalecte seul 0,566. Les faux positifs portent surtout sur des noms propres,
   des sigles et des mots étrangers inconnus des dictionnaires.
3. **La politique est l'apport principal** sur les textes réels : de la fusion à la
   configuration retenue, les faux positifs du test réel passent de 293 à 90, pour un
   rappel de 0,845 à 0,810 (15 erreurs de moins détectées sur 427). Les mots inconnus
   à majuscule restent signalés, comme suggestions « à vérifier ».
4. **Les règles complémentaires R1 à R11 ne se généralisent pas** : elles ajoutent
   21 détections sur le développement (rappel 0,861 → 0,885 ;
   `dev_sans_regles.json`, `benchmark.py --sans-regles`, contre `dev.json`)
   mais aucune de plus sur le test synthétique : 95 erreurs manquées, autant que le
   2026-12-05 avec la seule politique P1/P2. Elles visent des tournures précises relevées dans
   le développement ; leur gain mesuré sur dev est donc optimiste. Elles sont
   conservées : aucun faux positif ne leur est imputable, ni en développement ni en test
   (champ `false_positives` des fichiers de résultats).
5. **Écart dev / test** : précision 0,910 et rappel 0,885 sur le développement contre
   0,865 et 0,840 sur le test. Cet écart mesure la part d'ajustement au développement ;
   seuls les chiffres du test décrivent le comportement attendu.
6. **Erreurs manquées** : surtout des homophones grammaticaux (et/est, ou/où, ces/ses,
   a/à en contexte ambigu), des accords à distance et des fautes de mots existants
   (« tache » pour « tâche ») ; les moteurs à règles ne les repèrent que dans des
   contextes typiques. Les données n-grammes de LanguageTool n'en ont détecté aucune de
   plus sur le développement (ADR 0006).

## Performances

Temps d'analyse complet (deux moteurs, fusion, politique et règles), texte du corpus de
test concaténé (mesure du 2026-12-07) :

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
