#!/usr/bin/env bash
# Prépare un paquet d'installation hors ligne : images (docker save), fichiers de déploiement,
# scripts, documentation et sommes de contrôle.
#   scripts/export-airgap.sh [répertoire_de_sortie]
source "$(dirname "$0")/lib.sh"
need docker; need sha256sum; need tar
VERSION="$(compose config --format json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["services"]["api"]["image"].rsplit(":",1)[1])')"
OUT="${1:-$ROOT/airgap-bundle}/correcteur-$VERSION"
rm -rf "$OUT"; mkdir -p "$OUT/images"
: > "$OUT/images/liste.txt"
for img in $(images) $(optional_images); do
  if ! docker image inspect "$img" >/dev/null 2>&1; then
    if images | grep -qx "$img"; then die "Image absente : $img (lancer scripts/build.sh)"; fi
    warn "Image facultative absente, non livrée : $img"; continue
  fi
  f="$OUT/images/$(echo "$img" | tr '/:' '__').tar"
  info "Export de $img"
  docker save "$img" -o "$f"
  echo "$img" >> "$OUT/images/liste.txt"
done
sort -u -o "$OUT/images/liste.txt" "$OUT/images/liste.txt"
# Nomenclatures logicielles (CycloneDX) : produites ici si la construction ne l'a pas fait.
[ -d "$ROOT/dist/sbom" ] && ls "$ROOT/dist/sbom"/image-*.cdx.json >/dev/null 2>&1 || "$ROOT/scripts/sbom.sh"
cp -r "$ROOT/dist/sbom" "$OUT/sbom"
mkdir -p "$OUT/deploy"
cp "$ROOT"/deploy/docker-compose*.yml "$ROOT/deploy/.env.example" "$ROOT/deploy/build-ca-vide.pem" "$OUT/deploy/"
cp -r "$ROOT/deploy/portainer" "$OUT/deploy/"
cp -r "$ROOT/scripts" "$OUT/"
cp -r "$ROOT/docs" "$OUT/"
cp "$ROOT/LICENSE" "$ROOT/README.md" "$OUT/" 2>/dev/null || true
for f in NOTICE THIRD_PARTY_LICENSES.md CHANGELOG.md SECURITY.md; do [ -f "$ROOT/$f" ] && cp "$ROOT/$f" "$OUT/"; done
# Sources correspondantes des composants GPL/LGPL (obligation de fourniture du code source).
mkdir -p "$OUT/sources"
cp "$ROOT"/services/grammalecte/vendor/*.zip "$ROOT"/services/grammalecte/server.py "$OUT/sources/" 2>/dev/null || warn "Archive Grammalecte absente de vendor/ : ajoutez-la à sources/."
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$(dirname "$OUT")" -cf "$OUT.tar" "$(basename "$OUT")"
(cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT").tar" > "$(basename "$OUT").tar.sha256")
ok "Paquet prêt : $OUT.tar ($(du -h "$OUT.tar" | cut -f1))"
ok "Empreinte : $(cut -d' ' -f1 "$OUT.tar.sha256")"
