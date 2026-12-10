# Modèles statistiques du moteur propre (non génératifs)

## `etiqueteur-fr.json.gz` — étiqueteur grammatical

- **Méthode** : perceptron moyenné, décodage glouton, traits lexicaux, contextuels et
  morphologiques (lexique de `../lexique/`). Modèle discriminant : il attribue une catégorie à
  chaque mot et ne produit aucun texte.
- **Données d'entraînement** : Universal Dependencies French-GSD, version r2.15, partie `train`
  (14 450 phrases). Licence : **CC BY-SA 4.0**. Les poids dérivent de ces données ; le fichier
  du modèle est diffusé sous **CC BY-SA 4.0** (attribution : contributeurs du corpus
  UD French-GSD, voir https://github.com/UniversalDependencies/UD_French-GSD).
- **Reproduction** : `cd backend && uv run python ../scripts/entrainer-etiqueteur.py DOSSIER_UD`
  (empreintes des fichiers vérifiées ; résultat déterministe).
- **Mesure** : `evaluation/results/etiqueteur.json` (exactitude sur les parties dev et test du
  corpus arboré, vitesse).

## `confusions-fr.json.gz` — classifieur de confusions d'homophones

- **Méthode** : un perceptron moyenné par ensemble de confusion (« a/à », « ou/où », « et/est »,
  « son/sont »…), traits du contexte seul (mots voisins, catégories du lexique, étiquettes calculées
  en masquant le mot cible). Méthode classique de correction contextuelle (Golding et Roth, 1999).
  Modèle discriminant : il choisit un membre de l'ensemble et ne produit aucun texte.
- **Données d'entraînement** (texte correct) : UD French-GSD r2.15 `train` (CC BY-SA 4.0) et
  phrases corrigées de WiCoPaCo (Max et Wisniewski, LREC 2010 ; révisions de Wikipédia,
  CC BY-SA), compartiment « dev » seulement, phrases des corpus d'évaluation exclues. Le fichier
  du modèle est diffusé sous **CC BY-SA 4.0** (attribution : contributeurs d'UD French-GSD,
  auteurs de WiCoPaCo et contributeurs de Wikipédia).
- **Seuils** : par mot écrit, fixés sur un échantillon réservé de texte correct (taux de fausses
  alertes visé 1/1000, plancher, abstention pour les mots trop rares dans l'échantillon).
- **Reproduction** : `cd backend && uv run python ../scripts/entrainer-confusions.py DOSSIER_UD
  phrases.csv` (empreintes vérifiées pour UD, consignée pour WiCoPaCo ; résultat déterministe).
- **Mesure** : `evaluation/results/confusions.json`.
