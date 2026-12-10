# shellcheck shell=bash
# Contrôles propres au mode release (sourcé par scripts/validate.sh après les contrôles complets).
# Variables reprises de validate.sh : DIR (instantané), RAPPORT, BASE, COMPOSE_PROJECT_NAME,
# VALIDATION_PREFIXE. Données des fonctions facultatives (fournies par l'exploitant, jamais
# téléchargées) : VALIDATION_LEXIQUE_DIR, VALIDATION_TESSDATA_DIR, VALIDATION_NGRAMS_DIR,
# VALIDATION_IA_MODELE ; paquet d'une version précédente : VALIDATION_PAQUET_PRECEDENT.
controles_release() {
  local e
  if ! reussie demarrage; then
    for e in charge bancs options paquet sbom licences audit-images vierge retour-arriere; do
      non_execute "$e" "Contrôle de publication : $e" obligatoire "pile de test non démarrée"
    done
  else
    etape charge "Test de charge (paliers 5, 10, 20 utilisateurs ; 5 documents)" obligatoire --dans "$DIR/backend" -- \
      uv run --frozen python ../scripts/charge.py --base "$BASE" --paliers 5,10,20 --duree 30 --documents 5 \
        --projet "$COMPOSE_PROJECT_NAME" --sortie "$RAPPORT/charge.json"
    etape bancs "Bancs linguistiques finaux (dev et test, toutes configurations, performances)" obligatoire \
      --dans "$DIR" -- scripts/lib-pile-test.sh bancs-finaux
    for e in auth lexique ocr-best ngrams ia; do
      etape "option-$e" "Fonction facultative : $e" obligatoire --dans "$DIR" -- scripts/lib-pile-test.sh option "$e"
    done
    etape paquet "Paquet hors ligne (démon isolé, noms définitifs, SBOM, sommes de contrôle)" obligatoire \
      --dans "$DIR" -- scripts/lib-release-paquet.sh "$RAPPORT/paquet"
  fi
  local tar sbom
  tar="$(ls "$RAPPORT"/paquet/correcteur-*.tar 2>/dev/null | head -n 1)"
  sbom="$(ls -d "$RAPPORT"/paquet/correcteur-*/sbom 2>/dev/null | head -n 1)"
  if [ -n "$sbom" ]; then
    etape sbom "Nomenclatures logicielles présentes (API, interface, chaque image)" obligatoire -- bash -c \
      'ls "$0"/api-python.cdx.json "$0"/web-npm.cdx.json && [ "$(ls "$0"/image-*.cdx.json | wc -l)" -ge 6 ]' "$sbom"
    etape licences "Inventaire des licences" obligatoire --dans "$DIR" -- \
      backend/.venv/bin/python scripts/inventaire-licences.py "$sbom" --sortie "$RAPPORT/licences.md"
    if internet_disponible api.osv.dev; then
      etape audit-images "Audit des images et dépendances livrées (Debian, Java, Python, npm ; base OSV)" en_ligne \
        --dans "$DIR" -- bash -c 'python3 scripts/audit-vulnerabilites.py "$0"/*.cdx.json --sortie "$1/audit-images.json"' \
        "$sbom" "$RAPPORT"
    else
      non_execute audit-images "Audit des images et dépendances livrées (base OSV)" en_ligne \
        "base OSV injoignable : audit non réalisé (aucune conclusion sur l'absence de vulnérabilité)"
    fi
  else
    for e in sbom licences audit-images; do non_execute "$e" "Contrôle de publication : $e" obligatoire "paquet non produit"; done
  fi
  if [ -n "$tar" ]; then
    local prec="${VALIDATION_PAQUET_PRECEDENT:-}"
    etape vierge "Installation vierge (démon isolé sans réseau), parcours, formats, sauvegarde, restauration, redémarrage, désinstallation" \
      obligatoire --dans "$DIR" -- env E2E=1 FORMATS=1 OPERATIONS=1 PAQUET_PRECEDENT="$prec" \
      scripts/test-installation-vierge.sh "$tar"
    if [ -z "$prec" ]; then
      non_execute retour-arriere "Mise à jour depuis la version précédente et retour arrière" obligatoire \
        "aucun paquet de version précédente fourni (VALIDATION_PAQUET_PRECEDENT)"
    elif [ "$(tar -xOf "$prec" --wildcards '*/images/liste.txt' | grep api)" = "$(tar -xOf "$tar" --wildcards '*/images/liste.txt' | grep api)" ]; then
      non_execute retour-arriere "Mise à jour depuis la version précédente et retour arrière" obligatoire \
        "le paquet précédent porte le même numéro de version : retour arrière non démontrable"
    elif reussie vierge; then
      etape retour-arriere "Mise à jour depuis la version précédente et retour arrière" obligatoire -- true
    else
      non_execute retour-arriere "Mise à jour depuis la version précédente et retour arrière" obligatoire "installation vierge en échec"
    fi
  else
    non_execute vierge "Installation vierge" obligatoire "paquet non produit"
    non_execute retour-arriere "Mise à jour et retour arrière" obligatoire "paquet non produit"
  fi
  # Paquet séparé des sources correspondantes (critère P3), produit après l'installation vierge :
  # l'archive (plusieurs Go) et le démon isolé de l'installation ne coexistent pas sur le disque.
  if [ -n "$sbom" ]; then
    # entre deux validations (VALIDATION_SOURCES) : les fichiers déjà vérifiés ne sont pas retéléchargés.
    if internet_disponible snapshot.debian.org; then
      etape sources "Paquet des sources correspondantes des composants tiers (toutes sources jointes)" obligatoire \
        --dans "$DIR" -- python3 scripts/export-sources.py "$sbom" "${VALIDATION_SOURCES:-$RAPPORT/sources}" --strict \
        --archive "${tar%.tar}-sources.tar"
    else
      non_execute sources "Paquet des sources correspondantes des composants tiers" obligatoire \
        "dépôts de sources injoignables : paquet des sources non produit"
    fi
  else
    non_execute sources "Paquet des sources correspondantes des composants tiers" obligatoire "paquet non produit"
  fi
  etape versions "Cohérence des numéros de version" obligatoire --dans "$DIR" -- scripts/controle-versions.sh
  etape docs "Documentation (liens, fichiers cités, aucune CI distante)" obligatoire --dans "$DIR" -- \
    python3 scripts/controle-docs.py --liste "$RAPPORT/fichiers.txt"
  etape sans-ci "Aucun workflow d'intégration continue distante" obligatoire --dans "$DIR" -- \
    bash -c '! ls .github/workflows/* 2>/dev/null | grep -q .'
}
