#!/usr/bin/env bash
# Nomenclatures logicielles (SBOM CycloneDX 1.5) : dépendances Python de l'API (uv.lock),
# dépendances npm de l'interface (package-lock.json, hors outils de développement) et
# contenu de chaque image construite (paquets Debian, bibliothèques Java, moteurs).
#   scripts/sbom.sh [répertoire_de_sortie]      (défaut : dist/sbom)
source "$(dirname "$0")/lib.sh"
need docker; need python3
OUT="${1:-$ROOT/dist/sbom}"
rm -rf "$OUT"; mkdir -p "$OUT"
if command -v uv >/dev/null 2>&1; then
  (cd "$ROOT/backend" && uv export --frozen --no-dev --no-emit-project --format cyclonedx1.5 --preview-features sbom-export -o "$OUT/api-python.cdx.json" >/dev/null)
  ok "api-python.cdx.json"
else
  warn "uv absent : nomenclature Python non produite (les paquets Python figurent dans uv.lock)."
fi
if command -v npm >/dev/null 2>&1; then
  (cd "$ROOT/frontend" && npm sbom --sbom-format cyclonedx --omit dev --package-lock-only > "$OUT/web-npm.cdx.json")
  ok "web-npm.cdx.json"
else
  warn "npm absent : nomenclature npm non produite (les paquets figurent dans package-lock.json)."
fi
mapfile -t imgs < <(images; optional_images)
present=()
for i in "${imgs[@]}"; do docker image inspect "$i" >/dev/null 2>&1 && present+=("$i") || warn "Image absente : $i"; done
[ ${#present[@]} -gt 0 ] && python3 "$ROOT/scripts/sbom_images.py" "$OUT" "${present[@]}"
ok "Nomenclatures dans $OUT"
