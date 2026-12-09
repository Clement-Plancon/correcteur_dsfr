"""Fausses alertes du moteur propre sur un texte réputé correct : la documentation du projet.

La documentation française du dépôt (plusieurs dizaines de milliers de mots, rédigés et relus)
sert de texte témoin : tout signalement de grammaire du moteur propre y est soit une faute réelle
de la documentation, soit une fausse alerte à examiner. Les exemples cités entre guillemets
français (« … »), qui contiennent souvent des fautes volontaires, sont ignorés, ainsi que le code,
les tableaux et les titres. Ce contrôle complète les corpus annotés : il a révélé des faux positifs
absents de dev et dev2 (« ne les traite pas », « l'accord des moteurs stable »).

    cd backend && uv run python ../evaluation/texte_correct.py [--json SORTIE]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from correcteur.linguistique import moteur

CITATION = re.compile(r"«[^»]*»")


def paragraphes(chemin: Path) -> list[str]:
    texte = re.sub(r"```.*?```", "", chemin.read_text(encoding="utf-8"), flags=re.DOTALL)
    out = []
    for bloc in re.split(r"\n\s*\n", texte):
        lignes = [ligne.strip() for ligne in bloc.split("\n")]
        if any(ligne.startswith(("|", "#", "<")) for ligne in lignes):
            continue
        p = re.sub(r"^[-*] ", "", " ".join(lignes))
        out.append(re.sub(r"`[^`]*`", "X", p))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", type=Path, help="écrire le détail dans ce fichier")
    args = ap.parse_args()
    fichiers = sorted({*RACINE.glob("docs/**/*.md"), *RACINE.glob("*.md")})
    mots, alertes = 0, []
    for f in fichiers:
        for p in paragraphes(f):
            mots += len(p.split())
            citations = [(m.start(), m.end()) for m in CITATION.finditer(p)]
            for s in moteur.signalements(p):
                if s.categorie not in ("grammaire", "conjugaison"):
                    continue
                if any(a <= s.debut and s.fin <= b for a, b in citations):
                    continue
                alertes.append({"fichier": str(f.relative_to(RACINE)), "regle": s.regle, "mot": p[s.debut:s.fin],
                                "propositions": s.propositions[:3],
                                "contexte": p[max(0, s.debut - 60):s.fin + 30]})
    print(f"{len(fichiers)} fichiers, {mots} mots, {len(alertes)} signalements hors citations")
    for a in alertes:
        print(f"  {a['regle']:<22} {a['mot']!r} → {a['propositions']} | {a['fichier']} | …{a['contexte']}…")
    if args.json:
        args.json.write_text(json.dumps({"mots": mots, "signalements": alertes}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
