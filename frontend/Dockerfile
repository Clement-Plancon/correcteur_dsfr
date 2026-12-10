# syntax=docker/dockerfile:1
# Service web : fichiers statiques de l'interface et mandataire vers l'API (nginx, non privilégié).
ARG NODE_IMAGE=node:22-trixie-slim
ARG BASE_IMAGE=debian:trixie-slim

FROM ${NODE_IMAGE} AS build
WORKDIR /src
COPY package.json package-lock.json ./
# Autorité de certification facultative (secret BuildKit « build_ca », jamais copié dans l'image).
RUN --mount=type=secret,id=build_ca,required=false \
    if [ -s /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci --no-audit --no-fund --ignore-scripts
COPY . .
RUN npm run postinstall && npm run build

FROM ${BASE_IMAGE}
ARG VERSION=dev
LABEL org.opencontainers.image.title="correcteur-web" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="EUPL-1.2"
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends nginx-light gettext-base curl \
 && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled /etc/nginx/conf.d/* \
 && groupadd --system --gid 10001 correcteur \
 && useradd --system --uid 10001 --gid correcteur --home-dir /nonexistent --shell /usr/sbin/nologin correcteur
COPY nginx/nginx.conf.template /etc/nginx/correcteur.conf.template
COPY nginx/entetes-securite.conf /etc/nginx/entetes-securite.conf
COPY nginx/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY --from=build /src/dist /usr/share/correcteur
ENV API_UPSTREAM=api:8000 MAX_UPLOAD_MB=50 WEB_PORT=8080 RATE_LIMIT_CHECK=10r/s RATE_LIMIT_UPLOAD=2r/s
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:8080/healthz"]
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
