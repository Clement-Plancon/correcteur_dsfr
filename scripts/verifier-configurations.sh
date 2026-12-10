#!/usr/bin/env bash
# Validation statique des configurations, sans démon Docker ni réseau :
#   - syntaxe de tous les scripts shell et des hooks Git (bash -n) ;
#   - fichiers Docker Compose : base seule, chaque fichier complémentaire, toutes les combinaisons
#     documentées (docker compose config, sur une copie de deploy/.env.example) ;
#   - JSON versionnés lisibles ; YAML lisibles si PyYAML est présent sur le poste.
#   scripts/verifier-configurations.sh            (depuis la racine du dépôt ou d'un instantané)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
fail=0
ko() { printf 'ÉCHEC : %s\n' "$*"; fail=1; }

for f in scripts/*.sh .githooks/* evaluation/*.sh services/*/*.sh; do
  [ -f "$f" ] || continue
  head -n 1 "$f" | grep -q 'bash\|sh$' || continue
  bash -n "$f" 2>&1 || ko "syntaxe de $f"
done

if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  cp deploy/.env.example "$tmp/.env"
  # Valeurs fictives des variables exigées par les fichiers complémentaires (syntaxe seulement).
  cat >> "$tmp/.env" <<EOF2
AUTH_MODE=oidc
IA_MODELE_DIR=$tmp/modele
IA_MODELE_FICHIER=modele.gguf
LEXIQUE_DIR=$tmp/lexique
NGRAMS_DIR=$tmp/ngrams
TESSDATA_DIR=$tmp/tessdata
AUTH_SECRET_PATH=$tmp/secrets/auth_secret
SESSION_SECRET_PATH=$tmp/secrets/session_secret
EOF2
  mkdir -p "$tmp/secrets"
  base=(-f deploy/docker-compose.yml)
  verif() {  # libellé fichiers…
    local lib="$1"; shift
    if ADMIN_TOKEN_PATH="$tmp/secrets/admin_token" docker compose "$@" --env-file "$tmp/.env" config -q 2>"$tmp/err"; then
      echo "compose : $lib"
    else
      ko "compose : $lib — $(head -c 400 "$tmp/err")"
    fi
  }
  touch "$tmp/secrets/admin_token"
  verif "standard" "${base[@]}"
  tous=()
  for c in deploy/docker-compose.*.yml; do
    n="$(basename "$c" .yml)"; n="${n#docker-compose.}"
    verif "standard + $n" "${base[@]}" -f "$c"
    tous+=(-f "$c")
  done
  verif "configuration complète (tous les compléments)" "${base[@]}" "${tous[@]}"
  # Stack Portainer : à jour par rapport à deploy/docker-compose.yml, valide et autonome
  # (aucun chemin relatif ni contexte de construction), y compris avec chaque complément.
  python3 scripts/portainer-stack.py --verifier >/dev/null || ko "stack Portainer non régénérée (scripts/portainer-stack.py)"
  verif "stack Portainer" -f deploy/portainer/correcteur-stack.yml
  grep -q 'build:\|\./' deploy/portainer/correcteur-stack.yml && ko "stack Portainer : construction ou chemin relatif"
  for c in deploy/docker-compose.*.yml; do
    n="$(basename "$c" .yml)"; n="${n#docker-compose.}"
    python3 scripts/portainer-stack.py --complement "$n" --sortie "$tmp/stack-$n.yml" >/dev/null \
      && verif "stack Portainer + $n" -f "$tmp/stack-$n.yml" || ko "stack Portainer + $n"
  done
else
  echo "docker compose absent : fichiers Compose non vérifiés."
  exit 77
fi

git ls-files -z '*.json' | while IFS= read -r -d '' j; do
  python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$j" 2>/dev/null || { echo "ÉCHEC : JSON illisible $j"; exit 1; }
done || fail=1
if python3 -c 'import yaml' 2>/dev/null; then
  git ls-files -z '*.yml' '*.yaml' | while IFS= read -r -d '' y; do
    python3 -c 'import sys,yaml; list(yaml.safe_load_all(open(sys.argv[1])))' "$y" 2>/dev/null || { echo "ÉCHEC : YAML illisible $y"; exit 1; }
  done || fail=1
else
  echo "PyYAML absent : YAML hors Compose non vérifiés (publiccode.yml, modèles)."
fi
[ "$fail" = 0 ] && echo "Configurations valides." || exit 1
