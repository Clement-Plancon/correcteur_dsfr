"""Parcours de chaque format déclaré dans docs/FORMAT_SUPPORT.md sur la pile déployée.

Pour chaque format : dépôt, analyse, acceptation de la première proposition, export
(fichier corrigé, copie annotée ou texte corrigé selon le format), téléchargement et
contrôle du résultat (correction présente, archive et XML valides, ouverture par
LibreOffice si celui-ci est installé sur le poste). Les échantillons sont produits à la
volée (fixtures des tests de l'API) ; aucun document réel n'est utilisé.

    cd backend && uv run python ../scripts/verifier-formats.py [--base http://127.0.0.1:8080]
        [--sortie ../evaluation/results/formats.json]
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx
import pypdfium2 as pdfium
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from tests.office_fixtures import (
    ODT_CONTENT,
    ODT_STYLES,
    make_docx,
    make_epub,
    make_odf,
    make_pptx,
    make_xlsx,
)

FIX = ROOT / "backend" / "tests" / "fixtures"
SOFFICE = shutil.which("soffice")
TEXTE = "Les enfant jouent dans le jardin. Une erreurr de frappe."


def _soffice_convert(src: Path, fmt: str, out: Path) -> Path | None:
    if not SOFFICE:
        return None
    subprocess.run([SOFFICE, "--headless", "--convert-to", fmt, "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=180)
    return out / f"{src.stem}.{fmt}"


def samples(tmp: Path) -> dict[str, Path | None]:
    s: dict[str, Path | None] = {}
    (tmp / "a.txt").write_text(TEXTE + "\n", encoding="utf-8")
    s["txt"] = tmp / "a.txt"
    (tmp / "a.md").write_text(f"# Titre\n\n{TEXTE}\n\n```\ncode enfant jouent\n```\n", encoding="utf-8")
    s["md"] = tmp / "a.md"
    (tmp / "a.csv").write_text(f"id;commentaire\n1;{TEXTE}\n", encoding="utf-8")
    s["csv"] = tmp / "a.csv"
    s["docx"] = make_docx(tmp / "a.docx")
    s["pptx"] = make_pptx(tmp / "a.pptx")
    s["xlsx"] = make_xlsx(tmp / "a.xlsx")
    s["odt"] = make_odf(tmp / "a.odt", "odt", ODT_CONTENT, ODT_STYLES)
    s["odp"] = _soffice_convert(s["pptx"], "odp", tmp)
    s["ods"] = _soffice_convert(s["xlsx"], "ods", tmp)
    s["html"] = FIX / "exemple.html"
    s["epub"] = make_epub(tmp / "a.epub", None)
    (tmp / "a.eml").write_bytes(("From: agent@exemple.fr\nTo: service@exemple.fr\nSubject: Essai\n"
                                 "MIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n"
                                 f"Content-Transfer-Encoding: 8bit\n\n{TEXTE}\n").encode())
    s["eml"] = tmp / "a.eml"
    s["pdf"] = FIX / "exemple.pdf"
    page = pdfium.PdfDocument(str(FIX / "exemple.pdf"))[0].render(scale=200 / 72).to_pil().convert("L")
    for fmt, ext in (("png", "png"), ("jpeg", "jpg"), ("tiff", "tif"), ("webp", "webp")):
        p = tmp / f"scan.{ext}"
        page.save(p, format=fmt.upper(), **({"quality": 92} if fmt in ("jpeg", "webp") else {}))
        s[fmt] = p
    s["doc"] = FIX / "exemple.doc"
    s["xls"] = FIX / "exemple.xls"
    s["ppt"] = _soffice_convert(s["pptx"], "ppt", tmp)
    s["rtf"] = _soffice_convert(s["docx"], "rtf", tmp)
    return s


def check_output(fmt: str, data: bytes, replacement: str, tmp: Path, kind: str) -> list[str]:
    """Contrôles du fichier produit ; renvoie la liste des problèmes."""
    problems = []
    if kind == "texte" or fmt in ("txt", "md", "csv", "html", "eml"):
        text = data.decode("utf-8", "replace")
        if replacement not in text:
            problems.append("correction absente du fichier")
        return problems
    if fmt == "pdf":
        if not data.startswith(b"%PDF-") or b"/Highlight" not in data:
            problems.append("copie annotée invalide")
        return problems
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() is not None:
                problems.append("archive corrompue")
            xml_text = []
            for n in z.namelist():
                if n.endswith((".xml", ".xhtml")):
                    etree.fromstring(z.read(n))  # XML bien formé
                    xml_text.append(z.read(n).decode("utf-8", "replace"))
            if replacement not in "".join(xml_text):
                problems.append("correction absente du XML")
    except (zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        problems.append(f"fichier illisible : {exc.__class__.__name__}")
        return problems
    if SOFFICE and fmt != "epub":
        out_ext = {"doc": "docx", "xls": "xlsx", "ppt": "pptx", "rtf": "docx"}.get(fmt, fmt)
        f = tmp / f"sortie.{out_ext}"
        f.write_bytes(data)
        try:
            r = _soffice_convert(f, "pdf", tmp / "pdf")
            if not r or not r.exists() or r.stat().st_size < 500:
                problems.append("LibreOffice n'a pas ouvert le fichier")
        except subprocess.SubprocessError:
            problems.append("LibreOffice n'a pas ouvert le fichier")
    return problems


def run_one(c: httpx.Client, fmt: str, path: Path, tmp: Path) -> dict:
    t0 = time.monotonic()
    r = c.post("/api/v1/documents", files={"files": (path.name, path.read_bytes())}).json()[0]
    if r.get("status") == "erreur":
        return {"format": fmt, "ok": False, "etape": "dépôt", "detail": r.get("error")}
    jid, tok = r["id"], r["token"]
    h = {"X-Document-Token": tok}
    try:
        while True:
            st = c.get(f"/api/v1/documents/{jid}", headers=h).json()
            if st["status"] in ("pret", "erreur", "annule"):
                break
            if time.monotonic() - t0 > 600:
                return {"format": fmt, "ok": False, "etape": "analyse", "detail": "délai dépassé"}
            time.sleep(0.5)
        if st["status"] != "pret":
            return {"format": fmt, "ok": False, "etape": "analyse", "detail": st.get("error")}
        res = c.get(f"/api/v1/documents/{jid}/result", headers=h).json()
        sugg = [(sid, s) for sid, lst in res["suggestions"].items() for s in lst
                if s["replacements"] and s["kind"] == "erreur"]
        if not sugg:
            return {"format": fmt, "ok": False, "etape": "analyse", "detail": "aucun signalement"}
        sid, s = sugg[0]
        dec = [{"segment_id": sid, "suggestion_id": s["id"], "start": s["start"], "end": s["end"],
                "replacement": s["replacements"][0]}]
        kind = "document" if st.get("reinjection", True) else "texte"
        e = c.post(f"/api/v1/documents/{jid}/export", headers=h, json={"kind": kind, "decisions": dec})
        if e.status_code == 400:  # format sans réinjection (images) : texte corrigé
            kind = "texte"
            e = c.post(f"/api/v1/documents/{jid}/export", headers=h, json={"kind": kind, "decisions": dec})
        if e.status_code != 200:
            return {"format": fmt, "ok": False, "etape": "export", "detail": e.text[:200]}
        info = e.json()
        data = c.get(f"/api/v1/documents/{jid}/download/{kind}", headers=h).content
        problems = check_output(st["format"] if kind == "document" else fmt, data, s["replacements"][0], tmp, kind)
        return {"format": fmt, "ok": not problems and info["applied"] == 1, "etape": "contrôle",
                "detail": "; ".join(problems) or None, "export": kind, "fichier": info["name"].rsplit(".", 1)[-1],
                "signalements": sum(len(v) for v in res["suggestions"].values()),
                "duree_s": round(time.monotonic() - t0, 1)}
    finally:
        c.delete(f"/api/v1/documents/{jid}", headers=h)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--sortie")
    a = ap.parse_args()
    out = []
    with tempfile.TemporaryDirectory() as d, httpx.Client(base_url=a.base, timeout=120) as c:
        tmp = Path(d)
        cfg = c.get("/api/v1/config").json()
        for fmt, path in samples(tmp).items():
            if path is None:
                out.append({"format": fmt, "ok": None, "detail": "échantillon non produit (LibreOffice absent du poste)"})
            else:
                out.append(run_one(c, fmt, path, tmp))
            r = out[-1]
            print(f"{fmt:5s} {'OK' if r['ok'] else ('—' if r['ok'] is None else 'ÉCHEC')} "
                  f"{r.get('export', '')} {r.get('fichier', '')} {r.get('duree_s', '')} {r.get('detail') or ''}",
                  flush=True)
    report = {"date": time.strftime("%Y-%m-%d"), "fonctions": cfg["features"],
              "libreoffice_local": bool(SOFFICE), "formats": out}
    if a.sortie:
        Path(a.sortie).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if any(r["ok"] is False for r in out):
        sys.exit(1)


if __name__ == "__main__":
    main()
