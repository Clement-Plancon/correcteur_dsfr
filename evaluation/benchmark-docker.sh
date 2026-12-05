#!/usr/bin/env bash
# Lance evaluation/benchmark.py dans l'image de l'API, sur le réseau interne de la pile
# démarrée (moteurs en conteneurs, limites de ressources de production). Exemple :
#   evaluation/benchmark-docker.sh --split test --perf --output /out/test.json
# (/out = evaluation/results ; le dépôt est monté en lecture seule.)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${VERSION:-0.1.0}"
docker run --rm --network correcteur_interne --read-only --tmpfs /tmp --user "$(id -u):$(id -g)" \
  -v "$ROOT":/repo:ro -v "$ROOT/evaluation/results":/out \
  -e LANGUAGETOOL_URL=http://languagetool:8010 -e GRAMMALECTE_URL=http://grammalecte:8080 \
  --entrypoint python "correcteur/api:$VERSION" /repo/evaluation/benchmark.py "$@"
