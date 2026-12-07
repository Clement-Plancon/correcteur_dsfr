# syntax=docker/dockerfile:1
# Service facultatif de relecture par modèle de langue local (llama.cpp, licence MIT).
# Aucun modèle n'est intégré à l'image ni téléchargé : le fichier GGUF est fourni par
# l'administrateur et monté en lecture seule (voir docs/adr/0008-ia-locale.md).
ARG BASE_IMAGE=debian:trixie-slim

FROM ${BASE_IMAGE} AS build
# Sources de llama.cpp : copie intégrée à l'archive PyPI de llama-cpp-python (le dépôt GitHub
# n'étant pas toujours joignable depuis les machines de construction), empreinte vérifiée.
ARG LLAMA_SDIST=llama_cpp_python-0.3.38.tar.gz
ARG LLAMA_SHA256=0570c9736b5e2a239b651da18687238eeba7fc2369dcdfd8cbb009dc1321e23f
ARG LLAMA_URL=https://files.pythonhosted.org/packages/source/l/llama_cpp_python/${LLAMA_SDIST}
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl cmake g++ make \
    && rm -rf /var/lib/apt/lists/*
COPY vendor/ /vendor/
RUN set -eux; f=/vendor/${LLAMA_SDIST}; \
    if [ ! -f "$f" ]; then curl -fsSL -o "$f" "${LLAMA_URL}"; fi; \
    echo "${LLAMA_SHA256}  $f" | sha256sum -c -; \
    mkdir /src && tar xzf "$f" -C /src --strip-components=1; \
    cd /src/vendor/llama.cpp; \
    cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
      -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=OFF \
      -DBUILD_SHARED_LIBS=OFF; \
    cmake --build build --target llama-server -j"$(nproc)"; \
    install -D build/bin/llama-server /out/llama-server; cp LICENSE /out/LICENSE

FROM ${BASE_IMAGE}
LABEL org.opencontainers.image.title="correcteur-ia" org.opencontainers.image.licenses="MIT"
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /nonexistent --shell /usr/sbin/nologin correcteur
COPY --from=build /out/ /opt/llama/
USER 10001
EXPOSE 8090
ENV IA_MODELE=/modele/modele.gguf IA_THREADS=4 IA_CONTEXTE=4096
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD curl -sf http://127.0.0.1:8090/health || exit 1
# Pas d'interface web, pas de point /slots (il exposerait le texte en cours), pas d'accès aux fichiers
# ni aux outils : seule l'API de complétion est exposée.
CMD ["sh", "-c", "exec /opt/llama/llama-server -m \"$IA_MODELE\" --host 0.0.0.0 --port 8090 --jinja --no-webui --no-slots -c \"$IA_CONTEXTE\" -t \"$IA_THREADS\" --parallel 1"]
