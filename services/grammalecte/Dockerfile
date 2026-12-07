# syntax=docker/dockerfile:1
# Service Grammalecte — GPL-3.0-or-later (voir LICENSE dans ce dossier)
ARG BASE_IMAGE=debian:trixie-slim

FROM ${BASE_IMAGE} AS fetch
ARG GRAMMALECTE_VERSION=2.3.0
ARG GRAMMALECTE_SHA256=aaa4219704857778038ecc1db18f6a907994c0125b8e762dcecc69130280684f
ARG GRAMMALECTE_URL=https://www.grammalecte.net/zip/Grammalecte-fr-v${GRAMMALECTE_VERSION}.zip
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
# Si l'archive est présente dans vendor/ (reconstruction hors ligne), elle est utilisée en priorité.
COPY vendor/ /vendor/
RUN set -eux; f=/vendor/Grammalecte-fr-v${GRAMMALECTE_VERSION}.zip; \
    if [ ! -f "$f" ]; then curl -fsSL -o "$f" "${GRAMMALECTE_URL}"; fi; \
    echo "${GRAMMALECTE_SHA256}  $f" | sha256sum -c -; \
    mkdir -p /src && unzip -q "$f" -d /src; \
    rm -f /src/grammalecte/bottle.py

FROM ${BASE_IMAGE}
LABEL org.opencontainers.image.title="correcteur-grammalecte" \
      org.opencontainers.image.licenses="GPL-3.0-or-later"
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /nonexistent --shell /usr/sbin/nologin correcteur
COPY --from=fetch /src/grammalecte /opt/grammalecte/grammalecte

COPY server.py LICENSE /opt/service/
RUN python3 -m compileall -q /opt/grammalecte /opt/service
ENV GRAMMALECTE_PATH=/opt/grammalecte PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    GL_PORT=8080 GL_WORKERS=2
USER 10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=4).status==200 else 1)"
CMD ["python3", "/opt/service/server.py"]
