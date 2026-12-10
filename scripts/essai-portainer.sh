#!/usr/bin/env bash
# Essai réel de la stack Portainer : deploy/portainer/correcteur-stack.yml est déployé par
# Portainer CE (API REST) sous un nom de stack dédié, vérifié, puis tout est supprimé (stack,
# Portainer, volumes de l'essai). Aucune autre instance n'est arrêtée ni modifiée.
#   scripts/essai-portainer.sh        (images de la version présentes sur l'hôte : scripts/build.sh)
# Prérequis : image portainer/portainer-ce:lts présente (ou PORTAINER_IMAGE), ports 19000 et 18080
# libres sur 127.0.0.1. Portainer reçoit le socket Docker de l'hôte, comme en production.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
S="$(mktemp -d)"
NOM=correcteur-essai-portainer
STACK=cessaiportainer
PORT_P=19000
PORT_WEB=18080
P="http://127.0.0.1:$PORT_P/api"
TOK_DIR="$S/portainer-secret"
nettoyer() {
  if [ -n "${JWT:-}" ] && [ -n "${SID:-}" ]; then
    curl -fsS -X DELETE -H "Authorization: Bearer $JWT" "$P/stacks/$SID?endpointId=$EID" >/dev/null || true
  fi
  docker rm -f "$NOM" >/dev/null 2>&1 || true
  docker volume rm "$NOM-donnees" >/dev/null 2>&1 || true
  # Volumes de la stack (préfixés par son nom), si Portainer ne les a pas retirés.
  for v in $(docker volume ls -q --filter "label=com.docker.compose.project=$STACK"); do docker volume rm "$v" >/dev/null 2>&1 || true; done
  rm -rf "$S"
}
trap nettoyer EXIT
mkdir -p "$TOK_DIR"; chmod 0755 "$TOK_DIR"
head -c 32 /dev/urandom | base64 | tr -d '/+=\n' > "$TOK_DIR/admin_token"; chmod 0444 "$TOK_DIR/admin_token"
docker run -d --name "$NOM" -p "127.0.0.1:$PORT_P:9000" -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$NOM-donnees:/data" "${PORTAINER_IMAGE:-portainer/portainer-ce:lts}" --http-enabled >/dev/null
for _ in $(seq 60); do curl -fsS "$P/system/status" >/dev/null 2>&1 && break; sleep 1; done
echo "Portainer : $(curl -fsS "$P/system/status" | python3 -c 'import json,sys;print(json.load(sys.stdin)["Version"])')"
MDP="$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')"
SETUP="$(docker logs "$NOM" 2>&1 | sed -n 's/.*setup_token=\([A-Za-z0-9_-]*\).*/\1/p' | tail -n 1)"
curl -fsS -X POST "$P/users/admin/init" -H 'Content-Type: application/json' -H "X-Setup-Token: $SETUP" \
  -d "{\"Username\":\"admin\",\"Password\":\"$MDP\"}" >/dev/null
JWT="$(curl -fsS -X POST "$P/auth" -H 'Content-Type: application/json' \
  -d "{\"Username\":\"admin\",\"Password\":\"$MDP\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["jwt"])')"
EID="$(curl -fsS -X POST "$P/endpoints" -H "Authorization: Bearer $JWT" \
  -F Name=local -F EndpointCreationType=1 | python3 -c 'import json,sys;print(json.load(sys.stdin)["Id"])')"
echo "Environnement Docker local : $EID"
python3 - "$ROOT/deploy/portainer/correcteur-stack.yml" "$TOK_DIR/admin_token" "$PORT_WEB" "$STACK" > "$S/stack.json" <<'PY'
import json, sys
f, tok, port, nom = sys.argv[1:]
print(json.dumps({"Name": nom, "StackFileContent": open(f, encoding="utf-8").read(),
                  "Env": [{"name": "ADMIN_TOKEN_PATH", "value": tok}, {"name": "WEB_PORT", "value": port}]}))
PY
R="$(curl -sS -X POST "$P/stacks/create/standalone/string?endpointId=$EID" -H "Authorization: Bearer $JWT" \
  -H 'Content-Type: application/json' --data-binary @"$S/stack.json")"
SID="$(echo "$R" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d.get("Id",""))' 2>/dev/null || true)"
[ -n "$SID" ] || { echo "Création de la stack refusée : $R"; exit 1; }
echo "Stack créée : $SID"
for _ in $(seq 90); do
  n="$(docker ps --filter "label=com.docker.compose.project=$STACK" --filter health=healthy -q | wc -l)"
  [ "$n" -ge 4 ] && curl -fsS "http://127.0.0.1:$PORT_WEB/api/v1/health" >/dev/null 2>&1 && break
  sleep 3
done
docker ps --filter "label=com.docker.compose.project=$STACK" --format '{{.Names}} {{.Image}} {{.Status}}'
curl -fsS "http://127.0.0.1:$PORT_WEB/" | grep -q '<div id="root">' && echo "Interface servie"
curl -fsS -X POST "http://127.0.0.1:$PORT_WEB/api/v1/check" -H 'Content-Type: application/json' \
  -d '{"text":"Les enfant jouent dans le jardin.","options":{}}' | grep -q enfants && echo "Analyse : accord détecté"
T="$(cat "$TOK_DIR/admin_token")"
curl -fsS -o /dev/null "http://127.0.0.1:$PORT_WEB/api/v1/admin/status" -H "Authorization: Bearer $T" \
  && echo "Administration : jeton lu depuis le secret ADMIN_TOKEN_PATH accepté"
printf 'Bonjour, ce document contient une faute : il sont partis.\n' > "$S/essai-portainer.txt"
curl -fsS -X POST "http://127.0.0.1:$PORT_WEB/api/v1/documents" -F "files=@$S/essai-portainer.txt" \
  | python3 -c 'import json,sys;print("Dépôt de document :", json.load(sys.stdin)[0]["status"])'
echo "Essai Portainer réussi."
