# syntax=docker/dockerfile:1
# Service LanguageTool — LGPL-2.1-or-later (serveur HTTP officiel, non modifié)
ARG BASE_IMAGE=debian:trixie-slim

FROM ${BASE_IMAGE} AS fetch
ARG LT_VERSION=6.6
ARG LT_SHA256=53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631
ARG LT_URL=https://languagetool.org/download/LanguageTool-${LT_VERSION}.zip
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
COPY vendor/ /vendor/
RUN set -eux; f=/vendor/LanguageTool-${LT_VERSION}.zip; \
    if [ ! -f "$f" ]; then curl -fsSL -o "$f" "${LT_URL}"; fi; \
    echo "${LT_SHA256}  $f" | sha256sum -c -; \
    unzip -q "$f" -d /tmp/lt && mv /tmp/lt/LanguageTool-${LT_VERSION} /opt/languagetool
# Bibliothèques vulnérables remplacées par leur version corrective (même branche, empreintes fixées).
COPY bibliotheques.txt /bibliotheques.txt
RUN set -eu; grep -v '^#' /bibliotheques.txt | while read -r nom groupe artefact version sha; do \
      f="/vendor/maven/${artefact}-${version}.jar"; \
      if [ ! -f "$f" ]; then mkdir -p /vendor/maven; curl -fsSL -o "$f" \
        "https://repo1.maven.org/maven2/$(echo "$groupe" | tr . /)/${artefact}/${version}/${artefact}-${version}.jar"; fi; \
      echo "${sha}  $f" | sha256sum -c - >/dev/null; \
      [ -f "/opt/languagetool/libs/${nom}.jar" ] || { echo "libs/${nom}.jar absent de LanguageTool"; exit 1; }; \
      cp "$f" "/opt/languagetool/libs/${nom}.jar"; \
    done
# Modules absents du Class-Path du serveur HTTP (interface graphique, ligne de commande,
# outils, tests) : jamais chargés par HTTPServer, donc non livrés. Leur retrait est vérifié :
# l'étape échoue si l'un d'eux figure dans le manifeste de languagetool-server.jar.
RUN set -eu; cd /opt/languagetool; \
    unzip -p languagetool-server.jar META-INF/MANIFEST.MF | tr -d '\r' | sed ':a;N;$!ba;s/\n //g' \
      | sed -n 's/^Class-Path: //p' | tr ' ' '\n' > /tmp/classpath; \
    for j in languagetool.jar languagetool-commandline.jar testrules.sh testrules.bat \
             libs/languagetool-tools.jar libs/languagetool-core-tests.jar libs/junit.jar \
             libs/hamcrest-core.jar libs/jcommander.jar libs/morfologik-tools.jar \
             libs/commons-io.jar libs/commons-collections4.jar; do \
      if grep -qxF "$j" /tmp/classpath; then echo "$j requis par le serveur"; exit 1; fi; \
      rm "$j"; \
    done
# Remarque : les ressources des autres langues ne peuvent pas être retirées,
# LanguageTool instancie toutes les langues au démarrage (essai documenté dans WORKLOG.md).

FROM ${BASE_IMAGE}
LABEL org.opencontainers.image.title="correcteur-languagetool" \
      org.opencontainers.image.licenses="LGPL-2.1-or-later"
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends openjdk-21-jre-headless curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /nonexistent --shell /usr/sbin/nologin correcteur
COPY --from=fetch /opt/languagetool /opt/languagetool
COPY server.properties entrypoint.sh /opt/lt-config/
ENV LT_HEAP=1g LT_PORT=8010 LT_NGRAMS_DIR=/ngrams
USER 10001
EXPOSE 8010
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD curl -fsS -o /dev/null "http://127.0.0.1:${LT_PORT}/v2/languages" || exit 1
ENTRYPOINT ["/bin/sh", "/opt/lt-config/entrypoint.sh"]
