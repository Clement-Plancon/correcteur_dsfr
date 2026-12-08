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
