# Journal de travail

## 2026-12-03

- Initialisation du dépôt. Téléchargement et essai local de LanguageTool 6.6
  (`sha256 5360050…1631`) et de Grammalecte 2.3.0 (`sha256 aaa42197…0684f`).
- Grammalecte : le serveur fourni (bottle) conserve les options par cookie et dans
  un état global ; un service sans état a été écrit (`services/grammalecte/server.py`).
- LanguageTool : tentative de réduction de l'image en supprimant les ressources des
  autres langues → **échec** au démarrage (`NoClassDefFoundError`
  `ArabicHunspellSpellerRule`) : LanguageTool instancie toutes les langues. Abandonné.
- LanguageTool : **800 ms par requête** sans configuration. Profilage (`jcmd Thread.print`) :
  `PipelinePool.createPipeline` à chaque requête. `pipelineCaching=true` → ~30 ms.
- Orchestrateur, API, gestionnaire de tâches documentaires, adaptateurs TXT/MD/CSV.
- Corpus d'évaluation : dev (206 éléments) et test (111 éléments), le test versionné
  avant toute mesure.
- Benchmark dev : défaut de fusion identifié (« Ces projet ») et corrigé ; politiques
  P1 et P2 retenues après mesure. Évaluation test : F0.5 0,961 (LT seul 0,943).
