# shellcheck shell=bash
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
  # Nom résolu par Compose (registre, IA_VERSION, VERSION) ; modèle factice : seul le nom est lu.
  local env=(); [ -f "$ENV_FILE" ] && env=(--env-file "$ENV_FILE")
  IA_MODELE_FICHIER=nom IA_MODELE_DIR=/nonexistent docker compose -f "$COMPOSE_FILE" \
    -f "$(dirname "$COMPOSE_FILE")/docker-compose.ia.yml" "${env[@]}" config --images | grep 'correcteur/ia:'
}
# Registre interne : REGISTRY de l'environnement, sinon celui de deploy/.env (vide : images locales).
registry() {
  local r="${REGISTRY:-}"
  [ -z "$r" ] && [ -f "$ENV_FILE" ] && r="$(sed -n 's/^REGISTRY=//p' "$ENV_FILE" | tail -n 1 | tr -d "\"'")"
  echo "$r"
}
# Étiquette les images chargées depuis images/liste.txt avec le préfixe du registre et les y pousse.
push_registry() {
  local r img target
  r="$(registry)"
  [ -n "$r" ] || return 0
  while read -r img; do
    target="${r%/}/${img}"
    docker tag "$img" "$target" && docker push "$target"
  done < "$1"
  ok "Images poussées vers ${r%/}/ (REGISTRY=${r%/}/ dans deploy/.env pour les utiliser)"
}
# Liste des images (nom:étiquette) déclarées dans le fichier Compose, après interpolation.
images() { compose config --images | sort -u; }
need() { command -v "$1" >/dev/null 2>&1 || die "Commande requise introuvable : $1"; }
# Arrêt de toute la descendance d'un processus (interruption d'un essai : rien ne doit survivre).
tuer_descendants() {
  local p
  for p in $(pgrep -P "${1:-$$}" 2>/dev/null); do tuer_descendants "$p"; kill -TERM "$p" 2>/dev/null || true; done
}
# Exécute une commande longue de façon interruptible : bash ne traite un signal qu'après la fin
# d'une commande au premier plan, mais interrompt immédiatement « wait ».
interruptible() { "$@" & wait $!; }
