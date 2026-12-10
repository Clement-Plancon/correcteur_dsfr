# syntax=docker/dockerfile:1
# Service API (FastAPI) — EUPL-1.2. Image Debian 13, utilisateur non privilégié.
ARG BASE_IMAGE=debian:trixie-slim

FROM ${BASE_IMAGE} AS build
ENV DEBIAN_FRONTEND=noninteractive PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv python3-pip ca-certificates \
 && rm -rf /var/lib/apt/lists/*
# uv installé dans un environnement de construction séparé (non présent dans l'image finale).
# Autorité de certification facultative pour un mandataire d'entreprise ou un dépôt interne
# (secret BuildKit « build_ca », jamais copié dans l'image).
RUN --mount=type=secret,id=build_ca,required=false \
    if [ -s /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    python3 -m venv /opt/uv && /opt/uv/bin/pip install --no-cache-dir "uv==0.9.*"
WORKDIR /src
COPY pyproject.toml uv.lock ./
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
# Dépendances verrouillées d'abord (cache), puis le projet lui-même, installé non éditable.
RUN --mount=type=secret,id=build_ca,required=false \
    if [ -s /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    /opt/uv/bin/uv sync --frozen --no-dev --no-install-project
COPY correcteur ./correcteur
RUN --mount=type=secret,id=build_ca,required=false \
    if [ -s /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    /opt/uv/bin/uv sync --frozen --no-dev --no-editable \
 && find /opt/venv -name '__pycache__' -prune -exec rm -rf {} + \
 && /opt/venv/bin/python3 -I -c "from correcteur.linguistique.lexique import lexique; assert lexique().existe('maison')"
# ↑ Base SQLite du lexique (moteur propre, ADR 0018) construite à la construction de l'image :
#   lecture seule à l'exécution, aucun fichier écrit par l'API.

FROM ${BASE_IMAGE}
ARG VERSION=dev
LABEL org.opencontainers.image.title="correcteur-api" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="EUPL-1.2" \
      org.opencontainers.image.description="API et orchestrateur du correcteur linguistique"
# Tesseract (Apache-2.0) et données du français : reconnaissance de caractères locale (images,
# PDF numérisés), désactivable par OCR_ENABLED=false. Polices libres métriquement compatibles
# (Liberation : OFL-1.1, Carlito et Caladea : OFL-1.1) : mesure du débordement des zones de texte
# PowerPoint avec les métriques d'Arial, Times New Roman, Courier New, Calibri et Cambria.
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends python3 tini tesseract-ocr tesseract-ocr-fra \
      fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 correcteur \
 && useradd --system --uid 10001 --gid correcteur --home-dir /nonexistent --shell /usr/sbin/nologin correcteur \
 && mkdir -p /data /work \
 && chown correcteur:correcteur /data /work && chmod 0700 /data /work
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    WORK_DIR=/work \
    API_PORT=8000
USER 10001:10001
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python3", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python3", "-m", "correcteur.main"]
