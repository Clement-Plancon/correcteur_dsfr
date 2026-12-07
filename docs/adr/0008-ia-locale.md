# ADR 0008 — Relecture facultative par modèle de langue local

- Statut : accepté (2026-12-07) ; remplace la proposition du 2026-12-03
- Mesures : `evaluation/results/llm-dev-*.json`, banc `evaluation/llm_benchmark.py`

## Contexte

L'application est complète sans IA générative. Le périmètre P2 demande d'évaluer des modèles
de langue locaux (F3) et d'améliorer la correction contextuelle et stylistique (F4), sans
service distant, sans téléchargement automatique et sans dégrader la précision, priorité du
projet.

## Décision

1. **Service facultatif `ia`** : `llama-server` (llama.cpp, MIT) compilé depuis des sources
   dont l'empreinte est vérifiée, sans client réseau (`LLAMA_CURL=OFF`), sans interface web ni
   point `/slots`. Le modèle GGUF est fourni par l'administrateur et monté en lecture seule.
   Le service n'est relié qu'au réseau interne `ia`, partagé avec la seule `api`. Activation :
   `deploy/docker-compose.ia.yml` (`COMPOSE_COMPLEMENTS=ia`).
2. **Usage : relecture des fautes seulement.** Le modèle reçoit un paragraphe et renvoie le
   texte corrigé. L'API en déduit des modifications mot par mot, présentées à part des
   signalements des moteurs, validées une à une par l'utilisateur. La proposition du modèle
   sert aussi à **reclasser** : si l'une des suggestions d'un signalement des moteurs coïncide
   avec elle, elle passe en tête.
3. **Garde-fous** (`backend/correcteur/relecture.py`), quelle que soit la réponse :
   - le texte est une donnée : une réponse trop éloignée du paragraphe (similarité < 0,75),
     par exemple une réponse qui suivrait une instruction cachée dans le texte, est écartée ;
   - modification écartée si elle touche un nombre, ne change que la typographie (domaine des
     moteurs) ou porte sur un mot à majuscule hors début de phrase (nom propre probable),
     même pour le passer en minuscule ;
   - aucun outil ni accès aux fichiers ; aucun texte journalisé (vérifié sur le journal de
     llama.cpp) ; une relecture à la fois, abandonnée si l'utilisateur l'interrompt ;
     3 000 caractères et 180 s au plus par demande.
4. **Modèle recommandé : Qwen3-4B (Q4_K_M, Apache-2.0, 2,5 Go).** Lucie-7B-Instruct v1.1
   (Apache-2.0) est une alternative documentée ; Mistral-7B-Instruct v0.3 n'est pas recommandé.
5. **Pas de relecture du style par le modèle.** Le mode « style » est conservé dans le banc
   d'évaluation pour la reproductibilité, mais n'est ni servi par l'API ni proposé dans
   l'interface : il dégrade les textes avec les trois modèles évalués (voir ci-dessous).

## Mesures (corpus `dev`, 2026-12-07)

Protocole : `docs/BENCHMARKS.md`, section « Relecture par modèle de langue ». Les moteurs sont
la configuration retenue (politique et règles). Le corpus `test` n'a pas servi.

Qwen3-4B sur les 959 éléments :

| Configuration | Précision | Rappel | F0.5 | Faux positifs | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte |
|---|---|---|---|---|---|---|
| Moteurs | 0,910 | 0,885 | 0,905 | 77 | 10 | 0,817 |
| Modèle seul | 0,956 | 0,673 | 0,882 | 27 | 11 | 0,909 |
| Union (moteurs + modèle) | 0,891 | 0,941 | 0,901 | 101 | 20 | 0,825 |
| Moteurs filtrés par le modèle | 0,996 | 0,619 | 0,888 | 2 | 1 | 0,808 |
| Moteurs reclassés par le modèle | 0,910 | 0,885 | 0,905 | 77 | 10 | **0,889** |

Comparaison des trois modèles sur le même échantillon (un élément sur quatre, 240 éléments) :

| Modèle | Modèle seul : précision / rappel | Reclassement : 1ʳᵉ suggestion exacte (moteurs : 0,806) | Réponses écartées (réécriture) | Durée médiane par élément |
|---|---|---|---|---|
| Qwen3-4B | 0,938 / 0,704 | 0,889 | 1 | 3,3 s |
| Lucie-7B | 0,863 / 0,847 | 0,917 | 1 | 3,4 s |
| Mistral-7B | 0,727 / 0,787 | 0,894 | 6 | 4,7 s |

Relecture du style (157 éléments : ceux qui portent une annotation de style et ceux sans erreur) :

| | Annotations de style trouvées | Corrigées en 1ʳᵉ proposition | Modifications de phrases sans erreur |
|---|---|---|---|
| Moteurs | 20 / 33 | 18 | 3 |
| Qwen3-4B | 22 / 33 | 14 | 72 |
| Lucie-7B | 12 / 33 | 8 | 30 |
| Mistral-7B | 17 / 33 | 4 | 159 |

Durées mesurées sur 4 cœurs partagés avec d'autres travaux : indicatives.

## Justification

- **Reclassement** : seul usage qui améliore une mesure sans en dégrader aucune
  (1ʳᵉ suggestion exacte +7,2 points avec Qwen3-4B sur tout le corpus `dev`). C'est
  l'amélioration contextuelle retenue pour F4.
- **Propositions du modèle** : utiles en complément (rappel de l'union +5,6 points), mais au
  prix de faux positifs (éléments corrects signalés à tort : 10 → 20). Elles restent donc à
  part et soumises à validation, jamais fusionnées aux signalements des moteurs.
- **Choix de Qwen3-4B** : la meilleure précision propre (0,956), donc le moins de propositions
  fausses présentées, pour un modèle deux fois plus petit et le plus rapide. Lucie-7B reclasse
  un peu mieux (0,917 contre 0,889 sur l'échantillon, soit 165 contre 160 signalements bien
  classés sur 180, 5 d'écart) mais
  propose plus de corrections fausses (précision 0,863).
- **Style** : aucun modèle ne fait mieux que les moteurs à règles ; tous modifient des phrases
  sans erreur (de 30 à 159 modifications). Livrer ce mode irait contre la priorité de qualité.
  L'amélioration stylistique par un modèle de langue local de cette taille est donc démontrée
  non atteignable à ce jour ; le style reste traité par les règles des moteurs.

## Conséquences

- Fonction expérimentale, désactivée par défaut, sans effet sur une instance qui ne l'installe
  pas (`/config` : `features.relecture_ia = false`).
- Prévoir 4 cœurs et 3 Go de mémoire de plus ; quelques secondes par phrase.
- Le banc d'évaluation permet de requalifier tout autre modèle GGUF (`--modele`, `--mode`).
