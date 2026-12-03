# ADR 0002 — Architecture en quatre conteneurs, API Python

- Statut : accepté
- Date : 2026-12-03

## Décision
- `web` (nginx) : statique + proxy, seul port exposé.
- `api` (Python 3.13, FastAPI) : orchestrateur, profils, dictionnaires, tâches
  documentaires. Python est retenu pour la richesse des bibliothèques
  documentaires et OCR libres, et la proximité avec Grammalecte.
- `languagetool` et `grammalecte` : services internes.
- SQLite pour la configuration et les dictionnaires ; PostgreSQL n'apporterait
  rien tant qu'aucune donnée volumineuse ni multi-instance n'est nécessaire.
- File de tâches en mémoire (asyncio) à concurrence bornée : pas de courtier
  externe. Conséquence assumée : une instance unique de l'API (pas de
  répartition horizontale) ; les tâches en cours sont perdues au redémarrage,
  ce qui est cohérent avec la politique de non-conservation.

## Alternatives écartées
Java pour l'API (une seule JVM) : écarté, l'écosystème documentaire Python libre
(pikepdf, pypdfium2, OCRmyPDF) et la gestion des processus isolés sont plus simples.
Celery/Redis : complexité injustifiée pour une instance interne.
