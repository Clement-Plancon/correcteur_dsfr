"""Confinement Landlock du sous-processus documentaire (Linux ≥ 5.13, sans privilège).

Appliqué au début du sous-processus, avant toute lecture du document :

- **fichiers** : lecture et exécution limitées au code (Python, bibliothèques, Tesseract) ;
  lecture et écriture limitées au répertoire de la tâche. Les autres documents en cours
  (``/work``), la base (``/data``) et les secrets (``/run/secrets``) deviennent inaccessibles ;
- **réseau** (ABI ≥ 4) : aucune connexion ni écoute TCP (ni moteurs, ni convertisseur) ;
- **portée** (ABI ≥ 6) : aucun signal ni socket UNIX abstrait vers un processus extérieur
  (l'API ne peut être ni interrompue ni contactée depuis le sous-processus).

Landlock est empilé sur ``no_new_privs`` (déjà imposé par Docker : ``no-new-privileges``) et
hérité par les processus lancés (Tesseract). Il ne peut pas être levé.

Mode (variable ``SANDBOX_CONFINEMENT``) : ``auto`` (par défaut : appliqué si le noyau le
permet), ``requis`` (le traitement échoue sans Landlock), ``desactive``.
"""

from __future__ import annotations

import ctypes
import os
import platform

# Numéros d'appels système (identiques sur x86_64 et aarch64).
_SYS = {"create": 444, "add_rule": 445, "restrict": 446}
_ARCHES = {"x86_64", "aarch64", "arm64"}

# Droits sur les fichiers (include/uapi/linux/landlock.h).
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
REMOVE_DIR, REMOVE_FILE, MAKE_CHAR, MAKE_DIR = 1 << 4, 1 << 5, 1 << 6, 1 << 7
MAKE_REG, MAKE_SOCK, MAKE_FIFO, MAKE_BLOCK, MAKE_SYM = 1 << 8, 1 << 9, 1 << 10, 1 << 11, 1 << 12
REFER, TRUNCATE, IOCTL_DEV = 1 << 13, 1 << 14, 1 << 15
NET_BIND_TCP, NET_CONNECT_TCP = 1 << 0, 1 << 1
SCOPE_ABSTRACT_UNIX, SCOPE_SIGNAL = 1 << 0, 1 << 1

READ = EXECUTE | READ_FILE | READ_DIR
WRITE = WRITE_FILE | REMOVE_DIR | REMOVE_FILE | MAKE_DIR | MAKE_REG

# Arborescences en lecture seule : code et données des bibliothèques (aucune donnée utilisateur).
READ_ONLY = ("/usr", "/lib", "/lib64", "/bin", "/etc", "/opt/venv")


class _Ruleset(ctypes.Structure):
    _fields_ = [("fs", ctypes.c_uint64), ("net", ctypes.c_uint64), ("scoped", ctypes.c_uint64)]


class _PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def abi_version() -> int:
    """Version de l'interface Landlock offerte par le noyau (0 si indisponible)."""
    if platform.system() != "Linux" or platform.machine() not in _ARCHES:
        return 0
    libc = ctypes.CDLL(None, use_errno=True)
    v = libc.syscall(_SYS["create"], None, ctypes.c_size_t(0), ctypes.c_uint32(1))
    return max(v, 0)


def _fs_rights(abi: int) -> int:
    rights = READ | WRITE | MAKE_CHAR | MAKE_SOCK | MAKE_FIFO | MAKE_BLOCK | MAKE_SYM
    if abi >= 2:
        rights |= REFER
    if abi >= 3:
        rights |= TRUNCATE
    if abi >= 5:
        rights |= IOCTL_DEV
    return rights


def code_paths(work_dir: str) -> tuple[str, ...]:
    """Emplacements du code Python réellement utilisés (préfixes, ``sys.path``), hors données."""
    import sys

    work = os.path.realpath(work_dir)
    out = []
    for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *sys.path):
        if not p or not os.path.isabs(p):
            continue
        r = os.path.realpath(p)
        if r in ("/", "/work", "/data", "/tmp") or r.startswith(("/work/", "/data/", "/run/")) or \
                r == work or work.startswith(r + os.sep):
            continue  # jamais un répertoire de données, ni un parent du répertoire de la tâche
        out.append(r)
    return tuple(dict.fromkeys(out))


def confine(work_dir: str, read_only: tuple[str, ...] = READ_ONLY) -> int:
    """Restreint le processus courant (et ses descendants). Renvoie l'ABI appliquée (0 : rien)."""
    read_only = tuple(dict.fromkeys(read_only + code_paths(work_dir)))
    abi = abi_version()
    if abi < 1:
        return 0
    libc = ctypes.CDLL(None, use_errno=True)
    handled = _fs_rights(abi)
    attr = _Ruleset(handled, NET_BIND_TCP | NET_CONNECT_TCP if abi >= 4 else 0,
                    SCOPE_ABSTRACT_UNIX | SCOPE_SIGNAL if abi >= 6 else 0)
    size = 8 if abi < 4 else (16 if abi < 6 else 24)
    fd = libc.syscall(_SYS["create"], ctypes.byref(attr), ctypes.c_size_t(size), ctypes.c_uint32(0))
    if fd < 0:
        raise OSError(ctypes.get_errno(), "landlock_create_ruleset")
    try:
        rules: list[tuple[str, int]] = [(p, READ) for p in read_only]
        rules += [(work_dir, handled & ~(EXECUTE | MAKE_CHAR | MAKE_BLOCK | MAKE_SOCK | MAKE_FIFO))]
        rules += [("/dev/null", READ_FILE | WRITE_FILE), ("/dev/urandom", READ_FILE)]
        rules += [(f"/proc/{os.getpid()}", READ_FILE | READ_DIR)]
        for path, rights in rules:
            try:
                pfd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                if not os.path.isdir(path):  # sur un fichier, seuls les droits de fichier sont admis
                    rights &= EXECUTE | WRITE_FILE | READ_FILE | TRUNCATE | IOCTL_DEV
                rule = _PathBeneath(rights & handled, pfd)
                if libc.syscall(_SYS["add_rule"], fd, ctypes.c_int(1), ctypes.byref(rule), ctypes.c_uint32(0)):
                    raise OSError(ctypes.get_errno(), f"landlock_add_rule {path}")
            finally:
                os.close(pfd)
        # no_new_privs : déjà imposé par Docker, rappelé pour une exécution hors conteneur.
        libc.prctl(38, 1, 0, 0, 0)
        if libc.syscall(_SYS["restrict"], fd, ctypes.c_uint32(0)):
            raise OSError(ctypes.get_errno(), "landlock_restrict_self")
    finally:
        os.close(fd)
    return abi


def apply_from_env(work_dir: str) -> int:
    mode = os.environ.get("SANDBOX_CONFINEMENT", "auto")
    if mode == "desactive":
        return 0
    lecture = READ_ONLY
    # Modèles Tesseract installés hors de /usr (deploy/docker-compose.ocr-best.yml) : lecture seule.
    tessdata = os.environ.get("TESSDATA_PREFIX", "")
    if os.path.isabs(tessdata) and os.path.isdir(tessdata):
        lecture = (*READ_ONLY, os.path.realpath(tessdata))
    try:
        abi = confine(work_dir, lecture)
    except OSError:
        abi = 0
    if abi == 0 and mode == "requis":
        raise SystemExit(7)
    return abi
