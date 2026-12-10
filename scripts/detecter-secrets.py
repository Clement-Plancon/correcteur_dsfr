"""Détection hors ligne de secrets dans les fichiers suivis par Git (ou dans une liste donnée).

    python3 scripts/detecter-secrets.py [--racine RÉP] [fichier…]

Sans liste, examine tous les fichiers suivis (git ls-files). Recherche les clés privées, jetons
d'API reconnaissables, jetons JWT, affectations de mots de passe ou de clés en clair, et les
fichiers de secrets ou de configuration locale versionnés par erreur. Une ligne volontairement
factice (test) se marque par le commentaire « secret-factice ». N'affiche jamais la valeur trouvée.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

MOTIFS = {
    "clé privée": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "clé AWS": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "jeton GitHub": re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    "jeton GitLab": re.compile(r"\bglpat-[A-Za-z0-9_-]{20}\b"),
    "jeton Slack": re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    "clé d'API Anthropic ou OpenAI": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{32,}"),
    "clé d'API Google": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "jeton JWT": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "secret en clair": re.compile(
        r"""(?i)\b(?:password|passwd|mot_?de_?passe|secret|api_?key|token|jeton)\w*\s*[:=]\s*["']([^"'\s$<>{}]{16,})["']"""),
}
# Fichiers qui ne doivent jamais être versionnés.
INTERDITS = [
    (re.compile(r"(^|/)deploy/secrets/(?!\.gitkeep$|\.gitignore$|README)"), "secret de déploiement"),
    (re.compile(r"(^|/)\.env$"), "configuration locale (.env)"),
    (re.compile(r"\.(?:key|p12|pfx|jks)$"), "clé ou magasin de clés"),
    (re.compile(r"(^|/)id_(?:rsa|ed25519|ecdsa)$"), "clé SSH"),
]
BINAIRES = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".tar", ".docx", ".xlsx", ".pptx", ".odt",
            ".ods", ".odp", ".epub", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".tif", ".tiff", ".doc", ".xls",
            ".ppt", ".gguf", ".jar", ".webp", ".bin"}


def faux_secret(valeur: str) -> bool:
    """Valeurs manifestement non secrètes (exemples, variables, chemins)."""
    v = valeur.lower()
    return (v.startswith(("/", "./", "http")) or "exemple" in v or "example" in v or "changeme" in v
            or "xxxx" in v or len(set(valeur)) < 6)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", type=Path, default=Path.cwd())
    ap.add_argument("--liste", type=Path, help="fichier contenant la liste des fichiers à examiner")
    ap.add_argument("fichiers", nargs="*")
    args = ap.parse_args()
    racine = args.racine.resolve()
    if args.liste:
        args.fichiers = args.liste.read_text().splitlines()
    fichiers = args.fichiers or subprocess.run(
        ["git", "ls-files", "-z"], cwd=racine, check=True, capture_output=True, text=True).stdout.split("\0")
    trouves = 0
    for rel in filter(None, fichiers):
        for motif, nature in INTERDITS:
            if motif.search(rel):
                print(f"{rel} : {nature} versionné")
                trouves += 1
        p = racine / rel
        if p.suffix.lower() in BINAIRES or not p.is_file() or p.stat().st_size > 5_000_000:
            continue
        try:
            lignes = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for n, ligne in enumerate(lignes, 1):
            if "secret-factice" in ligne:
                continue
            for nature, motif in MOTIFS.items():
                m = motif.search(ligne)
                if m and not (nature == "secret en clair" and faux_secret(m.group(1))):
                    print(f"{rel}:{n} : {nature} probable (valeur non affichée)")
                    trouves += 1
    print(f"{len([f for f in fichiers if f])} fichiers examinés, {trouves} secret(s) probable(s).")
    return 1 if trouves else 0


if __name__ == "__main__":
    sys.exit(main())
