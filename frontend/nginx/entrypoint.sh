#!/bin/sh
# Génère la configuration nginx (système de fichiers en lecture seule : écrite dans /tmp).
set -eu
UPLOAD_BODY_MB=$(( ${MAX_UPLOAD_MB} * 20 + 5 ))
NGINX_RESOLVER="${NGINX_RESOLVER:-127.0.0.11}"
# Mandataires inverses de confiance (adresses ou réseaux CIDR séparés par des espaces ou des
# virgules) : l'adresse du client est alors lue dans X-Forwarded-For, afin que la limitation
# de débit s'applique à chaque utilisateur et non au mandataire.
REAL_IP_CONF=""
for p in $(echo "${TRUSTED_PROXIES:-}" | tr ',' ' '); do
  case "$p" in
    *[!0-9a-fA-F.:/]*) echo "TRUSTED_PROXIES : valeur invalide ($p)" >&2; exit 1 ;;
  esac
  REAL_IP_CONF="${REAL_IP_CONF}set_real_ip_from ${p}; "
done
[ -n "$REAL_IP_CONF" ] && REAL_IP_CONF="${REAL_IP_CONF}real_ip_header X-Forwarded-For; real_ip_recursive on;"
export UPLOAD_BODY_MB NGINX_RESOLVER REAL_IP_CONF
envsubst '${NGINX_RESOLVER} ${API_UPSTREAM} ${WEB_PORT} ${UPLOAD_BODY_MB} ${RATE_LIMIT_CHECK} ${RATE_LIMIT_UPLOAD} ${REAL_IP_CONF}' \
  < /etc/nginx/correcteur.conf.template > /tmp/nginx.conf
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
