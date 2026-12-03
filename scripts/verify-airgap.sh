#!/usr/bin/env bash
# Vérifie une installation : santé des services, analyse de bout en bout, isolement réseau,
# absence du texte analysé dans les journaux, utilisateurs non privilégiés, absence de ressource
# distante dans l'interface.
source "$(dirname "$0")/lib.sh"
need docker; need curl
PORT="$(grep -E '^WEB_PORT=' "$ENV_FILE" 2>/dev/null | cut -d= -f2 || true)"; PORT="${PORT:-8080}"
BASE="${BASE_URL:-http://127.0.0.1:$PORT}"
fail=0
check() { if eval "$2"; then ok "$1"; else warn "ÉCHEC : $1"; fail=1; fi; }

info "Attente de la disponibilité des services (2 min max)"
for _ in $(seq 60); do
  unhealthy=$(compose ps --format '{{.Service}} {{.Health}}' | grep -vc ' healthy$' || true)
  [ "$unhealthy" = 0 ] && break; sleep 2
done
check "Tous les conteneurs sont « healthy »" '[ "$(compose ps --format "{{.Health}}" | grep -vc "^healthy$")" = 0 ]'
check "Interface servie ($BASE)" 'curl -fsS -o /dev/null "$BASE/"'
check "En-tête CSP présent" 'curl -fsSI "$BASE/" | grep -qi "content-security-policy"'
# Texte témoin unique : il ne doit apparaître dans aucun journal.
TEMOIN="Temoin$(date +%s)$RANDOM"
resp=$(curl -fsS -X POST "$BASE/api/v1/check" -H 'Content-Type: application/json' \
  -d '{"text":"Les enfant jouent dans le jardin '"$TEMOIN"'.","options":{}}' || true)
check "Analyse de bout en bout (accord détecté)" 'echo "$resp" | grep -q "enfants"'
check "Aucun moteur en mode dégradé" 'echo "$resp" | grep -q "\"degraded\":false"'
sleep 1
check "Texte analysé absent des journaux de tous les conteneurs" '! compose logs --no-color 2>&1 | grep -q "$TEMOIN"'
PROJECT="$(compose config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')"
check "Réseau « interne » sans sortie (internal: true)" \
  '[ "$(docker network inspect "${PROJECT}_interne" -f "{{.Internal}}")" = true ]'
SERVICES="$(compose ps --format '{{.Service}}' | sort | tr '\n' ' ')"
INTERNES="$(echo "$SERVICES" | tr ' ' '\n' | grep -vx 'web' | grep -v '^$' | tr '\n' ' ')"
for s in $INTERNES; do
  check "Service $s rattaché au seul réseau interne" \
    '[ "$(docker inspect "$(compose ps -q '"$s"')" -f "{{range \$k, \$v := .NetworkSettings.Networks}}{{\$k}} {{end}}")" = "${PROJECT}_interne " ]'
done
check "Échec effectif d'une connexion sortante depuis l'API" \
  "! compose exec -T api python3 -c 'import urllib.request; urllib.request.urlopen(\"https://example.org\", timeout=5)' >/dev/null 2>&1"
for s in $SERVICES; do
  check "Service $s exécuté sans privilège (uid ≠ 0)" "[ \"\$(compose exec -T $s id -u)\" != 0 ]"
done
check "Aucune référence à une ressource distante dans l'interface" \
  '! curl -fsS "$BASE/" | grep -Eio "(src|href)=\"https?://[^\"]+" | grep -v "$BASE"'
check "Seul le service web publie un port" \
  '[ -z "$(for s in $INTERNES; do docker port "$(compose ps -q $s)"; done)" ]'
[ "$fail" = 0 ] && ok "Vérification réussie." || die "Vérification en échec."
