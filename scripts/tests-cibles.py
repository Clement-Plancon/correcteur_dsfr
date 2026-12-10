"""Tests lents de l'API concernés par une liste de fichiers modifiés (validation rapide).

    git diff --name-only … | python3 scripts/tests-cibles.py

Affiche les fichiers de test (relatifs à backend/) dont les tests marqués « lent » doivent être
exécutés en plus des tests rapides, une ligne par fichier. Les tests rapides sont toujours tous
exécutés ; la validation complète exécute tout.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
REGLES = [
    (r"backend/correcteur/documents/(ocr|image_text|image_adapter)",
     ["test_ocr.py", "test_ocr_pretraitement.py", "test_image_text.py"]),
    (r"backend/correcteur/documents/pdf", ["test_pdf.py", "test_pdf_direct.py", "test_ocr.py",
                                           "test_ocr_pretraitement.py"]),
    (r"backend/correcteur/documents/zones", ["test_rendu.py", "test_zones.py"]),
    (r"backend/correcteur/documents/(legacy|convert)|services/convertisseur/", ["test_legacy.py"]),
    (r"backend/correcteur/documents/(package|runs|base|registry|sandbox|confinement|pptx_objects)",
     ["test_docx.py", "test_pptx.py", "test_xlsx.py", "test_rendu.py", "test_zones.py"]),
    (r"backend/tests/(office_fixtures|conftest)\.py", ["test_rendu.py", "test_zones.py"]),
    (r"backend/(pyproject\.toml|uv\.lock)|backend/Dockerfile", ["*"]),
]


def _a_des_tests_lents(nom: str) -> bool:
    """Même définition que tests/conftest.py : module lent, ou test dont le nom cite LibreOffice."""
    conftest = (BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8")
    m = re.search(r"_MODULES_LENTS = \{([^}]*)\}", conftest)
    lents = set(re.findall(r'"(\w+)"', m.group(1))) if m else set()
    if nom.removesuffix(".py") in lents:
        return True
    return re.search(r"def test_\w*libreoffice", (BACKEND / "tests" / nom).read_text(encoding="utf-8")) is not None


def main() -> int:
    tests = {p.name for p in (BACKEND / "tests").glob("test_*.py")}
    choisis: set[str] = set()
    for f in (line.strip() for line in sys.stdin if line.strip()):
        m = re.match(r"backend/tests/(test_\w+\.py)$", f)
        if m:
            choisis.add(m.group(1))
        m = re.match(r"backend/correcteur/documents/(\w+?)(_adapter)?\.py$", f)
        if m and f"test_{m.group(1)}.py" in tests:
            choisis.add(f"test_{m.group(1)}.py")
        for motif, cibles in REGLES:
            if re.search(motif, f):
                choisis |= tests if cibles == ["*"] else set(cibles)
    for t in sorted(choisis & tests):
        if _a_des_tests_lents(t):  # sinon pytest -m lent ne collecterait rien (code 5)
            print(f"tests/{t}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
