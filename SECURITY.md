# Politique de sécurité

## Signaler une vulnérabilité

Merci de **ne pas ouvrir de ticket public** pour une vulnérabilité. Utilisez la
fonction « Report a vulnerability » (signalement privé) de l'onglet *Security* du
dépôt. Indiquez la version, la configuration, les étapes de reproduction et
l'impact. Ne joignez jamais de document confidentiel réel.

Nous accusons réception sous 5 jours ouvrés et publions un correctif ou un
contournement documenté dans les meilleurs délais, avec mention dans le
`CHANGELOG.md`.

## Versions prises en charge

Le projet n'a pas encore de version publiée : seule la branche principale reçoit
des correctifs.

## Mesures de sécurité

Voir [docs/SECURITY.md](docs/SECURITY.md) : modèle de menace, confidentialité des
textes, traitement des documents, en-têtes HTTP, durcissement des conteneurs et
moyens de vérification (`scripts/verify-airgap.sh`).
