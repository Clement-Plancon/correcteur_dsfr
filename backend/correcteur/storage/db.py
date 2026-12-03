"""Persistance SQLite : dictionnaires d'instance et paramètres d'administration.

Aucun texte ni document utilisateur n'est jamais enregistré ici.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS dictionaries (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    builtin INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    profiles TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT '',
    license TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dictionary_id TEXT NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
    term TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'autorise',
    replacement TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    builtin INTEGER NOT NULL DEFAULT 0,
    UNIQUE(dictionary_id, term)
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._version = 0

    @property
    def version(self) -> int:
        """Compteur incrémenté à chaque modification (invalidation des caches)."""
        return self._version

    @contextmanager
    def tx(self):
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
                self._version += 1
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def query(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, args))

    # ------------------------------------------------------------ dictionnaires
    def seed_builtin(self) -> None:
        """Charge ou met à jour les dictionnaires fournis avec le logiciel."""
        pkg = resources.files("correcteur") / "data" / "dictionaries"
        for f in sorted(pkg.iterdir()):
            if not f.name.endswith(".json"):
                continue
            d = json.loads(f.read_text(encoding="utf-8"))
            with self.tx() as c:
                exists = c.execute("SELECT 1 FROM dictionaries WHERE id=?", (d["id"],)).fetchone()
                if exists:
                    c.execute("UPDATE dictionaries SET label=?, description=?, builtin=1, profiles=?, source=?, "
                              "license=? WHERE id=?",
                              (d["label"], d["description"], json.dumps(d.get("profiles", [])),
                               d.get("source", ""), d.get("license", ""), d["id"]))
                else:
                    c.execute("INSERT INTO dictionaries(id,label,description,builtin,enabled,profiles,source,license)"
                              " VALUES (?,?,?,1,1,?,?,?)",
                              (d["id"], d["label"], d["description"], json.dumps(d.get("profiles", [])),
                               d.get("source", ""), d.get("license", "")))
                c.execute("DELETE FROM entries WHERE dictionary_id=? AND builtin=1", (d["id"],))
                for e in d["entries"]:
                    c.execute("INSERT OR IGNORE INTO entries(dictionary_id,term,status,replacement,note,builtin) "
                              "VALUES (?,?,?,?,?,1)",
                              (d["id"], e["term"], e.get("status", "autorise"), e.get("replacement", ""),
                               e.get("note", "")))

    def list_dictionaries(self) -> list[dict]:
        rows = self.query(
            "SELECT d.*, (SELECT COUNT(*) FROM entries e WHERE e.dictionary_id=d.id) AS count "
            "FROM dictionaries d ORDER BY builtin DESC, label")
        return [self._dict_row(r) for r in rows]

    @staticmethod
    def _dict_row(r: sqlite3.Row) -> dict:
        return {
            "id": r["id"], "label": r["label"], "description": r["description"],
            "builtin": bool(r["builtin"]), "enabled": bool(r["enabled"]),
            "profiles": json.loads(r["profiles"]), "source": r["source"], "license": r["license"],
            "count": r["count"] if "count" in r.keys() else None,  # noqa: SIM118 (sqlite3.Row)
        }

    def get_dictionary(self, did: str) -> dict | None:
        rows = self.query("SELECT d.*, (SELECT COUNT(*) FROM entries e WHERE e.dictionary_id=d.id) AS count "
                          "FROM dictionaries d WHERE id=?", (did,))
        return self._dict_row(rows[0]) if rows else None

    def create_dictionary(self, did: str, label: str, description: str, profiles: list[str]) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO dictionaries(id,label,description,builtin,enabled,profiles) VALUES (?,?,?,0,1,?)",
                      (did, label, description, json.dumps(profiles)))

    def update_dictionary(self, did: str, **fields) -> None:
        allowed = {"label", "description", "enabled", "profiles"}
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed and v is not None:
                sets.append(f"{k}=?")
                args.append(json.dumps(v) if k == "profiles" else (int(v) if k == "enabled" else v))
        if not sets:
            return
        with self.tx() as c:
            c.execute(f"UPDATE dictionaries SET {', '.join(sets)} WHERE id=?", (*args, did))

    def delete_dictionary(self, did: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM dictionaries WHERE id=? AND builtin=0", (did,))

    def entries(self, did: str, search: str = "", limit: int = 500, offset: int = 0) -> tuple[list[dict], int]:
        like = f"%{search}%"
        rows = self.query("SELECT * FROM entries WHERE dictionary_id=? AND term LIKE ? ORDER BY term COLLATE NOCASE "
                          "LIMIT ? OFFSET ?", (did, like, limit, offset))
        total = self.query("SELECT COUNT(*) AS n FROM entries WHERE dictionary_id=? AND term LIKE ?", (did, like))[0]["n"]
        return [{"id": r["id"], "term": r["term"], "status": r["status"], "replacement": r["replacement"],
                 "note": r["note"], "builtin": bool(r["builtin"])} for r in rows], total

    def upsert_entries(self, did: str, items: list[dict]) -> int:
        n = 0
        with self.tx() as c:
            for e in items:
                c.execute("INSERT INTO entries(dictionary_id,term,status,replacement,note) VALUES (?,?,?,?,?) "
                          "ON CONFLICT(dictionary_id,term) DO UPDATE SET status=excluded.status, "
                          "replacement=excluded.replacement, note=excluded.note",
                          (did, e["term"].strip(), e.get("status", "autorise"), e.get("replacement", ""),
                           e.get("note", "")))
                n += 1
        return n

    def delete_entry(self, did: str, entry_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM entries WHERE dictionary_id=? AND id=?", (did, entry_id))

    def active_terms(self, profile_id: str) -> list[dict]:
        rows = self.query(
            "SELECT e.term, e.status, e.replacement, e.note, d.label, d.profiles FROM entries e "
            "JOIN dictionaries d ON d.id=e.dictionary_id WHERE d.enabled=1")
        out = []
        for r in rows:
            profiles = json.loads(r["profiles"])
            if profiles and profile_id not in profiles:
                continue
            out.append({"term": r["term"], "status": r["status"], "replacement": r["replacement"],
                        "note": r["note"], "dictionary": r["label"]})
        return out

    # ---------------------------------------------------------------- paramètres
    def get_setting(self, key: str, default=None):
        rows = self.query("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, json.dumps(value)))
