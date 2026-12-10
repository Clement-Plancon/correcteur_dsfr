#!/usr/bin/env bash
# Validation locale du correcteur : aucune intégration continue distante (voir AGENTS.md).
#
#   scripts/validate.sh --quick   [--source worktree|index|COMMIT]   avant chaque commit
#   scripts/validate.sh --full    [--source COMMIT]                  avant chaque push
#   scripts/validate.sh --release [--source COMMIT]                  avant chaque publication
#
# Options :
#   --source worktree   arbre de travail tel quel (défaut de --quick lancé à la main)
#   --source index      contenu indexé (préparé pour le commit) : utilisé par le hook pre-commit
#   --source COMMIT     un commit (défaut de --full et --release : HEAD) ; il est extrait dans un
#                       répertoire propre, de sorte que des modifications non commitées ne puissent
#                       ni masquer ni provoquer un résultat
#   --sans-cache        ne réutilise pas un résultat antérieur identique
#   --garder            conserve l'instantané, la pile de test et ses images (diagnostic)
#
# Rapport : build/validation/<mode>-<commit>-<date>/rapport.md et rapport.json (commandes, durées,
# réussites, échecs, contrôles non exécutés et raisons, commit, configuration). Code de sortie :
# 0 si tous les contrôles exigés ont réussi, 1 sinon, 2 pour une erreur d'utilisation.
# Un résultat n'est réutilisé que si le contenu (arbre Git), le mode, la configuration de
# construction, les images de base et les outils sont strictement identiques.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODE="" SOURCE="" CACHE=1 GARDER=0
while [ $# -gt 0 ]; do
  case "$1" in
    --quick) MODE=quick ;; --full) MODE=full ;; --release) MODE=release ;;
    --source) SOURCE="${2:?--source attend une valeur}"; shift ;;
    --sans-cache) CACHE=0 ;; --garder) GARDER=1 ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    *) echo "Option inconnue : $1" >&2; exit 2 ;;
  esac
  shift
done
[ -n "$MODE" ] || { echo "Mode requis : --quick, --full ou --release" >&2; exit 2; }
[ -n "$SOURCE" ] || { [ "$MODE" = quick ] && SOURCE=worktree || SOURCE=HEAD; }
if [ "$MODE" != quick ] && { [ "$SOURCE" = worktree ] || [ "$SOURCE" = index ]; }; then
  echo "Les modes --full et --release valident un commit : committez d'abord (--source COMMIT)." >&2; exit 2
fi
cd "$ROOT" || exit 1

# ---------------------------------------------------------------- espace disque (publication)
# La publication reconstruit toutes les images sans cache, exporte le paquet, l'installe dans un
# démon isolé avec la version précédente, puis produit l'archive des sources : il lui faut de la
# place. Mieux vaut s'arrêter d'emblée qu'échouer après une heure.
if [ "$MODE" = release ]; then
  ESPACE_MIN_GO="${VALIDATION_ESPACE_MIN_GO:-20}"
  libre_go="$(df --output=avail -BG "$ROOT" | tail -n 1 | tr -dc 0-9)"
  if [ "${libre_go:-0}" -lt "$ESPACE_MIN_GO" ]; then
    echo "Espace libre insuffisant : ${libre_go} Go, ${ESPACE_MIN_GO} Go requis pour --release." >&2
    echo "Cache de construction de ce projet (et de lui seul) : python3 scripts/cache-construction.py [--appliquer]" >&2
    exit 2
  fi
fi

# ---------------------------------------------------------------- identification de la source
case "$SOURCE" in
  worktree) TREE="non-commite"; COMMIT="$(git rev-parse HEAD) + modifications non commitées" ;;
  index) TREE="$(git write-tree)"; COMMIT="index préparé sur $(git rev-parse --short HEAD)" ;;
  *) SHA="$(git rev-parse --verify --quiet "$SOURCE^{commit}")" || { echo "Commit inconnu : $SOURCE" >&2; exit 2; }
     TREE="$(git rev-parse "$SHA^{tree}")"; COMMIT="$SHA" ;;
esac
COURT="$( [ "$SOURCE" = worktree ] && echo travail || { [ "$SOURCE" = index ] && echo "index-${TREE:0:10}" || echo "${SHA:0:10}"; } )"
ID="$MODE-$COURT-$(date +%Y%m%d-%H%M%S)"
export RAPPORT="$ROOT/build/validation/$ID"
mkdir -p "$RAPPORT"
source "$ROOT/scripts/lib-validation.sh"
T0=$(date +%s)

# Fichiers modifiés (pour les tests ciblés de la validation rapide).
case "$SOURCE" in
  worktree) { git diff --name-only HEAD; git ls-files --others --exclude-standard; } > "$RAPPORT/modifies.txt" ;;
  index) git diff --cached --name-only HEAD > "$RAPPORT/modifies.txt" ;;
  *) if git rev-parse --verify --quiet "$SHA^" >/dev/null; then git diff --name-only "$SHA^" "$SHA"; else git ls-files; fi > "$RAPPORT/modifies.txt" ;;
esac

# Fichiers versionnés de la source (détection de secrets).
case "$SOURCE" in
  worktree) git ls-files --cached --others --exclude-standard ;;
  index) git ls-files ;;
  *) git ls-tree -r --name-only "$SHA" ;;
esac > "$RAPPORT/fichiers.txt"

# ---------------------------------------------------------------- empreinte pour la réutilisation
empreinte() {
  {
    echo "$MODE $TREE"
    [ -f "$ROOT/deploy/.env" ] && sha256sum < "$ROOT/deploy/.env"
    docker version --format '{{.Server.Version}}' 2>/dev/null
    for b in $(sed -n 's/^\(BASE_IMAGE\|NODE_IMAGE\)=//p' "$ROOT/deploy/.env" 2>/dev/null); do
      docker image inspect -f '{{.Id}}' "$b" 2>/dev/null
    done
    uv --version 2>/dev/null; node --version 2>/dev/null; command -v shellcheck soffice tesseract 2>/dev/null
    sha256sum "$ROOT/scripts/validate.sh" "$ROOT/scripts/lib-validation.sh" 2>/dev/null
  } | sha256sum | cut -c1-32
}
CACHE_DIR="$ROOT/build/validation/cache"; mkdir -p "$CACHE_DIR"
if [ "$TREE" != non-commite ]; then
  CLE="$(empreinte)"
  if [ "$CACHE" = 1 ] && [ -f "$CACHE_DIR/$MODE-$CLE" ]; then
    precedent="$(cat "$CACHE_DIR/$MODE-$CLE")"
    if [ -f "$precedent/rapport.json" ]; then
      printf '\033[1;32m✓\033[0m Validation %s déjà réussie pour ce contenu et cette configuration :\n  %s\n' "$MODE" "$precedent/rapport.md"
      rm -rf "$RAPPORT"; exit 0
    fi
  fi
fi

# ---------------------------------------------------------------- instantané propre
DIR="$ROOT"
nettoyer_instantane() { :; }
if [ "$SOURCE" != worktree ]; then
  DIR="$ROOT/build/validation/arbres/$ID"
  mkdir -p "$DIR"
  if [ "$SOURCE" = index ]; then git checkout-index -a --prefix="$DIR/"; else git archive "$SHA" | tar -x -C "$DIR"; fi
  # Archives des moteurs (non versionnées, vérifiées par empreinte à la construction).
  while IFS= read -r -d '' f; do
    mkdir -p "$DIR/$(dirname "$f")"
    cp -l "$f" "$DIR/$f" 2>/dev/null || cp "$f" "$DIR/$f"
  done < <(find services/*/vendor -type f ! -name .gitkeep -print0)
  nettoyer_instantane() { [ "$GARDER" = 1 ] || rm -rf "$DIR"; }
fi

# Pile Docker de test : nettoyée à la sortie, y compris en cas d'échec ou d'interruption.
PILE_ACTIVE=0
nettoyer_pile() {
  [ "$PILE_ACTIVE" = 1 ] || return 0
  if [ "$GARDER" = 1 ]; then echo "Pile conservée : projet $COMPOSE_PROJECT_NAME ($DIR)"; return 0; fi
  (cd "$DIR" && scripts/lib-pile-test.sh arreter) >> "$RAPPORT/journaux/arret-pile.log" 2>&1
  PILE_ACTIVE=0
}
terminer() {
  local code=$?
  nettoyer_pile
  nettoyer_instantane
  exit "$code"
}
trap terminer EXIT
interrompre() {
  echo "Interruption : arrêt des contrôles en cours, nettoyage de la pile de test et de l’instantané."
  local p; for p in $(pgrep -P $$); do pkill -TERM -P "$p" 2>/dev/null; kill -TERM "$p" 2>/dev/null; done
  sleep 1
  exit 130
}
trap interrompre INT TERM

echo "Validation $MODE — source : $COMMIT"
echo "Rapport : $RAPPORT"
[ "$(git config --get core.hooksPath || true)" = .githooks ] || \
  echo "Attention : hooks Git inactifs dans ce clone (lancer scripts/setup-dev.sh)."
[ "$SOURCE" != worktree ] && [ -n "$(git status --porcelain --untracked-files=no)" ] && \
  [ "$SOURCE" != index ] && echo "Remarque : les modifications non commitées de l'arbre de travail ne sont pas validées."

# ---------------------------------------------------------------- dépendances de l'instantané
preparer_dependances() {
  if [ "$DIR" != "$ROOT" ]; then
    etape deps-api "Dépendances de l'API (uv.lock)" obligatoire --dans "$DIR/backend" -- \
      bash -c 'uv sync --frozen --offline -q 2>/dev/null || uv sync --frozen -q'
    if cmp -s "$DIR/frontend/package-lock.json" "$ROOT/frontend/package-lock.json" && [ -d "$ROOT/frontend/node_modules" ]; then
      etape deps-web "Dépendances de l'interface (package-lock.json identique, réutilisé)" obligatoire \
        --dans "$DIR/frontend" -- bash -c 'ln -s "$0/frontend/node_modules" node_modules && npm run -s postinstall' "$ROOT"
    else
      etape deps-web "Dépendances de l'interface (npm ci)" obligatoire --dans "$DIR/frontend" -- \
        npm ci --prefer-offline --no-audit --no-fund
    fi
  fi
}

# ---------------------------------------------------------------- contrôles rapides
controles_rapides() {
  etape secrets "Détection de secrets" obligatoire --dans "$DIR" -- \
    python3 scripts/detecter-secrets.py --liste "$RAPPORT/fichiers.txt"
  etape config "Configurations (Compose, scripts, JSON)" obligatoire --dans "$DIR" -- scripts/verifier-configurations.sh
  # Facultative en mode rapide ou complet si l'outil manque ; obligatoire pour une publication.
  if [ "$MODE" = release ]; then CAT_SC=obligatoire; else CAT_SC=facultatif; fi
  if command -v shellcheck >/dev/null 2>&1; then
    etape shellcheck "Analyse des scripts shell (shellcheck)" obligatoire --dans "$DIR" -- \
      bash -c 'shellcheck -S warning scripts/*.sh .githooks/* evaluation/*.sh services/*/*.sh'
  else
    non_execute shellcheck "Analyse des scripts shell (shellcheck)" "$CAT_SC" "shellcheck non installé"
  fi
  etape ruff "Analyse statique Python (ruff)" obligatoire --dans "$DIR/backend" -- \
    uv run --frozen ruff check correcteur tests ../scripts ../evaluation
  etape tsc "Types TypeScript (tsc)" obligatoire --dans "$DIR/frontend" -- npx tsc -b --noEmit
  if [ "$DIR" = "$ROOT" ]; then git -C "$ROOT" checkout -q -- frontend/tsconfig.tsbuildinfo 2>/dev/null || true; fi
  etape vitest "Tests unitaires de l'interface (vitest)" obligatoire --dans "$DIR/frontend" -- npx vitest run
}

junit_sans_ignores() {  # fichier.xml : échec si un test a été ignoré (contrôle non exécuté)
  python3 - "$1" <<'PY'
import sys, xml.etree.ElementTree as ET
t = ET.parse(sys.argv[1])
ign = [(c.get("classname"), c.get("name"), c.find("skipped").get("message", "")) for c in t.iter("testcase") if c.find("skipped") is not None]
for c, n, m in ign:
    print(f"ignoré : {c}::{n} — {m}")
print(f"{len(ign)} test(s) ignoré(s)")
sys.exit(1 if ign else 0)
PY
}

# ---------------------------------------------------------------- exécution
preparer_dependances
controles_rapides

if [ "$MODE" = quick ]; then
  etape pytest-rapide "Tests de l'API hors tests lents (pytest -m 'not lent')" obligatoire --dans "$DIR/backend" -- \
    uv run --frozen pytest -q -m "not lent" -p no:cacheprovider
  mapfile -t CIBLES < <(python3 "$DIR/scripts/tests-cibles.py" < "$RAPPORT/modifies.txt")
  if [ "${#CIBLES[@]}" -gt 0 ]; then
    etape pytest-cible "Tests lents concernés par les fichiers modifiés (${#CIBLES[@]} fichiers)" obligatoire \
      --dans "$DIR/backend" -- uv run --frozen pytest -q -m lent -p no:cacheprovider "${CIBLES[@]}"
  else
    non_execute pytest-cible "Tests lents concernés par les fichiers modifiés" facultatif "aucun fichier concerné modifié"
  fi
else
  etape pytest "Tests complets de l'API (pytest, sans test ignoré)" obligatoire --dans "$DIR/backend" -- \
    bash -c 'uv run --frozen pytest -q -p no:cacheprovider --junitxml="$0/pytest.xml" -rs' "$RAPPORT"
  if [ -f "$RAPPORT/pytest.xml" ]; then
    etape pytest-ignores "Aucun test de l'API ignoré (outils requis présents)" obligatoire -- junit_sans_ignores "$RAPPORT/pytest.xml"
  else
    non_execute pytest-ignores "Aucun test de l'API ignoré (outils requis présents)" obligatoire "résultats pytest absents"
  fi
  etape build-web "Construction de l'interface (vite build)" obligatoire --dans "$DIR/frontend" -- npm run -s build

  # Audits en ligne : identifiés à part ; une base injoignable n'est jamais un succès.
  if internet_disponible api.osv.dev; then
    etape audit-deps "Audit des dépendances Python et npm (base OSV)" en_ligne --dans "$DIR" -- bash -c '
      mkdir -p "$0/sbom" &&
      (cd backend && uv export --frozen --no-dev --no-emit-project --format cyclonedx1.5 --preview-features sbom-export -o "$0/sbom/api-python.cdx.json" >/dev/null) &&
      (cd frontend && npm sbom --sbom-format cyclonedx --omit dev --package-lock-only > "$0/sbom/web-npm.cdx.json") &&
      python3 scripts/audit-vulnerabilites.py "$0/sbom/api-python.cdx.json" "$0/sbom/web-npm.cdx.json" --sortie "$0/audit-dependances.json"' "$RAPPORT"
  else
    non_execute audit-deps "Audit des dépendances Python et npm (base OSV)" en_ligne \
      "base OSV injoignable : audit non réalisé (aucune conclusion sur l'absence de vulnérabilité)"
  fi

  # Pile Docker de test indépendante (projet, réseaux, volumes, port, secrets et images dédiés).
  if ! docker info >/dev/null 2>&1; then
    non_execute pile "Pile Docker de test" obligatoire "démon Docker inaccessible"
  else
    COMPOSE_PROJECT_NAME="correcteur-val-$(echo "$COURT" | tr -cd 'a-z0-9')-$$"
    export COMPOSE_PROJECT_NAME
    export VALIDATION_PREFIXE="validation.local/${TREE:0:12}/"
    export VALIDATION_RAPPORT="$RAPPORT" VALIDATION_MODE="$MODE" VALIDATION_ENV_SOURCE="$ROOT/deploy/.env"
    PILE_ACTIVE=1
    etape pile-config "Configuration de la pile de test (projet $COMPOSE_PROJECT_NAME)" obligatoire --dans "$DIR" -- \
      scripts/lib-pile-test.sh configurer
    etape images "Construction des images ($([ "$MODE" = release ] && echo 'complète, sans cache' || echo 'avec cache'))" \
      obligatoire --dans "$DIR" -- scripts/lib-pile-test.sh construire
    if reussie images && reussie pile-config; then
      etape demarrage "Démarrage de la pile et healthchecks" obligatoire --dans "$DIR" -- scripts/lib-pile-test.sh demarrer
    else
      non_execute demarrage "Démarrage de la pile et healthchecks" obligatoire "images ou configuration en échec"
    fi
    if reussie demarrage; then
      PORT="$(sed -n 's/^WEB_PORT=//p' "$DIR/deploy/.env" | tail -n 1)"; BASE="http://127.0.0.1:$PORT"
      etape isolation "Isolation réseau, confidentialité des journaux, hors ligne (verify-airgap)" obligatoire \
        --dans "$DIR" -- scripts/verify-airgap.sh
      etape formats "Documents : parcours et fidélité des exports de chaque format" obligatoire --dans "$DIR/backend" -- \
        uv run --frozen python ../scripts/verifier-formats.py --base "$BASE" --sortie "$RAPPORT/formats.json"
      PW=(env E2E_BASE_URL="$BASE" E2E_ADMIN_TOKEN="$(cat "$DIR/deploy/secrets/admin_token")")
      [ -z "${PW_CHROMIUM_PATH:-}" ] && [ -x /opt/pw-browsers/chromium ] && PW+=(PW_CHROMIUM_PATH=/opt/pw-browsers/chromium)
      [ -n "${PW_CHROMIUM_PATH:-}" ] && PW+=(PW_CHROMIUM_PATH="$PW_CHROMIUM_PATH")
      SPECS=(); for s in "$DIR"/frontend/tests/e2e/*.spec.ts; do case "$s" in *accessibilite*) ;; *) SPECS+=("tests/e2e/${s##*/}");; esac; done
      etape e2e "Parcours de bout en bout (Playwright)" obligatoire --dans "$DIR/frontend" -- \
        "${PW[@]}" npx playwright test --trace off --reporter=line "${SPECS[@]}"
      etape axe "Accessibilité automatisée (axe, Playwright)" obligatoire --dans "$DIR/frontend" -- \
        "${PW[@]}" npx playwright test --trace off --reporter=line tests/e2e/accessibilite.spec.ts
      etape langue "Non-régression linguistique (corpus dev, moteurs réels)" obligatoire --dans "$DIR" -- \
        scripts/lib-pile-test.sh banc
    else
      for e in "isolation:Isolation réseau, confidentialité des journaux, hors ligne" "formats:Documents : parcours et exports" \
               "e2e:Parcours de bout en bout (Playwright)" "axe:Accessibilité automatisée (axe)" \
               "langue:Non-régression linguistique"; do
        non_execute "${e%%:*}" "${e#*:}" obligatoire "pile de test non démarrée"
      done
    fi
  fi
fi

if [ "$MODE" = release ]; then
  source "$ROOT/scripts/lib-release.sh"
  controles_release
fi

nettoyer_pile
DUREE=$(( $(date +%s) - T0 ))
python3 "$ROOT/scripts/rapport-validation.py" "$RAPPORT" --mode "$MODE" --commit "$COMMIT" --arbre "$TREE" \
  --source "$SOURCE" --duree "$DUREE" --racine "$DIR"
CODE=$?
if [ "$CODE" = 0 ] && [ "$TREE" != non-commite ]; then echo "$RAPPORT" > "$CACHE_DIR/$MODE-$CLE"; fi
exit "$CODE"
