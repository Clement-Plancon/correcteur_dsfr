# Fonctions communes aux scripts d'exploitation (à sourcer).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker-compose.yml}"
ENV_FILE="${ENV_FILE:-$ROOT/deploy/.env}"
info() { printf '\033[1;34m»\033[0m %s\n' "$*"; }
ok() { printf '\033[1;32m✓\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31m✗\033[0m %s\n' "$*" >&2; exit 1; }
# Fichiers complémentaires retenus par l'exploitant (deploy/.env, par exemple
# COMPOSE_COMPLEMENTS=auth,ia) : docker-compose.<nom>.yml, utilisés par tous les scripts.
complements() {
  [ -f "$ENV_FILE" ] || return 0
  sed -n 's/^COMPOSE_COMPLEMENTS=//p' "$ENV_FILE" | tail -n 1 | tr -d "\"'" | tr ',' ' '
}
compose() {
  local args=(-f "$COMPOSE_FILE") c f
  for c in $(complements); do
    f="$(dirname "$COMPOSE_FILE")/docker-compose.$c.yml"
    [ -f "$f" ] || die "Fichier complémentaire introuvable : $f (COMPOSE_COMPLEMENTS)"
    args+=(-f "$f")
  done
  [ -f "$ENV_FILE" ] && args+=(--env-file "$ENV_FILE")
  docker compose "${args[@]}" "$@"
}
# Images facultatives livrées dans le paquet hors ligne même si l'instance ne les utilise pas.
optional_images() {
  echo "correcteur/ia:$(sed -n 's/.*IA_VERSION:-\([^}]*\)}.*/\1/p' "$ROOT/deploy/docker-compose.ia.yml")"
}
# Liste des images (nom:étiquette) déclarées dans le fichier Compose, après interpolation.
images() { compose config --images | sort -u; }
need() { command -v "$1" >/dev/null 2>&1 || die "Commande requise introuvable : $1"; }
