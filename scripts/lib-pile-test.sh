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
  bancs-finaux)
    # Bancs de publication : corpus dev et test, toutes configurations, performances sur textes longs.
    # Le corpus test sert uniquement à mesurer (jamais à ajuster les règles).
    VERSION="$(sed -n 's/^VERSION=//p' "$ENV_FILE")"
    for split in dev test; do
      PROJET="$COMPOSE_PROJECT_NAME" IMAGE="${VALIDATION_PREFIXE}correcteur/api:$VERSION" OUT="$VALIDATION_RAPPORT" \
        "$ROOT/evaluation/benchmark-docker.sh" --split "$split" --perf --output "/out/banc-$split-complet.json"
    done
    python3 "$ROOT/evaluation/non_regression.py" "$VALIDATION_RAPPORT/banc-dev-complet.json"
    python3 "$ROOT/evaluation/non_regression.py" "$VALIDATION_RAPPORT/banc-test-complet.json" \
      --reference "$ROOT/evaluation/results/test.json"
    ;;
  option)
    # Essai d'une fonction facultative : la pile est relancée avec le fichier complémentaire,
    # la fonction est vérifiée, puis la configuration standard est rétablie.
    n="${2:?nom du complément}"
    extra=()
    manque() { echo "Données de la fonction « $n » absentes : $1"; exit 77; }
    case "$n" in
      auth) extra=(AUTH_MODE=ldap "LDAP_URL=ldaps://annuaire.invalid:636"
                   "LDAP_MODELE_DN=uid={identifiant},ou=personnes,dc=exemple,dc=fr" COOKIE_SECURE=false) ;;
      lexique) [ -f "${VALIDATION_LEXIQUE_DIR:-/x}/lexique-fr.sqlite" ] || manque "VALIDATION_LEXIQUE_DIR (lexique-fr.sqlite)"
               extra=("LEXIQUE_DIR=$VALIDATION_LEXIQUE_DIR") ;;
      ocr-best) [ -f "${VALIDATION_TESSDATA_DIR:-/x}/fra.traineddata" ] || manque "VALIDATION_TESSDATA_DIR (fra.traineddata)"
                extra=("TESSDATA_DIR=$VALIDATION_TESSDATA_DIR") ;;
      ngrams) [ -d "${VALIDATION_NGRAMS_DIR:-/x}/fr" ] || manque "VALIDATION_NGRAMS_DIR (sous-répertoire fr)"
              extra=("NGRAMS_DIR=$VALIDATION_NGRAMS_DIR") ;;
      ia) [ -f "${VALIDATION_IA_MODELE:-/x}" ] || manque "VALIDATION_IA_MODELE (fichier GGUF)"
          extra=("IA_MODELE_DIR=$(dirname "$VALIDATION_IA_MODELE")" "IA_MODELE_FICHIER=$(basename "$VALIDATION_IA_MODELE")") ;;
      *) die "Complément inconnu : $n" ;;
    esac
    cp "$ENV_FILE" "$ENV_FILE.standard"
    retablir() { mv "$ENV_FILE.standard" "$ENV_FILE"; compose up -d --no-build --pull never --remove-orphans --wait --wait-timeout 300 >/dev/null; }
    trap retablir EXIT
    sed -i '/^COMPOSE_COMPLEMENTS=/d' "$ENV_FILE"
    { echo "COMPOSE_COMPLEMENTS=$n"; printf '%s\n' "${extra[@]}"; } >> "$ENV_FILE"
    compose up -d --no-build --pull never --remove-orphans --wait --wait-timeout 600
    PORT="$(sed -n 's/^WEB_PORT=//p' "$ENV_FILE" | tail -n 1)"; B="http://127.0.0.1:$PORT"
    cfg="$(curl -fsS "$B/api/v1/config")"
    j() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
    case "$n" in
      auth)
        [ "$(echo "$cfg" | j 'd["auth"]["mode"]')" = ldap ] || die "Mode d'authentification non actif."
        code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "$B/api/v1/check" -H 'Content-Type: application/json' -d '{"text":"Essai."}')"
        [ "$code" = 401 ] || die "Analyse accessible sans session (HTTP $code)."
        code="$(curl -s -o /tmp/ldap.$$ -w '%{http_code}' -X POST "$B/api/v1/auth/ldap" -H 'Content-Type: application/json' \
          -d '{"identifiant":"essai","mot_de_passe":"essai-incorrect"}')"
        case "$code" in 401|503) ;; *) die "Échec de connexion LDAP mal géré (HTTP $code)." ;; esac
        rm -f /tmp/ldap.$$
        ok "auth : analyse refusée sans session (401), annuaire injoignable géré (HTTP $code)" ;;
      lexique)
        [ "$(echo "$cfg" | j 'd["features"]["lexique"]')" = True ] || die "Lexique non détecté."
        curl -fsS -X POST "$B/api/v1/tools/definitions" -H 'Content-Type: application/json' -d '{"word":"maison"}' \
          | j 'len(d["entrees"])' | grep -qv '^0$' || die "Aucune définition pour « maison »."
        ok "lexique : définitions servies" ;;
      ocr-best)
        compose exec -T api sh -c 'test -r /tessdata/fra.traineddata && tesseract --list-langs 2>&1 | grep -qx fra' \
          || die "Modèle tessdata_best non utilisé."
        (cd "$ROOT/backend" && uv run --frozen python ../scripts/verifier-formats.py --base "$B" --sortie "$VALIDATION_RAPPORT/formats-ocr-best.json")
        ok "ocr-best : modèle monté, parcours des formats réussi" ;;
      ngrams)
        compose exec -T languagetool sh -c 'test -d /ngrams/fr && grep -qx "languageModel=/ngrams" /tmp/lt-server.properties' \
          || die "Données n-grammes non chargées par LanguageTool."
        curl -fsS -X POST "$B/api/v1/check" -H 'Content-Type: application/json' -d '{"text":"Les enfant jouent.","options":{}}' \
          | grep -q enfants || die "Analyse en échec avec les n-grammes."
        ok "ngrams : données montées, analyse fonctionnelle" ;;
      ia)
        [ "$(echo "$cfg" | j 'd["features"]["relecture_ia"]')" = True ] || die "Relecture non annoncée."
        r="$(curl -fsS -m 300 -X POST "$B/api/v1/relecture" -H 'Content-Type: application/json' -d '{"text":"Les enfant joue dans le jardin."}')"
        echo "$r" | j 'd["modifications"]' | grep -q enfants || die "Relecture sans la correction attendue."
        echo "$r" | j 'd["secondes"]'
        ok "ia : relecture fonctionnelle, aucun accès réseau (réseau interne ia)" ;;
    esac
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
