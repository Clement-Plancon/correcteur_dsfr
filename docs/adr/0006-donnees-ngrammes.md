# ADR 0006 — Données n-grammes françaises de LanguageTool

- Statut : proposé (mesure à réaliser)
- Date : 2026-12-03

LanguageTool peut exploiter des données n-grammes (1,8 Go compressés, ~8 Go
décompressés) pour détecter des confusions de mots. Leur apport sera mesuré sur le
corpus avant toute recommandation. Elles sont prises en charge par l'image
(`LT_NGRAMS_DIR`) mais **désactivées par défaut** : le disque et la mémoire
nécessaires sont significatifs pour une configuration de référence 4 vCPU / 8 Go.
