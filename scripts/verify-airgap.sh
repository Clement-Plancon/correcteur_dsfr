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
# Chaque type de réponse (page, ressource statique, API) porte tous les en-têtes de sécurité.
ASSET="$(curl -fsS "$BASE/" | grep -o '/assets/[^"]*\.js' | head -n 1)"
for chemin in / "$ASSET" /api/v1/health; do
  check "En-têtes de sécurité complets : ${chemin%%-*}" \
    "h=\$(curl -fsS -D - -o /dev/null '$BASE$chemin' | tr 'A-Z' 'a-z'); for e in content-security-policy x-content-type-options x-frame-options referrer-policy permissions-policy cross-origin-opener-policy cross-origin-resource-policy; do echo \"\$h\" | grep -q \"^\$e:\" || exit 1; done"
done
# Texte témoin unique : il ne doit apparaître dans aucun journal.
TEMOIN="Temoin$(date +%s)$RANDOM"
# shellcheck disable=SC2034 # lue par check (eval)
resp=$(curl -fsS -X POST "$BASE/api/v1/check" -H 'Content-Type: application/json' \
  -d '{"text":"Les enfant jouent dans le jardin '"$TEMOIN"'.","options":{}}' || true)
check "Analyse de bout en bout (accord détecté)" 'echo "$resp" | grep -q "enfants"'
check "Aucun moteur en mode dégradé" 'echo "$resp" | grep -q "\"degraded\":false"'
sleep 1
check "Texte analysé absent des journaux de tous les conteneurs" '! compose logs --no-color 2>&1 | grep -q "$TEMOIN"'
PROJECT="$(compose config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')"
for net in liaison_api moteurs conversion; do
  check "Réseau « $net » sans sortie (internal: true)" \
    '[ "$(docker network inspect "${PROJECT}_$net" -f "{{.Internal}}")" = true ]'
done
check "Réseau « front » sans traduction d'adresse sortante" \
  '[ "$(docker network inspect "${PROJECT}_front" -f "{{index .Options \"com.docker.network.bridge.enable_ip_masquerade\"}}")" = false ]'
SERVICES="$(compose ps --format '{{.Service}}' | sort | tr '\n' ' ')"
# shellcheck disable=SC2034 # lue par check (eval)
INTERNES="$(echo "$SERVICES" | tr ' ' '\n' | grep -vx 'web' | grep -v '^$' | tr '\n' ' ')"
attendus() {
  case "$1" in
    web) echo "front liaison_api" ;;
    api) echo "conversion liaison_api moteurs" ;;
    languagetool|grammalecte) echo "moteurs" ;;
    convertisseur) echo "conversion" ;;
  esac
}
reseaux() {
  docker inspect "$(compose ps -q "$1")" -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' |
    tr ' ' '\n' | grep -v '^$' | sed "s/^${PROJECT}_//" | sort | tr '\n' ' ' | sed 's/ $//'
}
for s in $SERVICES; do
  check "Service $s rattaché à ses seuls réseaux ($(attendus "$s"))" '[ "$(reseaux '"$s"')" = "$(attendus '"$s"')" ]'
done
# Tentative de connexion (bash, /dev/tcp) bornée à 5 s ; code 0 si la connexion aboutit.
connexion() {  # service hôte port
  compose exec -T "$1" bash -c '(exec 3<>"/dev/tcp/$0/$1") 2>/dev/null & p=$!
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 $p 2>/dev/null || { wait $p; exit $?; }; sleep 0.5; done
    kill $p 2>/dev/null; exit 1' "$2" "$3" >/dev/null 2>&1
}
# Connexion sortante réelle vers une adresse IP publique (aucune résolution DNS nécessaire).
for s in $SERVICES; do
  check "Échec effectif d'une connexion sortante depuis $s" "! connexion $s 1.1.1.1 443"
done
# Témoin positif : la même tentative, depuis un conteneur jetable de l'image de l'API placé sur le
# réseau par défaut de l'hôte. S'il joint Internet, les échecs ci-dessus prouvent l'isolement par
# la configuration ; sinon, ils ne prouvent que l'absence de route depuis l'hôte (cas d'un
# serveur hors ligne), ce qui est indiqué tel quel.
IMAGE_API="$(docker inspect "$(compose ps -q api)" -f '{{.Config.Image}}')"
if docker run --rm --network bridge --entrypoint bash "$IMAGE_API" -c \
    '(exec 3<>/dev/tcp/1.1.1.1/443) 2>/dev/null & p=$!; for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 $p 2>/dev/null || { wait $p; exit $?; }; sleep 0.5; done; kill $p; exit 1' \
    >/dev/null 2>&1; then
  ok "Témoin positif : un conteneur hors des réseaux de l'application joint Internet ; les échecs ci-dessus sont dus à l'isolement configuré"
else
  warn "Témoin positif non concluant : l'hôte lui-même ne joint pas Internet (attendu sur un serveur hors ligne) ; les échecs de connexion ci-dessus ne démontrent alors que l'absence de route, l'isolement configuré reste vérifié par les réseaux « internal »"
fi
check "Le service web ne joint ni les moteurs ni le convertisseur" \
  "! connexion web languagetool 8010 && ! connexion web grammalecte 8080 && ! connexion web convertisseur 8090"
check "Contrôle : le service web joint l'API" "connexion web api 8000"
# Confinement du sous-processus documentaire (Landlock) : essai réel dans le conteneur de l'API.
confine='import os, sys, tempfile
from correcteur.documents.confinement import confine
d = tempfile.mkdtemp()
abi = confine(d)
for f in ("/run/secrets/admin_token", "/data"):
    try:
        os.listdir(f) if os.path.isdir(f) else open(f).read()
        sys.exit(2)
    except PermissionError:
        pass
sys.exit(0 if abi >= 4 else 3)'
check "Sous-processus documentaire confiné (secrets et base inaccessibles)" \
  "compose exec -T api python3 -c '$confine' >/dev/null 2>&1"
for s in $SERVICES; do
  check "Service $s exécuté sans privilège (uid ≠ 0)" "[ \"\$(compose exec -T $s id -u)\" != 0 ]"
done
check "Aucune référence à une ressource distante dans l'interface" \
  '! curl -fsS "$BASE/" | grep -Eio "(src|href)=\"https?://[^\"]+" | grep -v "$BASE"'
check "Seul le service web publie un port" \
  '[ -z "$(for s in $INTERNES; do docker port "$(compose ps -q $s)"; done)" ]'
[ "$fail" = 0 ] && ok "Vérification réussie." || die "Vérification en échec."
