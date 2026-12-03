#!/bin/sh
# Génère la configuration nginx (système de fichiers en lecture seule : écrite dans /tmp).
set -eu
UPLOAD_BODY_MB=$(( ${MAX_UPLOAD_MB} * 20 + 5 ))
NGINX_RESOLVER="${NGINX_RESOLVER:-127.0.0.11}"
export UPLOAD_BODY_MB NGINX_RESOLVER
envsubst '${NGINX_RESOLVER} ${API_UPSTREAM} ${WEB_PORT} ${UPLOAD_BODY_MB} ${RATE_LIMIT_CHECK} ${RATE_LIMIT_UPLOAD}' \
  < /etc/nginx/correcteur.conf.template > /tmp/nginx.conf
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
