# shellcheck shell=bash
# Démon Docker privé et vide, dans un espace de noms réseau sans aucune route (à sourcer).
#
# Sert aux essais qui exigent un démon vierge (installation à partir du paquet hors ligne) sans
# rien toucher sur l'hôte : données, conteneurs, images, réseaux et règles de pare-feu du démon
# privé lui sont propres ; l'hôte et ses autres instances ne sont ni arrêtés ni modifiés.
# L'absence de toute route prouve aussi le fonctionnement sans Internet.
#
# Prérequis : root, dockerd, unshare et nsenter (util-linux), python3. Sinon, demon_isole_demarrer
# échoue avec la liste des prérequis manquants : l'essai est refusé plutôt que fait sur l'hôte.
#
#   demon_isole_demarrer         exporte DOCKER_HOST (socket privé) et DEMON_ISOLE_PID
#   dans_ns commande…            exécute une commande dans l'espace de noms réseau du démon
#   demon_isole_arreter          arrête le démon et supprime toutes ses données

DEMON_ISOLE_DIR="" DEMON_ISOLE_PID=""

demon_isole_prerequis() {
  local manque=()
  [ "$(id -u)" = 0 ] || manque+=("droits root")
  for c in dockerd unshare nsenter python3; do command -v "$c" >/dev/null 2>&1 || manque+=("$c"); done
  if [ ${#manque[@]} -gt 0 ]; then
    echo "Démon Docker isolé impossible : ${manque[*]} manquant(s)."
    return 1
  fi
}

demon_isole_demarrer() {
  demon_isole_prerequis || return 1
  # Chemin court : le socket Unix est limité à 108 caractères.
  DEMON_ISOLE_DIR="$(mktemp -d /tmp/correcteur-demon.XXXXXX)"
  local d="$DEMON_ISOLE_DIR"
  cat > "$d/lo.py" <<'PY'
import fcntl, socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
flags = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, struct.pack("16sH", b"lo", 0)))[1]
fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", flags | 1))
PY
  (nohup unshare --net --fork sh -c "python3 '$d/lo.py' && exec dockerd --data-root '$d/data' --exec-root '$d/x' \
      --pidfile '$d/pid' --host 'unix://$d/s' --cgroup-parent correcteur-demon-isole" > "$d/dockerd.log" 2>&1 &)
  for _ in $(seq 60); do
    docker -H "unix://$d/s" info >/dev/null 2>&1 && break
    sleep 1
  done
  docker -H "unix://$d/s" info >/dev/null 2>&1 || { echo "Le démon isolé n'a pas démarré :"; tail -5 "$d/dockerd.log"; return 1; }
  DEMON_ISOLE_PID="$(cat "$d/pid")"
  export DOCKER_HOST="unix://$d/s" DEMON_ISOLE_PID DEMON_ISOLE_DIR
  # Contrôle : démon vide et sans accès réseau.
  [ -z "$(docker images -q)" ] || { echo "Démon isolé non vide."; return 1; }
  if dans_ns python3 -c 'import socket; socket.create_connection(("1.1.1.1", 443), timeout=3)' 2>/dev/null; then
    echo "L'espace de noms du démon isolé a un accès réseau : refus."; return 1
  fi
}

dans_ns() { nsenter --net="/proc/$DEMON_ISOLE_PID/ns/net" -- "$@"; }

demon_isole_arreter() {
  [ -n "$DEMON_ISOLE_DIR" ] && [ -d "$DEMON_ISOLE_DIR" ] || return 0
  local d="$DEMON_ISOLE_DIR"
  if [ -n "$DEMON_ISOLE_PID" ] && kill -0 "$DEMON_ISOLE_PID" 2>/dev/null; then
    { docker -H "unix://$d/s" ps -aq 2>/dev/null || true; } | xargs -r docker -H "unix://$d/s" rm -f >/dev/null 2>&1 || true
    kill "$DEMON_ISOLE_PID" 2>/dev/null || true
    for _ in $(seq 30); do kill -0 "$DEMON_ISOLE_PID" 2>/dev/null || break; sleep 1; done
    kill -9 "$DEMON_ISOLE_PID" 2>/dev/null || true
  fi
  # Points de montage éventuellement laissés par une interruption brutale (sous ce répertoire seulement).
  # (Jamais d'échec ici : « set -e » de l'appelant interromprait le nettoyage.)
  { grep -o " ${d}[^ ]*" /proc/mounts || true; } | sort -r | while read -r m; do umount -l "$m" 2>/dev/null || true; done
  rm -rf "$d" || true
  DEMON_ISOLE_DIR="" DEMON_ISOLE_PID=""
  unset DOCKER_HOST
}
