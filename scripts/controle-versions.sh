#!/usr/bin/env bash
# Cohérence du numéro de version entre tous les endroits où il figure.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT" || exit 1
declare -A v
v[backend/pyproject.toml]="$(sed -n 's/^version = "\(.*\)"/\1/p' backend/pyproject.toml | head -n 1)"
v[backend/correcteur/__init__.py]="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' backend/correcteur/__init__.py)"
v[frontend/package.json]="$(python3 -c 'import json; print(json.load(open("frontend/package.json"))["version"])')"
v[frontend/package-lock.json]="$(python3 -c 'import json; print(json.load(open("frontend/package-lock.json"))["version"])')"
v[deploy/.env.example]="$(sed -n 's/^VERSION=//p' deploy/.env.example)"
v[deploy/docker-compose.yml]="$(grep -o '[{]VERSION:-[0-9][^}]*' deploy/docker-compose.yml | sort -u | sed 's/{VERSION:-//' | tr '\n' ' ' | sed 's/ $//')"
v[publiccode.yml]="$(sed -n 's/^softwareVersion: *//p' publiccode.yml)"
ref="${v[backend/pyproject.toml]}"
fail=0
for k in "${!v[@]}"; do
  if [ "${v[$k]}" = "$ref" ]; then echo "$k : $ref"; else echo "ÉCHEC : $k : « ${v[$k]} » ≠ $ref"; fail=1; fi
done
# Le journal des modifications mentionne la version (publiée ou en préparation).
grep -qE "^## .*\b${ref//./\\.}\b" CHANGELOG.md && echo "CHANGELOG.md : $ref" || { echo "ÉCHEC : CHANGELOG.md ne mentionne pas $ref"; fail=1; }
exit "$fail"
