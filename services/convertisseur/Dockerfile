# syntax=docker/dockerfile:1
# Service de conversion des formats historiques (DOC, XLS, PPT, RTF) — LibreOffice sans interface.
# Code du service : EUPL-1.2 ; LibreOffice : MPL-2.0.
ARG BASE_IMAGE=debian:trixie-slim
FROM ${BASE_IMAGE}
LABEL org.opencontainers.image.title="correcteur-convertisseur" \
      org.opencontainers.image.licenses="EUPL-1.2 AND MPL-2.0"
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
      python3 libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /nonexistent --shell /usr/sbin/nologin correcteur
COPY server.py /opt/service/
RUN python3 -m compileall -q /opt/service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONV_PORT=8090 CONV_WORKERS=1
USER 10001
EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=4).status==200 else 1)"
CMD ["python3", "/opt/service/server.py"]
