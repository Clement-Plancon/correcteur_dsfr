#!/usr/bin/env bash
# Pile Docker de test indépendante, utilisée par scripts/validate.sh dans un instantané du dépôt.
#
#   scripts/lib-pile-test.sh configurer|construire|demarrer|banc|arreter
#
# Variables (fournies par validate.sh) :
#   COMPOSE_PROJECT_NAME   projet dédié, obligatoirement préfixé « correcteur-val- » : conteneurs,
#                          réseaux et volumes de la pile ne portent que ce nom ;
#   VALIDATION_PREFIXE     préfixe des images construites (validation.local/<arbre>/) : les images de
#                          test ne remplacent jamais celles d'une instance (correcteur/…) ;
#   VALIDATION_RAPPORT     répertoire du rapport ; VALIDATION_MODE quick|full|release ;
#   VALIDATION_ENV_SOURCE  deploy/.env du poste (miroirs, certificat de construction), facultatif.
# Aucune commande globale (prune, suppression d'images d'autres instances) n'est jamais lancée :
# « arreter » ne supprime que le projet dédié et les images portant le préfixe de validation.
source "$(dirname "$0")/lib.sh"
need docker
case "${COMPOSE_PROJECT_NAME:-}" in
  correcteur-val-*) ;;
  *) die "COMPOSE_PROJECT_NAME doit commencer par correcteur-val- (reçu : « ${COMPOSE_PROJECT_NAME:-} »)." ;;
esac
case "${VALIDATION_PREFIXE:-}" in
  validation.local/*/) ;;
  *) die "VALIDATION_PREFIXE invalide : « ${VALIDATION_PREFIXE:-} »." ;;
esac
[ "$ROOT" != "$(git -C "$ROOT" rev-parse --show-toplevel 2>/dev/null)" ] || [ "${VALIDATION_SUR_DEPOT:-0}" = 1 ] \
  || die "La pile de test s'exécute dans un instantané (build/validation/arbres/…), pas dans le dépôt."

port_libre() { python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])'; }

case "${1:-}" in
  configurer)
    src="${VALIDATION_ENV_SOURCE:-}"; [ -f "$src" ] || src="$ROOT/deploy/.env.example"
    grep -vE '^(WEB_BIND|WEB_PORT|REGISTRY|COMPOSE_COMPLEMENTS|COMPOSE_PROFILES|CONVERTER_ENABLED|ADMIN_TOKEN_PATH|VERSION)=' \
      "$src" > "$ENV_FILE"
    {
      echo "# Pile de test $COMPOSE_PROJECT_NAME (générée par scripts/lib-pile-test.sh)"
      echo "VERSION=$(sed -n 's/^VERSION=//p' "$ROOT/deploy/.env.example")"
      echo "WEB_BIND=127.0.0.1"
      echo "WEB_PORT=$(port_libre)"
      echo "REGISTRY=$VALIDATION_PREFIXE"
      echo "COMPOSE_PROFILES=conversion"
      echo "CONVERTER_ENABLED=true"
      echo "COMPOSE_COMPLEMENTS=${VALIDATION_COMPLEMENTS:-}"
      echo "ADMIN_TOKEN_PATH=./secrets/admin_token"
    } >> "$ENV_FILE"
    "$ROOT/scripts/init-secrets.sh"
    compose config -q
    ok "Projet $COMPOSE_PROJECT_NAME, port $(sed -n 's/^WEB_PORT=//p' "$ENV_FILE"), images ${VALIDATION_PREFIXE}…"
    ;;
  construire)
    if [ "${VALIDATION_MODE:-full}" = release ]; then
      IA=1 SBOM=1 "$ROOT/scripts/build.sh" --no-cache
    else
      IA=0 SBOM=0 "$ROOT/scripts/build.sh"
    fi
    for img in $(images); do
      case "$img" in "$VALIDATION_PREFIXE"*) ;; *) die "Image hors préfixe de validation : $img" ;; esac
    done
    ;;
  demarrer)
    compose up -d --no-build --pull never --wait --wait-timeout 300
    compose ps --format '{{.Service}} {{.Health}}'
    ;;
  banc)
    VERSION="$(sed -n 's/^VERSION=//p' "$ENV_FILE")"
    PROJET="$COMPOSE_PROJECT_NAME" IMAGE="${VALIDATION_PREFIXE}correcteur/api:$VERSION" OUT="$VALIDATION_RAPPORT" \
      "$ROOT/evaluation/benchmark-docker.sh" --split dev --configs optimisee --output /out/banc-dev.json
    python3 "$ROOT/evaluation/non_regression.py" "$VALIDATION_RAPPORT/banc-dev.json"
    ;;
  arreter)
    compose down -v --remove-orphans --timeout 20 || true
    reste="$(docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")"
    [ -z "$reste" ] || die "Conteneurs du projet encore présents : $reste"
    mapfile -t imgs < <(docker images --format '{{.Repository}}:{{.Tag}}' | grep -F "$VALIDATION_PREFIXE" | grep "^$VALIDATION_PREFIXE" || true)
    for img in "${imgs[@]}"; do docker rmi "$img" >/dev/null || warn "Image conservée (utilisée) : $img"; done
    ok "Projet $COMPOSE_PROJECT_NAME supprimé (conteneurs, réseaux, volumes) ; ${#imgs[@]} image(s) de test retirée(s)."
    ;;
  *) die "Sous-commande attendue : configurer|construire|demarrer|banc|arreter" ;;
esac
