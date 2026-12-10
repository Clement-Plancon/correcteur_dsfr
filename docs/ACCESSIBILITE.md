# Accessibilité : contrôles réalisés et audit restant

L'application est déclarée **non conforme** au RGAA 4.1 : aucun audit complet n'a été réalisé.
Ce document distingue ce qui est vérifié à chaque validation (`scripts/validate.sh --full`,
tests Playwright de `frontend/tests/e2e/`) de ce qui exige un examen humain. Il ne constitue
pas une grille d'audit et ne permet de calculer aucun taux de conformité.

## Vérifié automatiquement à chaque validation complète

| Thème RGAA | Contrôle | Test |
|---|---|---|
| 1, 3, 5, 8, 9, 11 (images, couleurs, tableaux, structure, formulaires) | Règles axe-core WCAG 2.0/2.1 A et AA sans violation sur toutes les pages, en thème clair et sombre, y compris l'espace de travail avec signalements et le détail d'un signalement | `accessibilite.spec.ts`, `texte.spec.ts` |
| 7, 12 (scripts, navigation) | Parcours entièrement au clavier : lien d'évitement, saisie, choix d'un signalement, application d'une correction, téléchargement ; document déposé, ouvert, corrigé, exporté ; administration | `accessibilite.spec.ts` |
| 6, 11 (liens, formulaires) | Chaque bouton et lien visible a un nom accessible ; aucun libellé tronqué ; liens internes valides | `interface.spec.ts` |
| 10.11 | Affichage à 320 px de large sans défilement horizontal (toutes les pages, et l'espace de correction avec signalements et détail ouvert) | `interface.spec.ts` |
| 10.12 | Espacement du texte augmenté (interlignage 1,5, lettres 0,12 em, mots 0,16 em, paragraphes 2 em) sans défilement horizontal ni libellé de bouton coupé | `interface.spec.ts` |
| 8.3, 8.5, 8.6 | Langue, titre de page et titre mis à jour à chaque navigation | `interface.spec.ts` |

Revue visuelle (2026-12-08) : espace de correction à 1920, 1280 et 768 px de large, thèmes clair
et sombre ; aucun chevauchement ni contenu masqué constaté. Revue ponctuelle, non automatisée.

## Exige un audit humain (non réalisé)

- Restitution par lecteurs d'écran (NVDA, JAWS, VoiceOver) : annonce des signalements dans
  l'éditeur CodeMirror, des changements de statut (analyse en cours, tâche terminée) et de la
  fenêtre de détail.
- Pertinence des alternatives et des intitulés (critères 1.3, 6.1, 11.2) : axe vérifie leur
  présence, pas leur sens.
- Contrastes des soulignements colorés de l'éditeur et des aperçus de documents (images rendues
  par LibreOffice) ; information donnée par la couleur seule (3.1) dans les soulignements :
  la catégorie est aussi donnée par le style du trait et par la liste, à confirmer par l'auditeur.
- Zoom du navigateur à 200 % et agrandissement du texte seul (10.4), consultation en mode
  portrait et paysage (13.9), gestes et alternatives (13.10, 13.11).
- Documents produits : l'accessibilité des fichiers exportés (DOCX, PDF annoté, etc.) dépend du
  document d'origine ; le correcteur ne la vérifie ni ne l'améliore.
- Déclaration d'accessibilité définitive : elle requiert l'audit, une date, un contact et un
  plan pluriannuel, qui relèvent du mainteneur ou de l'administration qui déploie l'outil.
