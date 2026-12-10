# Grille de vérification : accessibilité (RGAA), sécurité (ANSSI), données personnelles (RGPD)

**Aucune conformité réglementaire n'est déclarée.** Ce document sépare ce qui a été vérifié, avec
sa preuve, de ce qui reste à faire, et de ce qui incombe à l'organisation qui déploie le
correcteur (responsable de traitement, autorité d'homologation). Il ne remplace ni un audit RGAA,
ni une homologation de sécurité, ni une analyse d'impact.

Légende de l'état :
- **Vérifié** : contrôle exécuté, preuve citée (test, script ou rapport versionné) ;
- **Partiel** : vérifié en partie ou dans un seul environnement ;
- **À faire** : non réalisé ;
- **Déployeur** : relève de l'organisation qui exploite l'instance.

Preuves de la version 1.0.0 : `docs/RELEASE_REPORT_1.0.0.md` et
`evaluation/results/publication-1.0.0/`.

## 1. Accessibilité (RGAA 4.1)

État déclaré : **non conforme** (aucun audit réalisé), conformément à la page « Accessibilité »
de l'interface et à [ACCESSIBILITE.md](ACCESSIBILITE.md).

| Thème / critère | Contrôle | État | Preuve ou action |
|---|---|---|---|
| 1, 3, 5, 8, 9, 11 | Règles axe-core WCAG 2.0/2.1 A et AA sur toutes les pages, thèmes clair et sombre | Vérifié | `frontend/tests/e2e/accessibilite.spec.ts`, 10 analyses sans violation à chaque validation |
| 7, 12 | Parcours complets au clavier (texte, documents, administration) | Vérifié | `accessibilite.spec.ts` |
| 6, 11 | Nom accessible de chaque bouton et lien ; libellés non tronqués | Vérifié | `interface.spec.ts` |
| 8.3, 8.5, 8.6 | Langue, titre de page, titre mis à jour à chaque navigation | Vérifié | `interface.spec.ts` |
| 10.11 | Affichage à 320 px sans défilement horizontal | Vérifié | `interface.spec.ts` |
| 10.12 | Espacement du texte augmenté sans perte | Vérifié | `interface.spec.ts` |
| 10.4 | Zoom 200 % et agrandissement du texte seul | À faire | Audit humain |
| 13.9, 13.10, 13.11 | Orientation, gestes et alternatives | À faire | Audit humain |
| 7.1, 7.5 | Restitution par lecteurs d'écran (NVDA, JAWS, VoiceOver) des signalements et des changements d'état | À faire | Audit humain |
| 1.3, 6.1, 11.2 | Pertinence (et non seulement présence) des alternatives et intitulés | À faire | Audit humain |
| 3.1, 3.2 | Information par la couleur seule et contrastes des soulignements de l'éditeur et des aperçus | Partiel | Style du trait distinct par catégorie ; contraste à mesurer par l'auditeur |
| — | Audit complet sur l'échantillon de pages, taux de conformité | À faire | Auditeur RGAA |
| — | Déclaration d'accessibilité définitive (date, contact, schéma pluriannuel) | Déployeur | Après audit |

## 2. Sécurité (référentiels ANSSI)

Correspondance indicative avec le *Guide d'hygiène informatique* et les *Recommandations de
sécurité relatives au déploiement de conteneurs Docker* de l'ANSSI. Il ne s'agit pas d'une
évaluation par l'ANSSI ni d'une qualification.

| Domaine | Mesure | État | Preuve ou action |
|---|---|---|---|
| Cloisonnement réseau | Réseaux internes sans sortie (`internal: true`) ; échec effectif d'une connexion sortante depuis chaque conteneur ; seul `web` publie un port | Vérifié | `scripts/verify-airgap.sh` (pile de test et installation vierge) |
| Moindre privilège | Utilisateur non privilégié (uid 10001), `cap_drop: ALL`, `no-new-privileges`, système de fichiers en lecture seule | Vérifié | `verify-airgap.sh` (utilisateurs) ; `deploy/docker-compose.yml` |
| Limitation des ressources | Mémoire, CPU, processus par conteneur ; tailles maximales ; file bornée | Vérifié | `deploy/docker-compose.yml` ; test de charge (`charge.json`, 0 erreur à 20 utilisateurs) |
| Traitement des fichiers non sûrs | Identification par le contenu, refus des macros et des DTD, bombes de décompression, sous-processus limité | Vérifié | `backend/tests/test_security.py` |
| Confinement noyau | Landlock (système de fichiers, réseau, signaux) du traitement des documents | Partiel | `test_confinement.py` sur noyau 6.18 ; reste à vérifier sur Debian 13 réel (noyau 6.12) |
| En-têtes HTTP | CSP sans ressource distante ni script en ligne, sept en-têtes de sécurité | Vérifié | `verify-airgap.sh` sur `/`, ressources et API |
| Chiffrement en transit | HTTPS porté par le mandataire inverse de l'organisation | Déployeur | `docs/SECURITY.md`, section 5 |
| Authentification | OIDC (PKCE) ou LDAPS/StartTLS ; cookie `HttpOnly`, `Secure`, `SameSite=Lax` ; tentatives limitées | Vérifié | `backend/tests/test_auth.py` ; option `auth` de `validate.sh --release` |
| Administration | Jeton secret (secret Docker), comparaison à temps constant | Vérifié | `test_api.py` ; renouvellement documenté |
| Journalisation | Méthode, chemin sans paramètres, statut, durée ; ni texte, ni adresse IP | Vérifié | `verify-airgap.sh` (texte témoin absent des journaux) ; `frontend/nginx/nginx.conf.template` |
| Journalisation centralisée et supervision | Collecte des journaux dans le SIEM de l'organisation | Déployeur | Sortie standard des conteneurs (rotation 3 × 10 Mo) |
| Chaîne d'approvisionnement | Dépendances figées, moteurs vérifiés par SHA-256, SBOM CycloneDX, sources des composants tiers | Vérifié | `sbom/` du paquet ; 414 sources jointes (`docs/SOURCES_COPYLEFT.md`) |
| Vulnérabilités connues | Audit OSV des images et dépendances : 0 corrigeable au 2026-12-10, 1 exception justifiée, 342 sans correctif publié | Vérifié à date | `audit-images.json` ; une base injoignable n'est jamais lue comme une absence de vulnérabilité |
| Maintien en condition de sécurité | Reconstruction régulière des images, nouvel audit | Déployeur | `scripts/build.sh`, `scripts/audit-vulnerabilites.py` |
| Sauvegarde et restauration | Archive de sauvegarde en mode 600, restauration éprouvée ; chiffrement de l'archive à la charge de l'exploitant | Vérifié | `test-installation-vierge.sh` (`installation-vierge.log`) |
| Audit de sécurité externe, test d'intrusion | — | À faire | Prestataire qualifié (PASSI) |
| Homologation | Analyse de risques (EBIOS RM), décision d'homologation | Déployeur | Dossier d'homologation de l'organisation |

## 3. Données personnelles (RGPD)

Le correcteur traite des textes qui peuvent contenir des données personnelles. L'organisation
qui le déploie est **responsable de traitement** ; le logiciel fournit des mesures de protection
dès la conception, à vérifier dans le contexte de chaque instance.

| Principe | Mesure du logiciel | État | Preuve ou action |
|---|---|---|---|
| Minimisation (art. 5.1.c) | Textes analysés en mémoire, jamais écrits sur disque ni journalisés | Vérifié | `verify-airgap.sh` (témoin absent des journaux de tous les conteneurs) |
| Limitation de la conservation (art. 5.1.e) | Documents supprimés à la demande, après `JOB_RETENTION_MINUTES` (60 min par défaut) et au redémarrage | Vérifié | `backend/tests/test_fichiers_temporaires.py` |
| Aucun transfert hors de l'organisation (chapitre V) | Aucune connexion sortante, aucune ressource distante, aucune télémétrie | Vérifié | `verify-airgap.sh` ; CSP `default-src 'none'` |
| Pseudonymisation des comptes (art. 32) | Base : empreintes HMAC des comptes et des sessions ; ni nom, ni identifiant, ni adresse IP | Vérifié | `docs/SECURITY.md`, section 2 ; `test_auth.py` |
| Journaux | Pas d'adresse IP dans les journaux de `web` ni de l'API | Vérifié | format `sobre` de `nginx.conf.template` |
| Traceurs (art. 82 loi Informatique et Libertés) | Sans authentification : aucun cookie, préférences dans le stockage local du navigateur ; avec authentification : cookies de session strictement nécessaires | Vérifié par lecture du code | `backend/correcteur/api/auth.py` ; à confirmer par l'inspection du stockage du navigateur pendant la recette |
| Droits des personnes (art. 15 à 21) | Préférences synchronisées supprimées dès la désactivation ; sessions consultables et révocables par l'utilisateur | Vérifié | `test_auth.py` |
| Sécurité du traitement (art. 32) | Voir la section 2 | Partiel | Audit externe à faire |
| Registre des traitements (art. 30) | — | Déployeur | Fiche de traitement (finalité : aide à la rédaction) |
| Information des personnes (art. 13) | Page « À propos » décrivant le fonctionnement local | Déployeur | Mentions d'information de l'organisation à ajouter |
| Analyse d'impact (art. 35) | — | Déployeur | Selon la nature des textes traités |
| Sous-traitance (art. 28) | Aucun sous-traitant technique imposé par le logiciel | Déployeur | Selon l'hébergement retenu |
| Sauvegardes | Ne contiennent ni texte ni document d'utilisateur ; contiennent des secrets | Vérifié | `docs/AIRGAP.md`, section 5 |

## 4. Récapitulatif

| Domaine | Vérifié | Partiel | À faire | Déployeur |
|---|---|---|---|---|
| RGAA | 6 | 1 | 5 | 1 |
| Sécurité | 11 | 1 | 1 | 4 |
| RGPD | 8 | 1 | 0 | 4 |

Restent avant toute déclaration de conformité : audit RGAA humain, audit de sécurité externe,
vérification du confinement sur l'hôte cible, et, pour l'organisation, homologation, registre,
information des personnes et, si nécessaire, analyse d'impact.
