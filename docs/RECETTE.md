# Cahier de recette fonctionnelle — version 1.0.0

Destiné aux testeurs humains de l'organisation qui déploie le correcteur. Chaque cas indique les
étapes, le résultat attendu et, quand il existe, le test automatisé qui le couvre déjà à chaque
validation (`scripts/validate.sh`). Un cas couvert automatiquement reste à rejouer par un humain :
le test démontre le comportement sur la machine de validation, la recette le confirme sur
l'instance réelle, avec ses navigateurs, son mandataire et ses documents.

Colonne « Résultat » à remplir : **OK**, **KO** (avec description et capture), **NA** (fonction non
activée sur l'instance). Ne jamais utiliser de document confidentiel réel pour une fiche
d'anomalie : en reproduire le défaut sur un document fictif.

## 0. Préparation

| Élément | Valeur pour cette recette |
|---|---|
| Instance (URL) | |
| Version (page « À propos ») | 1.0.0 attendu |
| Méthode d'installation | paquet hors ligne / Portainer / sources |
| Fonctions facultatives activées | conversion / authentification / lexique / n-grammes / OCR `tessdata_best` |
| Navigateurs | Firefox ESR, Edge, Chrome (versions) |
| Testeur, date | |

Jeux d'essai fictifs fournis : `frontend/tests/e2e/exemple.docx`, `exemple.pdf`, `exemple.xlsx`,
`grande-grille.xlsx` ; documents de chaque format dans `backend/tests/fixtures/`. Phrase témoin :
« Les enfant mange une pommes. » (accords attendus).

Légende des tests automatisés : `e2e:texte` = `frontend/tests/e2e/texte.spec.ts`, de même pour
`documents`, `outils`, `interface`, `accessibilite` ; `api:…` = `backend/tests/test_….py` ;
`verify` = `scripts/verify-airgap.sh` ; `vierge` = `scripts/test-installation-vierge.sh`.

## 1. Correction de texte (page « Texte »)

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| T01 | Analyse | Saisir la phrase témoin, lancer « Vérifier » | Signalements d'accord soulignés ; liste à côté ; compteur à jour | e2e:texte | |
| T02 | Explication | Sélectionner un signalement | Catégorie, message, propositions, moteur d'origine affichés | e2e:texte | |
| T03 | Application | Appliquer une proposition | Texte corrigé à l'endroit exact ; signalement retiré ; autres positions inchangées | e2e:texte | |
| T04 | Application groupée | Plusieurs fautes du même type, appliquer la correction sûre | Toutes corrigées en une action ; annulation possible | e2e:texte | |
| T05 | Ignorer | Ignorer un signalement, puis une règle | Le signalement disparaît ; la règle apparaît dans Paramètres › Règles ignorées | e2e:texte | |
| T06 | Dictionnaire personnel | Ajouter un mot inconnu au dictionnaire | Plus signalé dans ce navigateur ; visible dans « Dictionnaires » | e2e:texte | |
| T07 | Catégories | Filtrer l'affichage par catégorie (orthographe, grammaire, typographie, style) | Seules les catégories choisies sont soulignées et listées | e2e:texte | |
| T08 | Analyse automatique | Activer l'analyse pendant la saisie, taper | Analyse relancée après le délai réglé, sans perte du curseur | e2e:texte | |
| T09 | Comparaison | Afficher la comparaison avec la référence après corrections | Différences avant/après lisibles | e2e:texte | |
| T10 | Statistiques | Ouvrir les statistiques | Mots, phrases, paragraphes, temps de lecture cohérents | — | |
| T11 | Profils | Changer de profil de correction (ex. administratif, technique) | Dictionnaires du profil appliqués (terme du profil non signalé) | api:dictionnaires | |
| T12 | Variantes | Paramètres : orthographe classique, puis rectifiée (1990) | Les formes de l'autre graphie sont signalées ou acceptées selon le choix | — | |
| T13 | Style | Activer la catégorie « style » ; texte avec répétition, phrase très longue, voix passive | Signalements de style distincts des fautes ; désactivables | api:linguistique | |
| T14 | Texte long | Coller environ 50 pages de texte | Analyse complète sans blocage de l'interface ; limite de `MAX_TEXT_CHARS` annoncée si dépassée | — | |
| T15 | Typographie | Espaces avant « ; : ! ? », apostrophes, guillemets | Signalements typographiques avec proposition (espace insécable) | — | |
| T16 | Mode dégradé | (Exploitant) arrêter le conteneur `grammalecte`, analyser | Alerte « Analyse partielle » ; résultats des autres moteurs ; reprise au redémarrage | api:api | |

## 2. Correction de documents (page « Documents »)

Pour chaque format activé : déposer, attendre « Prêt », parcourir les signalements, appliquer des
corrections, exporter, ouvrir le fichier exporté dans l'application bureautique de l'organisation.

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| D01 | Dépôt | Glisser-déposer un DOCX, puis « Choisir des fichiers » | Envoi, extraction, analyse, statut « Prêt » | e2e:documents | |
| D02 | Aperçu | Ouvrir l'aperçu de mise en page, agrandir, réduire | Pages rendues ; signalement localisé dans l'aperçu | e2e:documents | |
| D03 | Navigation | Parties du document (corps, en-têtes, notes, commentaires), recherche | Filtrage par partie ; recherche dans le document | e2e:documents | |
| D04 | Export DOCX | Appliquer 3 corrections, exporter « Document corrigé » | Seuls les mots corrigés changent ; mise en forme, styles, tableaux, images intacts | e2e:documents, api:docx | |
| D05 | Modifications suivies | Exporter en modifications suivies (DOCX) | Word affiche chaque correction comme révision acceptable ou refusable | api:docx_suivi | |
| D06 | PowerPoint | PPTX avec notes et diapositive masquée | Textes et notes analysés ; export fidèle ; débordement de zone signalé | api:pptx | |
| D07 | Excel | XLSX avec formules, nombres, dates, commentaires | Seules les cellules de texte et commentaires analysées ; formules intactes | api:xlsx | |
| D08 | Grande grille | `grande-grille.xlsx`, parcourir la feuille par pages | Navigation fluide ; correction appliquée à la bonne cellule | e2e:documents | |
| D09 | OpenDocument | ODT, ODP, ODS | Analyse et export fidèles ; table des matières ODT mise à jour | api:odf | |
| D10 | PDF | `exemple.pdf` | Copie annotée, correction directe quand elle est fiable, rapport | api:pdf, api:pdf_direct | |
| D11 | PDF numérisé, image | PDF numérisé ou PNG (OCR activé) | Texte lu par OCR ; texte corrigé et rapport (pas de fichier réinjecté pour une image) | api:ocr | |
| D12 | HTML, EPUB, EML, Markdown, CSV, TXT | Un fichier de chaque | Texte visible analysé ; code, scripts, citations exclus ; export fidèle | api:html, api:epub, api:eml, api:documents | |
| D13 | Anciens formats | DOC, XLS, PPT, RTF (conversion activée) | Converti ; fichier corrigé au format moderne (DOCX, XLSX, PPTX) | api:legacy | |
| D14 | Refus | DOCM ou XLSM, fichier renommé (PDF en .docx), archive piégée | Refus explicite, sans traitement | api:security | |
| D15 | Taille | Document au-delà de `MAX_UPLOAD_MB` | Refus avec message clair | api:documents | |
| D16 | Suppression | Bouton « Supprimer », puis fermeture de la page | Document et dérivés supprimés ; plus accessible | api:fichiers_temporaires | |
| D17 | Conservation | Laisser un document inactif au-delà de `JOB_RETENTION_MINUTES` | Supprimé automatiquement | api:fichiers_temporaires | |
| D18 | Isolement des utilisateurs | Copier l'adresse d'un document dans un autre navigateur | Accès refusé (jeton propre à chaque document) | api:documents | |
| D19 | Parallélisme | Déposer 5 documents à la fois | Tous traités (file d'attente), aucun bloqué | charge.py | |

## 3. Outils linguistiques (page « Outils linguistiques »)

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| O01 | Conjugaison | Verbe « aller » | Tous les temps et modes, formes nominales | e2e:outils | |
| O02 | Synonymes | Mot courant | Liste de synonymes | e2e:outils | |
| O03 | Informations grammaticales | Mot ambigu (« est ») | Catégories et lemmes possibles | e2e:outils | |
| O04 | Lisibilité | Coller un paragraphe | Indicateurs de lisibilité | e2e:outils | |
| O05 | Définitions, antonymes | Avec le lexique facultatif | Définitions et antonymes ; outils absents sans lexique (pas d'erreur) | option lexique | |

## 4. Dictionnaires et paramètres

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| P01 | Dictionnaire personnel | Ajouter, rechercher, filtrer, supprimer un terme | Pris en compte à l'analyse suivante | e2e:texte | |
| P02 | Remplacement proposé | Terme avec remplacement (« mél » → « courriel ») | Proposition faite à l'analyse | api:dictionnaires | |
| P03 | Sauvegarde des paramètres | Exporter les paramètres, les supprimer, réimporter | Paramètres retrouvés à l'identique | — | |
| P04 | Éditeur | Taille du texte, correcteur du navigateur | Appliqués immédiatement et conservés | — | |
| P05 | Synchronisation | (Authentification activée) synchroniser, se connecter sur un autre poste | Paramètres retrouvés ; désactiver supprime la copie du serveur | api:auth | |

## 5. Administration

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| A01 | Accès | Ouvrir « Administration », jeton erroné puis correct | Refus, puis accès ; jeton oublié à la fermeture de l'onglet | e2e:accessibilite | |
| A02 | Moteurs | Désactiver un moteur, analyser, réactiver | Moteur ignoré puis repris ; le dernier moteur actif ne peut être désactivé | api:api | |
| A03 | Dictionnaires d'instance | Créer, rattacher à un profil, ajouter un terme, exporter, importer | Terme appliqué à tous les utilisateurs du profil | api:dictionnaires | |
| A04 | État | Consulter documents en cours, limites, confinement | Aucun contenu de document affiché ; état du confinement indiqué | api:api | |
| A05 | Sessions et comptes | (Authentification) désactiver un compte, fermer toutes les sessions | Le compte ne peut plus se connecter, quelle que soit la casse de l'identifiant | api:auth | |

## 6. Authentification (si activée)

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| U01 | Connexion OIDC ou LDAP | Se connecter avec un compte de l'annuaire | Accès ; « Mon compte » et « Sessions ouvertes » visibles | api:auth, option auth | |
| U02 | Échecs | Mauvais mot de passe répété | Refus ; blocage temporaire après 20 tentatives en 5 minutes | api:auth | |
| U03 | Déconnexion | Se déconnecter, rejouer l'ancienne page | Nouvelle connexion exigée | api:auth | |
| U04 | Sessions | Fermer les autres sessions depuis Paramètres | Les autres postes sont déconnectés | api:auth | |

## 7. Exploitation

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| E01 | Installation | Suivre `docs/INSTALLATION_RAPIDE.md` | « Vérification réussie. » ; interface servie | vierge | |
| E02 | Vérification | `scripts/verify-airgap.sh` | Toutes les lignes ✓ | verify | |
| E03 | Sauvegarde | Créer un terme d'instance, `scripts/backup.sh` | Archive créée (mode 600), sans texte d'utilisateur | vierge | |
| E04 | Restauration | Supprimer le terme, `scripts/restore.sh` | Terme retrouvé | vierge | |
| E05 | Redémarrage | Redémarrer l'hôte | Services relancés, données conservées | vierge | |
| E06 | Mise à jour | Paquet suivant, `scripts/update-airgap.sh` | Sauvegarde préalable, nouvelle version, données conservées | vierge | |
| E07 | Retour arrière | `scripts/retour-arriere.sh` | Version précédente en service, données conservées | vierge | |
| E08 | Portainer | Déployer la stack (`docs/INSTALLATION_RAPIDE.md`, section 4) | 5 conteneurs sains ; analyse et dépôt de document fonctionnent | essai-portainer.sh | |
| E09 | Mandataire HTTPS | Accès par l'URL de l'organisation | Interface servie en HTTPS ; limitation de débit par utilisateur (`TRUSTED_PROXIES`) | — | |
| E10 | Journaux | Analyser un texte témoin, lire les journaux de tous les conteneurs | Le texte témoin n'apparaît nulle part ; aucune adresse IP | verify | |

## 8. Fonctionnement sans IA générative

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| N01 | Configuration par défaut | `docker compose … ps` | Aucun service `ia` ; `COMPOSE_COMPLEMENTS` sans `ia` | verify | |
| N02 | Fonctions principales | Rejouer T01–T16, D01–D19, O01–O04, P01–P04, A01–A04 sans service `ia` | Tous OK | validate --full | |
| N03 | Mentions | Parcourir l'interface et l'aide | Aucune fonction présentée comme reposant sur une IA générative ; la relecture expérimentale n'apparaît que si elle est activée | — | |

## 9. Interface et accessibilité (contrôles rapides, hors audit RGAA)

| ID | Parcours | Étapes | Résultat attendu | Auto | Résultat |
|---|---|---|---|---|---|
| I01 | Clavier seul | Parcours T01–T03 et D01–D04 sans souris | Tout est atteignable ; focus visible | e2e:accessibilite | |
| I02 | Zoom 200 % | Navigateur à 200 % | Pas de perte de contenu ni de fonction | — (humain) | |
| I03 | Lecteur d'écran | NVDA ou VoiceOver sur T01–T03 | Signalements et changements d'état annoncés | — (humain) | |
| I04 | Thème sombre, thème neutre | Basculer le thème ; `UI_THEME=neutre` | Lisible ; bloc-marque de l'État absent en thème neutre | e2e:accessibilite (thème sombre) | |
| I05 | Petit écran | Largeur 320 px | Pas de défilement horizontal | e2e:interface | |
| I06 | Pages d'information | Aide, À propos, Accessibilité, page inexistante | Contenus présents ; déclaration d'accessibilité « non conforme » ; page 404 | e2e:interface | |

## 10. Procès-verbal

| Domaine | Cas | OK | KO | NA | Anomalies bloquantes |
|---|---|---|---|---|---|
| Texte | 16 | | | | |
| Documents | 19 | | | | |
| Outils | 5 | | | | |
| Dictionnaires et paramètres | 5 | | | | |
| Administration | 5 | | | | |
| Authentification | 4 | | | | |
| Exploitation | 10 | | | | |
| Sans IA générative | 3 | | | | |
| Interface et accessibilité | 6 | | | | |

Décision : recette prononcée / prononcée avec réserves / refusée. Signataire, date.
