#!/bin/sh
# Démarre le serveur HTTP LanguageTool sans accès réseau sortant.
# Les données n-grammes françaises sont activées si le répertoire $LT_NGRAMS_DIR/fr existe.
set -eu
CONF=/tmp/lt-server.properties
cp /opt/lt-config/server.properties "$CONF"
if [ -d "${LT_NGRAMS_DIR}/fr" ]; then
  echo "languageModel=${LT_NGRAMS_DIR}" >> "$CONF"
  echo "LanguageTool : données n-grammes activées (${LT_NGRAMS_DIR})"
else
  echo "LanguageTool : pas de données n-grammes (optionnelles)"
fi
exec java -Xms256m -Xmx"${LT_HEAP}" -XX:+UseSerialGC -Djava.awt.headless=true \
  -cp /opt/languagetool/languagetool-server.jar org.languagetool.server.HTTPServer \
  --config "$CONF" --port "${LT_PORT}" --public
