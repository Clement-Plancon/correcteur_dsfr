#!/usr/bin/env bash
# Prépare un poste de développement (Linux, Debian, WSL2, environnements d'agents) :
#   - vérifie les outils requis et signale les outils facultatifs absents ;
#   - installe les dépendances de l'API (uv) et de l'interface (npm ci) ;
#   - active les hooks Git versionnés (.githooks) et vérifie leur installation.
# Les hooks ne sont jamais actifs automatiquement après un clone : ce script est à lancer une fois
# par clone. Vérification seule : scripts/setup-dev.sh --verifier
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ok() { printf '\033[1;32m✓\033[0m %s\n' "$*"; }
ko() { printf '\033[1;31m✗\033[0m %s\n' "$*"; }
manque=0
for c in git python3 uv node npm; do
  command -v "$c" >/dev/null 2>&1 && ok "$c : $(command -v "$c")" || { ko "$c absent (requis)"; manque=1; }
done
command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1 \
  && ok "docker compose présent (validation complète)" || ko "docker compose absent : --full et --release impossibles"
docker info >/dev/null 2>&1 && ok "démon Docker joignable" || ko "démon Docker injoignable : --full et --release impossibles"
for c in soffice tesseract; do
  command -v "$c" >/dev/null 2>&1 && ok "$c présent (tests documentaires et OCR)" \
    || ko "$c absent : tests correspondants ignorés, donc validation complète en échec (apt install libreoffice-nogui tesseract-ocr-fra)"
done
command -v shellcheck >/dev/null 2>&1 && ok "shellcheck présent" || echo "  shellcheck absent (requis pour --release : apt-get install shellcheck)"

verifier_hooks() {
  local p; p="$(git config --get core.hooksPath || true)"
  if [ "$p" = .githooks ] && [ -x .githooks/pre-commit ] && [ -x .githooks/pre-push ]; then
    ok "Hooks Git actifs (core.hooksPath=.githooks : pre-commit → --quick, pre-push → --full)"
  else
    ko "Hooks Git inactifs (core.hooksPath=« $p »)"; return 1
  fi
}
if [ "${1:-}" = --verifier ]; then verifier_hooks; exit $(( manque || $? )); fi
[ "$manque" = 0 ] || { ko "Outils requis manquants."; exit 1; }
(cd backend && uv sync --frozen)
(cd frontend && npm ci --no-audit --no-fund)
git config core.hooksPath .githooks
chmod +x .githooks/* scripts/*.sh
verifier_hooks
ok "Poste prêt. Avant chaque commit : scripts/validate.sh --quick (automatique) ; avant chaque push : --full (automatique)."
