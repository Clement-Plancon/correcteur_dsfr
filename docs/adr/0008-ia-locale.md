# ADR 0008 — IA générative locale optionnelle

- Statut : proposé (phase 8)
- Date : 2026-12-03

L'application est complète sans IA générative. Un service facultatif (profil Docker
`avance`, llama.cpp serveur, modèle GGUF fourni manuellement) pourra proposer des
reformulations **localisées**, présentées séparément des corrections linguistiques,
avec différences avant/après et validation humaine obligatoire. Contraintes :
aucun appel distant, aucun téléchargement automatique de modèle, aucun outil
accessible au modèle, documents traités comme données non fiables, chiffres, noms
propres et références protégés (vérification automatique de leur conservation).
L'activation ne sera recommandée qu'après mesure de la valeur ajoutée sur le corpus.
