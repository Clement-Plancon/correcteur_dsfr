"""Fabrique tests/fixtures/tableau.pdf : DOCX avec un tableau 3 × 4 entre deux paragraphes, converti
par LibreOffice.   cd backend && uv run python tests/fixtures/sources/tableau_pdf.py RÉP"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from office_fixtures import make_docx

rep = Path(sys.argv[1])


def cell(t):
    return f'<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>'


rows = [("Service", "Responsable", "Observation"),
        ("Accueil", "Madame Durand", "Les usagés sont reçus le matin."),
        ("Comptabilité", "Monsieur Martin", "Les factures sont payées chaque mois."),
        ("Archives", "Madame Petit", "Le classement est a revoir.")]
tbl = '<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/></w:tblPr>' + "".join(
    "<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>" for r in rows) + "</w:tbl>"
body = ('<w:p><w:r><w:t>Tableau de répartition des services.</w:t></w:r></w:p>' + tbl +
        '<w:p><w:r><w:t>Ce paragraphe suit le tableau et reste un paragraphe distinct.</w:t></w:r></w:p>'
        '<w:p><w:r><w:t xml:space="preserve">Introduction</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>3</w:t></w:r></w:p>'
        '<w:sectPr/>')
make_docx(rep / "tableau.docx", body)
subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{rep}/lo",
                "--convert-to", "pdf", "--outdir", str(rep), str(rep / "tableau.docx")], check=True)
