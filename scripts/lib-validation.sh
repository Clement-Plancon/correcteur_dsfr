# shellcheck shell=bash
# Fonctions des validations locales (à sourcer depuis scripts/validate.sh).
#
# Chaque contrôle est une « étape » : identifiant, libellé, catégorie, commande. Son résultat
# (REUSSI, ECHEC ou NON_EXECUTE avec la raison), sa durée, son code de sortie et son journal
# sont consignés dans $RAPPORT/etapes.tsv, d'où scripts/rapport-validation.py tire le rapport.
#
# Catégories :
#   obligatoire  contrôle hors ligne exigé : NON_EXECUTE compte comme un échec ;
#   en_ligne     audit qui interroge une base distante (vulnérabilités) : identifié à part ;
#                exigé en mode release, facultatif en mode complet (jamais compté comme réussi
#                s'il n'a pas pu interroger sa base) ;
#   facultatif   dépend d'un outil absent de certains postes (shellcheck…) : NON_EXECUTE toléré.
# Toute étape exécutée et en échec fait échouer la validation, quelle que soit sa catégorie.

: "${RAPPORT:?RAPPORT non défini}"
ETAPES="$RAPPORT/etapes.tsv"
mkdir -p "$RAPPORT/journaux"
: > "$ETAPES"

_tsv() { printf '%s' "$*" | tr '\t\n' '  '; }
# Valeurs secrètes passées en variables d'environnement (jetons, mots de passe) masquées dans
# les commandes consignées : le rapport ne contient jamais de secret.
_masquer() { sed -E 's/((TOKEN|SECRET|PASSWORD|MOT_DE_PASSE)[A-Z_]*=)[^ ]*/\1<masqué>/g'; }

_consigner() {  # id libellé catégorie statut durée code commande raison
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(_tsv "$1")" "$(_tsv "$2")" "$3" "$4" "$5" "$6" \
    "$(_tsv "$7" | _masquer)" "$(_tsv "$8")" >> "$ETAPES"
}

# etape ID "Libellé" catégorie [--dans RÉP] -- commande…
etape() {
  local id="$1" libelle="$2" cat="$3"; shift 3
  local dir="."
  if [ "${1:-}" = "--dans" ]; then dir="$2"; shift 2; fi
  [ "${1:-}" = "--" ] && shift
  local log="$RAPPORT/journaux/$id.log" t0 t1 code
  printf '\033[1;34m»\033[0m %-58s ' "$libelle"
  t0=$(date +%s.%N)
  # En arrière-plan puis « wait » : une interruption est traitée immédiatement (voir validate.sh).
  ( cd "$dir" && "$@" ) > "$log" 2>&1 &
  wait $! && code=0 || code=$?
  t1=$(date +%s.%N)
  local duree; duree=$(python3 -c "print(f'{$t1-$t0:.1f}')")
  if [ "$code" = 0 ]; then
    printf '\033[1;32mréussi\033[0m (%ss)\n' "$duree"
    _consigner "$id" "$libelle" "$cat" REUSSI "$duree" 0 "$*" ""
  elif [ "$code" = 77 ]; then
    # Code 77 : la commande a constaté qu'elle ne pouvait pas s'exécuter (dernière ligne = raison).
    local raison; raison="$(tail -n 1 "$log")"
    printf '\033[1;33mnon exécuté\033[0m : %s\n' "$raison"
    _consigner "$id" "$libelle" "$cat" NON_EXECUTE "$duree" 77 "$*" "$raison"
  else
    printf '\033[1;31méchec\033[0m (code %s, %ss) — journal : %s\n' "$code" "$duree" "$log"
    tail -n 15 "$log" | sed 's/^/    /'
    _consigner "$id" "$libelle" "$cat" ECHEC "$duree" "$code" "$*" ""
  fi
  return 0
}

# non_execute ID "Libellé" catégorie "raison"
non_execute() {
  printf '\033[1;34m»\033[0m %-58s \033[1;33mnon exécuté\033[0m : %s\n' "$2" "$4"
  _consigner "$1" "$2" "$3" NON_EXECUTE 0 - "" "$4"
}

# Vrai si l'étape ID a réussi (pour enchaîner des étapes dépendantes).
reussie() { awk -F'\t' -v id="$1" '$1==id && $4=="REUSSI"{f=1} END{exit !f}' "$ETAPES"; }

# Vrai si une étape obligatoire a déjà échoué (pour éviter des étapes longues inutiles).
echec_bloquant() { awk -F'\t' '$4=="ECHEC" || ($3=="obligatoire" && $4=="NON_EXECUTE"){f=1} END{exit !f}' "$ETAPES"; }

# Accès à Internet pour les audits en ligne (aucune donnée envoyée hors des noms de paquets).
internet_disponible() {  # hôte
  python3 - "$1" <<'PY' >/dev/null 2>&1
import sys, urllib.error, urllib.request
try:
    urllib.request.urlopen(f"https://{sys.argv[1]}/", timeout=8)
except urllib.error.HTTPError:
    pass  # le serveur a répondu (même par une erreur HTTP) : la base est joignable
PY
}
