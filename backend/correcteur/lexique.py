"""Lexique facultatif : définitions et antonymes issus du Wiktionnaire (CC BY-SA 4.0).

Le fichier SQLite est construit hors ligne par ``scripts/construire-lexique.py`` puis monté en
lecture seule ; il est ouvert en mode immuable, sans écriture ni journal. Sans ce fichier, les
fonctions « Définitions » et « Antonymes » ne sont pas proposées.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import unicodedata
from functools import cached_property
from pathlib import Path

MAX_ENTRIES = 12


class Lexique:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._db: sqlite3.Connection | None = None

    @property
    def available(self) -> bool:
        return self.path.is_file() and bool(self.meta)

    def _conn(self) -> sqlite3.Connection:
        if self._db is None:
            self._db = sqlite3.connect(f"file:{self.path}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        return self._db

    @cached_property
    def meta(self) -> dict[str, str]:
        if not self.path.is_file():
            return {}
        try:
            with self._lock:
                return dict(self._conn().execute("SELECT cle, valeur FROM meta").fetchall())
        except sqlite3.Error:
            return {}

    def _rows(self, word: str) -> list[dict]:
        key = unicodedata.normalize("NFC", word).strip().lower()
        with self._lock:
            rows = self._conn().execute(
                "SELECT mot, nature, sens, antonymes, renvois FROM entree WHERE cle = ? LIMIT ?",
                (key, MAX_ENTRIES)).fetchall()
        out = [{"mot": m, "nature": n, "sens": json.loads(s), "antonymes": json.loads(a), "renvois": json.loads(r)}
               for m, n, s, a, r in rows]
        exact = unicodedata.normalize("NFC", word).strip()
        return sorted(out, key=lambda e: e["mot"] != exact)  # graphie exacte d'abord (« Paris » / « paris »)

    def lookup(self, word: str) -> dict:
        """Entrées du mot ; pour une forme fléchie, entrées du lemme ajoutées (« mangés » → « manger »)."""
        entries = self._rows(word)
        lemmas = list(dict.fromkeys(r for e in entries for r in e["renvois"]))[:3]
        seen = {e["mot"] for e in entries}
        for lemma in lemmas:
            entries += [e for e in self._rows(lemma) if e["mot"] not in seen or e["mot"] == lemma]
            seen.add(lemma)
        source = {"nom": "Wiktionnaire", "licence": self.meta.get("licence", "CC BY-SA 4.0"),
                  "date": self.meta.get("date_fichier", "")}
        return {"mot": word, "entrees": entries[:MAX_ENTRIES], "lemmes": lemmas, "source": source}
