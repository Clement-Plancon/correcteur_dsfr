#!/usr/bin/env bash
# Installe le correcteur sur un serveur sans Internet, depuis le paquet décompressé.
#   tar -xf correcteur-X.Y.Z.tar && cd correcteur-X.Y.Z && scripts/install-airgap.sh
# Variables : REGISTRY=registre.interne/ pour pousser les images dans un registre interne (Artifactory…).
source "$(dirname "$0")/lib.sh"
need docker
cd "$ROOT"
info "Vérification des sommes de contrôle"
sha256sum --quiet -c SHA256SUMS || die "Paquet altéré ou incomplet."
ok "Paquet intègre"
for f in images/*.tar; do info "Chargement de $(basename "$f")"; docker load -i "$f" >/dev/null; done
if [ -n "${REGISTRY:-}" ]; then
  while read -r img; do
    target="${REGISTRY%/}/${img}"
    docker tag "$img" "$target" && docker push "$target"
  done < images/liste.txt
  ok "Images poussées vers $REGISTRY (renseigner REGISTRY=${REGISTRY%/}/ dans deploy/.env pour les utiliser)"
fi
[ -f deploy/.env ] || { cp deploy/.env.example deploy/.env; warn "deploy/.env créé depuis l'exemple : à relire."; }
"$ROOT/scripts/init-secrets.sh"
info "Démarrage"
compose up -d --no-build --pull never  # hors ligne : aucune image tirée du réseau
"$ROOT/scripts/verify-airgap.sh"
