#!/usr/bin/env python3
"""Essai de volume : un DOCX proche de la limite MAX_TEXT_CHARS (paragraphes du corpus `dev`)
est déposé, analysé, puis exporté en acceptant la première proposition de chaque signalement.
Mesure la durée d'analyse et d'export et vérifie que le document produit reste valide.

    cd backend && uv run python ../evaluation/volume_document.py --api http://127.0.0.1:8000 \\
        --caracteres 480000 --sortie ../evaluation/results/volume-document.json
"""

from __future__ import annotations

import argparse
import collections
import io
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE.parent / "backend"))
from corpus_format import load_split

from tests.office_fixtures import make_docx


def _nombre(v: int | list) -> int:
    return v if isinstance(v, int) else len(v)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--caracteres", type=int, default=480_000)
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args()
    items = load_split(RACINE / "corpus", "dev")
    paras = [it.text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") for it in items if len(it.text) > 40]
    corps, n, i = [], 0, 0
    while n < args.caracteres:
        p = paras[i % len(paras)]
        i += 1
        corps.append(f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>')
        n += len(p)
    with tempfile.TemporaryDirectory() as tmp:
        data = make_docx(Path(tmp) / "volume.docx", "".join(corps)).read_bytes()
    c = httpx.Client(base_url=args.api, timeout=600)
    t0 = time.monotonic()
    j = c.post("/api/v1/documents", files={"files": ("volume.docx", data)}).json()[0]
    h = {"X-Document-Token": j["token"]}
    while (s := c.get(f"/api/v1/documents/{j['id']}", headers=h).json())["status"] not in {"pret", "erreur", "annule"}:
        time.sleep(1)
    analyse = time.monotonic() - t0
    r = c.get(f"/api/v1/documents/{j['id']}/result", headers=h).json()
    sugg = [dict(x, segment_id=k) for k, lst in r["suggestions"].items() for x in lst if x.get("replacements")]
    decisions = [{"segment_id": x["segment_id"], "suggestion_id": x["id"], "start": x["start"], "end": x["end"],
                  "replacement": x["replacements"][0]} for x in sugg]
    t1 = time.monotonic()
    e = c.post(f"/api/v1/documents/{j['id']}/export", headers=h, json={"kind": "document", "decisions": decisions})
    export = time.monotonic() - t1
    e.raise_for_status()
    rapport = e.json()
    fichier = c.get(f"/api/v1/documents/{j['id']}/download/document", headers=h).content
    with zipfile.ZipFile(io.BytesIO(fichier)) as z:
        xml = z.read("word/document.xml").decode()
    c.delete(f"/api/v1/documents/{j['id']}", headers=h)
    res = {
        "date": time.strftime("%Y-%m-%d"), "caracteres": n, "paragraphes": len(corps), "octets": len(data),
        "statut": s["status"], "analyse_s": round(analyse, 1), "segments": len(r["segments"]),
        "decisions": len(decisions), "export_s": round(export, 1), "appliquees": _nombre(rapport["applied"]),
        "ecartees": _nombre(rapport["skipped"]),
        "motifs_ecart": dict(collections.Counter(str(x.get("reason", "")) if isinstance(x, dict) else str(x)
                                                 for x in (rapport["skipped"] if isinstance(rapport["skipped"], list) else []))),
        "paragraphes_exportes": xml.count("<w:p>") + xml.count("<w:p "),
    }
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if args.sortie:
        args.sortie.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
