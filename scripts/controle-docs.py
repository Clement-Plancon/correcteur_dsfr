"""Contrôle de la documentation versionnée (hors ligne).

    python3 scripts/controle-docs.py

- liens relatifs des fichiers Markdown : la cible existe ;
- scripts et fichiers cités entre accents graves (`scripts/…`, `docs/…`, `deploy/…`) : ils existent ;
- aucune référence active à une intégration continue distante (GitHub Actions, workflows) :
  seules les mentions historiques ou qui en constatent la suppression sont admises ;
- aucune mention de badge d'intégration continue.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIEN = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CITE = re.compile(r"`((?:scripts|docs|deploy|evaluation|services|backend|frontend)/[^`\s*<>{}]+)`")
CI = re.compile(r"GitHub Actions|\.github/workflows|actions/checkout|workflow_dispatch", re.IGNORECASE)
CI_ADMIS = re.compile(r"suppr|retir|n['’]utilise|ni GitHub|aucune? (?:CI|intégration)|historique|plus de |"
                      r"N['’]ajoutez pas|abandonn|remplac|pas de workflow", re.IGNORECASE)
HISTORIQUES = {"WORKLOG.md", "CHANGELOG.md"}
# Documents prévus, cités avant d'exister (produits à la publication).
PREVUS = {"docs/RELEASE_REPORT_1.0.0.md"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--liste", type=Path, help="liste des fichiers versionnés (instantané sans .git)")
    a = ap.parse_args()
    if a.liste:
        fichiers = [f for f in a.liste.read_text().splitlines() if f.endswith(".md")]
    else:
        fichiers = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True,
                                  check=True).stdout.split()
    erreurs = []
    for rel in fichiers:
        if rel.startswith(("evaluation/corpus/", "frontend/node_modules/")):
            continue
        p = ROOT / rel
        if not p.exists():
            continue
        texte = p.read_text(encoding="utf-8")
        lignes = texte.splitlines()
        historique = rel in HISTORIQUES or rel.startswith("docs/historique/")
        for n, ligne in enumerate(lignes, 1):
            contexte = " ".join(lignes[max(0, n - 2):n + 1])
            for cible in LIEN.findall(ligne):
                if re.match(r"^[a-z]+:", cible) or cible.startswith("#"):
                    continue
                chemin = (p.parent / cible.split("#", 1)[0]).resolve()
                if not chemin.exists():
                    erreurs.append(f"{rel}:{n} : lien rompu → {cible}")
            for cite in CITE.findall(ligne):
                c = cite.rstrip(".,;:)")
                if any(x in c for x in ("…", "X.Y.Z", "AAAA", "<", "NOM", "*")):
                    continue
                if (not (ROOT / c).exists() and not (ROOT / c.split(" ")[0]).exists()
                        and not historique and c not in PREVUS):
                    erreurs.append(f"{rel}:{n} : fichier cité introuvable → {c}")
            if CI.search(ligne) and not historique and not CI_ADMIS.search(contexte):
                erreurs.append(f"{rel}:{n} : référence à une intégration continue distante")
            if re.search(r"badge", ligne, re.IGNORECASE) and re.search(r"workflow|actions|ci\b", ligne, re.IGNORECASE):
                erreurs.append(f"{rel}:{n} : badge d'intégration continue")
    for e in erreurs:
        print(e)
    print(f"{len(fichiers)} fichiers Markdown examinés, {len(erreurs)} problème(s).")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
