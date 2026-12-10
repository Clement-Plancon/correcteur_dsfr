# ADR 0018 — Orientation : correcteur complet sans IA générative, moteur linguistique propre

Date : 2026-12-09 · Statut : adopté (décision du mainteneur du 2026-12-09)

## Contexte

Jusqu'ici, le projet orchestrait LanguageTool et Grammalecte, avec quelques règles
complémentaires (R1–R11) et un service facultatif de modèle de langue génératif (ADR 0008).
L'objectif chiffré (précision 0,95, rappel 0,90) bloquait la publication, et les essais du
2026-12-07/08 (ADR 0016, 0017) avaient conclu qu'il n'était pas atteignable « avec les deux
moteurs et un post-traitement par règles ».

Le mainteneur a clarifié l'objectif :
- le logiciel doit être complet, fonctionnel et autonome **sans IA générative** ;
- l'IA locale reste un module expérimental facultatif, jamais nécessaire à la qualité ;
- le projet développe un véritable correcteur linguistique, pas une interface autour de
  deux moteurs et d'un modèle de langue ;
- les cibles 0,95 / 0,90 restent des cibles de recherche ; elles ne bloquent plus
  indéfiniment la stabilisation fonctionnelle ;
- les expérimentations précédentes ne valent pas preuve d'impossibilité générale.

## Décision

1. **Moteur linguistique propre** (`backend/correcteur/linguistique/`), troisième source de
   signalements, déterministe et sans modèle génératif :
   - lexique morphologique libre : lexique Grammalecte / Dicollecte 7.7 (515 609 formes
     fléchies, lemmes, morphologie, fréquences ; MPL-2.0, fichier de données distinct, lu
     par notre code et non par celui de Grammalecte) ;
   - segmentation propre (positions en points de code) ;
   - désambiguïsation grammaticale par étiqueteur statistique discriminant (perceptron moyenné
     contraint par le lexique), entraîné sur un corpus arboré libre ;
   - règles déclaratives sur les jetons étiquetés : accords dans le groupe nominal, sujet-verbe,
     participes, homophones grammaticaux, confusions infinitif / participe ;
   - classifieurs de confusion (homophones) à traits contextuels, entraînés sur du texte
     correct, avec abstention en cas de marge faible ;
   - règles stylistiques déterministes, facultatives.
2. **Protocole** : un nouveau corpus de test d'erreurs grammaticales réelles (WiCoPaCo,
   `test2`) est relu et figé **avant** le développement du moteur ; le développement n'utilise
   que les parties `dev`. Intervalles de confiance par rééchantillonnage.
3. **Critères de publication** : l'objectif chiffré devient une cible de recherche suivie et
   publiée ; la publication exige l'absence de régression mesurée et un gain mesuré du moteur
   propre sur le test indépendant (voir `docs/RELEASE_CRITERIA.md`, section 8).
4. **IA générative** : le service `ia` reste facultatif et marqué expérimental ; aucun test,
   aucun critère et aucune mesure de qualité du produit principal n'en dépend.

## Conséquences

- Le moteur propre fonctionne sur CPU, sans GPU ni réseau ; sa base lexicale SQLite est
  construite dans l'image.
- Licences : le lexique reste sous MPL-2.0 (fichier distinct, source fournie) ; le modèle
  d'étiquetage dérive d'un corpus arboré dont la licence est indiquée à côté du fichier.
- Les fonctions reportées par la consigne du 2026-12-08 (modifications suivies DOCX, style,
  préférences synchronisées, sessions) sont rouvertes.

## Résultats (2026-12-09, après gel des optimisations)

Mesures uniques sur les corpus de test, relevées dans `evaluation/results/test.json` et
`evaluation/results/test2.json` (détail et intervalles de confiance dans `docs/BENCHMARKS.md`) :

- moteur propre seul : précision 0,946 sur `test` et 0,900 sur `test2` (rappel 0,206 et 0,181) ;
- produit livré (LanguageTool, Grammalecte, moteur propre, politique P1–P9) contre la même
  configuration sans le moteur propre : `test` +17 vrais positifs pour +1 faux positif (précision
  0,894, rappel 0,851) ; `test2` +14 vrais positifs pour +6 faux positifs (précision 0,755, rappel
  0,748) ;
- coût (critère M5) : démarrage 0,361 s, 105 355 caractères/s, 77,7 Mo, sur 4 cœurs sans GPU
  (`evaluation/results/moteur_propre_cout.json`).

La cible de recherche 0,95 / 0,90 n'est pas atteinte ; elle reste suivie (`ROADMAP.md`).
