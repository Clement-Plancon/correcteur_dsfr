#!/usr/bin/env bash
# Essai d'installation vierge à partir d'un paquet hors ligne, dans un environnement Docker
# indépendant : un démon Docker privé, vide, sans aucune route réseau (scripts/lib-demon-isole.sh).
#
#   scripts/test-installation-vierge.sh airgap-bundle/correcteur-X.Y.Z.tar
#
# Rien n'est arrêté, supprimé ni modifié sur le démon Docker de l'hôte : ses instances, images,
# volumes et réseaux sont intacts. Les images ne peuvent provenir que du paquet (le démon privé
# démarre vide) et l'installation se fait sans Internet (aucune route dans son espace réseau).
#
# Étapes :
#   1. empreinte du paquet vérifiée hors du poste de construction (nom relatif) ;
#   2. démon privé démarré ; refus documenté si ses prérequis manquent (root, dockerd, unshare,
#      nsenter) : l'essai n'est jamais fait sur le démon partagé ;
#   3. extraction dans un répertoire temporaire et scripts/install-airgap.sh (qui vérifie
#      l'installation avec scripts/verify-airgap.sh) ;
#   4. facultatif : E2E=1 (Playwright), FORMATS=1 (parcours de tous les formats),
#      OPERATIONS=1 (redémarrage, sauvegarde, restauration, mise à jour, retour arrière,
#      désinstallation) ; PAQUET_PRECEDENT=chemin.tar installe d'abord la version précédente,
#      puis met à jour vers ce paquet et revient en arrière ;
#   5. nettoyage complet (démon privé et répertoires), y compris en cas d'échec ou d'interruption,
#      sauf GARDER=1.
# Code 77 : essai impossible sans risque (prérequis manquants), rien n'a été fait.
source "$(dirname "$0")/lib.sh"
source "$ROOT/scripts/lib-demon-isole.sh"
need tar; need sha256sum; need curl
BUNDLE="$(cd "$(dirname "${1:?Chemin du paquet .tar attendu}")" && pwd)/$(basename "$1")"
[ -f "$BUNDLE" ] || die "Paquet introuvable : $BUNDLE"
PROJET="correcteur-vierge"

empreinte() {  # paquet.tar
  [ -f "$1.sha256" ] || die "Empreinte absente : $1.sha256"
  local t; t="$(mktemp -d)"
  ln -s "$1" "$t/$(basename "$1")"; cp "$1.sha256" "$t/"
  (cd "$t" && sha256sum --quiet -c "$(basename "$1").sha256") || { rm -rf "$t"; die "Empreinte invalide : $1"; }
  rm -rf "$t"
}
info "Vérification de l'empreinte du paquet, comme sur le serveur après transfert"
empreinte "$BUNDLE"
[ -n "${PAQUET_PRECEDENT:-}" ] && empreinte "$(cd "$(dirname "$PAQUET_PRECEDENT")" && pwd)/$(basename "$PAQUET_PRECEDENT")"

TRAVAIL=""
fin() {
  local code=$?
  set +e
  if [ "${GARDER:-0}" = 1 ]; then
    warn "GARDER=1 : démon isolé ($DOCKER_HOST) et répertoire $TRAVAIL conservés."
  else
    demon_isole_arreter
    [ -n "$TRAVAIL" ] && rm -rf "$TRAVAIL"
  fi
  exit "$code"
}
trap fin EXIT
trap 'warn "Interruption : arrêt des commandes en cours et nettoyage."; tuer_descendants $$; exit 130' INT TERM

info "Démarrage d'un démon Docker privé, vide et sans réseau"
if ! raison="$(demon_isole_prerequis)"; then
  warn "$raison"
  warn "Prérequis : root, dockerd, unshare et nsenter (util-linux), python3 ; ou lancer l'essai sur une machine"
  warn "ou une VM dédiée. L'essai n'est jamais fait sur le démon de l'hôte (instances partagées)."
  echo "$raison"; exit 77
fi
demon_isole_demarrer || die "Démon isolé indisponible."
ok "Démon isolé prêt : $(docker version --format '{{.Server.Version}}'), aucune image, aucune route réseau"
TRAVAIL="$(mktemp -d /tmp/correcteur-vierge.XXXXXX)"

extraire() {  # paquet.tar répertoire → chemin de l'installation
  mkdir -p "$2"; tar -xf "$1" -C "$2"
  echo "$2"/correcteur-*
}
# Commande dans une installation, dans l'espace réseau du démon isolé, pour le projet dédié.
inst() {  # répertoire commande…
  local dir="$1"; shift
  interruptible dans_ns env COMPOSE_PROJECT_NAME="$PROJET" bash -c "cd '$dir' && source scripts/lib.sh && $*"
}

PREMIER="$BUNDLE"; [ -n "${PAQUET_PRECEDENT:-}" ] && PREMIER="$PAQUET_PRECEDENT"
INST="$(extraire "$PREMIER" "$TRAVAIL/installation")" || die "Extraction impossible."
info "Installation de $(basename "$PREMIER") (projet « $PROJET », sans Internet)"
interruptible dans_ns env COMPOSE_PROJECT_NAME="$PROJET" bash -c "cd '$INST' && scripts/install-airgap.sh" \
  || die "Installation en échec."
PORT="$(sed -n 's/^WEB_PORT=//p' "$INST/deploy/.env" | tail -n 1)"; PORT="${PORT:-8080}"
BASE="http://127.0.0.1:$PORT"
TOKEN="$(cat "$INST/deploy/secrets/admin_token")"
api() {  # méthode chemin [données]
  dans_ns curl -fsS -X "$1" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
    ${3:+-d "$3"} "$BASE$2"
}

if [ -n "${PAQUET_PRECEDENT:-}" ] || [ "${OPERATIONS:-0}" = 1 ]; then
  info "Données témoin : dictionnaire et entrée (aucun texte d'utilisateur)"
  # shellcheck disable=SC1112  # apostrophe typographique voulue (libellé Unicode)
  api POST /api/v1/admin/dictionaries '{"id":"essai-vierge","label":"Essai d’installation"}' >/dev/null
  api POST /api/v1/admin/dictionaries/essai-vierge/entries '[{"term":"Zorglubien"}]' >/dev/null
  temoin_present() { api GET "/api/v1/dictionaries/essai-vierge/entries" 2>/dev/null | grep -q Zorglubien; }
  temoin_present || die "Donnée témoin non enregistrée."
fi

if [ -n "${PAQUET_PRECEDENT:-}" ]; then
  VERSION_PRECEDENTE="$(sed -n 's/^VERSION=//p' "$INST/deploy/.env" | tail -n 1)"
  NOUVEAU="$(extraire "$BUNDLE" "$TRAVAIL/mise-a-jour")"
  info "Mise à jour $VERSION_PRECEDENTE → paquet courant"
  interruptible dans_ns env COMPOSE_PROJECT_NAME="$PROJET" bash -c "cd '$NOUVEAU' && scripts/update-airgap.sh '$INST'" \
    || die "Mise à jour en échec."
  temoin_present || die "Données perdues pendant la mise à jour."
  ok "Mise à jour réussie, données conservées"
fi

if [ "${E2E:-0}" = 1 ]; then
  info "Tests de bout en bout sur l'installation"
  (cd "$ROOT/frontend" && interruptible dans_ns env E2E_BASE_URL="$BASE" E2E_ADMIN_TOKEN="$TOKEN" \
    PW_CHROMIUM_PATH="${PW_CHROMIUM_PATH:-/opt/pw-browsers/chromium}" npx playwright test --trace off --reporter=line) \
    || die "Tests de bout en bout en échec."
fi
if [ "${FORMATS:-0}" = 1 ]; then
  info "Parcours de tous les formats sur l'installation"
  (cd "$ROOT/backend" && interruptible dans_ns .venv/bin/python ../scripts/verifier-formats.py --base "$BASE") \
    || die "Parcours des formats en échec."
fi

if [ "${OPERATIONS:-0}" = 1 ]; then
  info "Redémarrage complet"
  inst "$INST" 'compose restart >/dev/null && scripts/verify-airgap.sh' >/dev/null || die "Redémarrage en échec."
  temoin_present || die "Données perdues au redémarrage."
  ok "Redémarrage : services sains, données conservées"

  info "Sauvegarde puis restauration"
  inst "$INST" "scripts/backup.sh '$TRAVAIL/sauvegardes'" >/dev/null || die "Sauvegarde en échec."
  ARCH="$(ls "$TRAVAIL"/sauvegardes/correcteur-*.tar.gz | head -n 1)"
  [ "$(stat -c %a "$TRAVAIL/sauvegardes")" = 700 ] || die "Répertoire de sauvegarde lisible par d'autres."
  api DELETE /api/v1/admin/dictionaries/essai-vierge >/dev/null
  temoin_present && die "Suppression témoin sans effet."
  # Clé de session régénérée (comme après une réinstallation) : la restauration doit remettre celle
  # de la sauvegarde, qui désigne les comptes de la base.
  inst "$INST" 'rm -f deploy/secrets/session_secret && head -c 48 /dev/urandom | base64 | tr -d "/+=\n" > deploy/secrets/session_secret' \
    || die "Préparation de la restauration en échec."
  inst "$INST" "echo o | scripts/restore.sh '$ARCH'" >/dev/null || die "Restauration en échec."
  inst "$INST" 'compose up -d --wait --wait-timeout 180 >/dev/null' || die "Redémarrage après restauration en échec."
  temoin_present || die "Restauration sans effet."
  inst "$INST" "tar -xzOf '$ARCH' ./session_secret | cmp -s - deploy/secrets/session_secret" \
    || die "Restauration : clé de session de la sauvegarde non remise."
  ok "Sauvegarde et restauration : dictionnaire et clé de session retrouvés"

  if [ -n "${PAQUET_PRECEDENT:-}" ]; then
    info "Retour arrière vers $VERSION_PRECEDENTE"
    interruptible dans_ns env COMPOSE_PROJECT_NAME="$PROJET" bash -c "cd '$INST' && scripts/retour-arriere.sh" \
      >/dev/null || die "Retour arrière en échec."
    [ "$(sed -n 's/^VERSION=//p' "$INST/deploy/.env" | tail -n 1)" = "$VERSION_PRECEDENTE" ] \
      || die "Retour arrière : VERSION non rétablie."
    inst "$INST" "compose ps --format '{{.Image}}' | grep -qx 'correcteur/api:$VERSION_PRECEDENTE'" \
      || die "Retour arrière : l'API de la version précédente n'est pas en service."
    temoin_present || die "Données perdues au retour arrière."
    ok "Retour arrière : version $VERSION_PRECEDENTE en service, données conservées"
  else
    warn "Retour arrière non essayé : aucun paquet de version précédente (PAQUET_PRECEDENT)."
  fi

  info "Désinstallation"
  inst "$INST" 'compose --profile "*" down -v --remove-orphans >/dev/null'
  [ -z "$(docker ps -aq --filter label=com.docker.compose.project=$PROJET)" ] || die "Conteneurs restants."
  [ -z "$(docker volume ls -q --filter label=com.docker.compose.project=$PROJET)" ] || die "Volumes restants."
  [ -z "$(docker network ls -q --filter label=com.docker.compose.project=$PROJET)" ] || die "Réseaux restants."
  ok "Désinstallation : aucun conteneur, volume ni réseau restant"
fi
ok "Installation vierge réussie à partir de $(basename "$BUNDLE") (démon isolé, sans Internet)"
