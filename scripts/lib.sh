# Fonctions communes aux scripts d'exploitation (à sourcer).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker-compose.yml}"
ENV_FILE="${ENV_FILE:-$ROOT/deploy/.env}"
info() { printf '\033[1;34m»\033[0m %s\n' "$*"; }
ok() { printf '\033[1;32m✓\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31m✗\033[0m %s\n' "$*" >&2; exit 1; }
compose() {
  local args=(-f "$COMPOSE_FILE")
  [ -f "$ENV_FILE" ] && args+=(--env-file "$ENV_FILE")
  docker compose "${args[@]}" "$@"
}
# Liste des images (nom:étiquette) déclarées dans le fichier Compose, après interpolation.
images() { compose config --images | sort -u; }
need() { command -v "$1" >/dev/null 2>&1 || die "Commande requise introuvable : $1"; }
