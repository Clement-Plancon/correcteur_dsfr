#!/usr/bin/env python3
"""Construit le lexique facultatif (définitions et antonymes) à partir du Wiktionnaire.

Source : extraction du Wiktionnaire francophone par wiktextract (https://kaikki.org/frwiktionary/,
fichier ``raw-wiktextract-data.jsonl.gz``), licence **CC BY-SA 4.0**. Le fichier source est
téléchargé par l'administrateur sur un poste connecté ; ce script ne télécharge rien. Le lexique
produit (SQLite, quelques dizaines de mégaoctets) est ensuite copié sur le serveur et monté en
lecture seule dans le service ``api`` (voir docs/adr/0013-lexique-wiktionnaire.md).

    python3 scripts/construire-lexique.py raw-wiktextract-data.jsonl.gz lexique-fr.sqlite

Conservé pour chaque mot français : nature, jusqu'à 6 sens (définition et domaine), antonymes,
et, pour une forme fléchie (« mangés »), le lemme auquel elle renvoie. Aucune autre donnée
(exemples, prononciations, traductions, étymologie) n'est reprise.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

MAX_SENSES = 6
MAX_GLOSS = 400
MAX_ANTONYMS = 20
SCHEMA = """
CREATE TABLE entree (mot TEXT NOT NULL, cle TEXT NOT NULL, nature TEXT, sens TEXT NOT NULL,
                     antonymes TEXT NOT NULL, renvois TEXT NOT NULL);
CREATE TABLE meta (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
"""


def key(word: str) -> str:
    return unicodedata.normalize("NFC", word).strip().lower()


def entry(d: dict) -> tuple | None:
    word = (d.get("word") or "").strip()
    if not word or len(word) > 80 or d.get("lang_code") != "fr":
        return None
    senses, forms = [], []
    antonyms = [a.get("word", "") for a in d.get("antonyms", []) if isinstance(a, dict)]
    for s in d.get("senses", []):
        antonyms += [a.get("word", "") for a in s.get("antonyms", []) if isinstance(a, dict)]
        for f in s.get("form_of", []) + s.get("alt_of", []):
            if isinstance(f, dict) and f.get("word"):
                forms.append(f["word"])
        glosses = [g for g in s.get("glosses", []) if isinstance(g, str) and g.strip()]
        if not glosses or len(senses) >= MAX_SENSES:
            continue
        gloss = " ".join(glosses[-1].split())[:MAX_GLOSS]
        domains = [t for t in s.get("raw_tags", []) if isinstance(t, str)][:3]
        senses.append({"definition": gloss, "domaines": domains})
    antonyms = list(dict.fromkeys(a.strip() for a in antonyms if a and a.strip() and a.strip() != word))
    forms = list(dict.fromkeys(f for f in forms if f != word))
    if not senses and not antonyms:
        return None
    return (word, key(word), d.get("pos_title") or d.get("pos") or "", json.dumps(senses, ensure_ascii=False),
            json.dumps(antonyms[:MAX_ANTONYMS], ensure_ascii=False), json.dumps(forms[:5], ensure_ascii=False))


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    n = kept = 0
    t = time.time()
    opener = gzip.open if src.suffix == ".gz" else open
    batch = []
    with opener(src, "rt", encoding="utf-8") as f:
        for line in f:
            n += 1
            try:
                d = json.loads(line)
            except ValueError:
                continue
            row = entry(d)
            if row:
                batch.append(row)
                kept += 1
            if len(batch) >= 5000:
                db.executemany("INSERT INTO entree VALUES (?,?,?,?,?,?)", batch)
                batch.clear()
            if n % 500000 == 0:
                print(f"{n} articles lus, {kept} retenus ({time.time() - t:.0f} s)", flush=True)
    if batch:
        db.executemany("INSERT INTO entree VALUES (?,?,?,?,?,?)", batch)
    db.execute("CREATE INDEX entree_cle ON entree (cle)")
    meta = {"source": "Wiktionnaire francophone, extraction wiktextract (kaikki.org)",
            "licence": "CC BY-SA 4.0", "fichier": src.name,
            "date_fichier": time.strftime("%Y-%m-%d", time.gmtime(src.stat().st_mtime)),
            "construit_le": time.strftime("%Y-%m-%d"), "entrees": str(kept), "format": "1"}
    db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(f"{kept} entrées sur {n} articles → {out} ({out.stat().st_size / 1e6:.0f} Mo)")


if __name__ == "__main__":
    main()
