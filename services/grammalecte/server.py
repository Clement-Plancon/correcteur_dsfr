# SPDX-License-Identifier: GPL-3.0-or-later
"""
Service HTTP interne et sans état autour de Grammalecte.

Ce fichier est distribué sous GPL-3.0-or-later car il est lié à Grammalecte
(GPL-3.0). Il s'exécute dans un conteneur dédié et ne communique avec le reste
de l'application que par HTTP (voir docs/adr/0003-licences.md).

Contraintes de conception :
- aucune donnée persistée, aucun cookie, aucune option globale mutable entre
  deux requêtes (contrairement au serveur fourni par Grammalecte) ;
- aucun texte utilisateur n'est écrit dans les journaux ;
- serveur « pre-fork » en bibliothèque standard uniquement : plusieurs
  processus partagent la même socket d'écoute.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import socket
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GRAMMALECTE_PATH = os.environ.get("GRAMMALECTE_PATH", "/opt/grammalecte")
sys.path.insert(0, GRAMMALECTE_PATH)

import grammalecte  # noqa: E402
from grammalecte.fr import conj, gc_engine, thesaurus  # noqa: E402
from grammalecte.graphspell.spellchecker import SpellChecker  # noqa: E402

LOG = logging.getLogger("grammalecte-service")
MAX_BODY = int(os.environ.get("GL_MAX_BODY_BYTES", str(2 * 1024 * 1024)))

SPELL_VARIANTS = {
    "toutes": "fr-allvars.json",
    "classique": "fr-classic.json",
    "rectifiee": "fr-reform.json",
}


class Engine:
    """Moteur chargé une fois par processus."""

    def __init__(self) -> None:
        t0 = time.monotonic()
        self.checker = grammalecte.GrammarChecker("fr")
        self.gce = self.checker.getGCEngine()
        self.default_options = self.gce.getOptions()
        self.spellers = {k: SpellChecker("fr", v) for k, v in SPELL_VARIANTS.items()}
        self.lock = threading.Lock()
        self.load_seconds = time.monotonic() - t0
        self.version = getattr(gc_engine, "__version__", "inconnue")

    def options(self) -> dict:
        labels = self.gce.getOptionLabels("fr") if hasattr(self.gce, "getOptionLabels") else {}
        return {"defaults": self.default_options, "labels": labels}

    def check(self, text: str, options: dict | None, variant: str, spell_suggestions: bool) -> dict:
        dopt = dict(self.default_options)
        if options:
            for k, v in options.items():
                if k in dopt and isinstance(v, bool):
                    dopt[k] = v
        speller = self.spellers.get(variant, self.spellers["toutes"])
        grammar: list[dict] = []
        spelling: list[dict] = []
        offset = 0
        # Grammalecte travaille paragraphe par paragraphe.
        for paragraph in text.split("\n"):
            if paragraph.strip():
                with self.lock:
                    errs = list(self.gce.parse(paragraph, "FR", False, dopt, False))
                    serrs = speller.parseParagraph(paragraph, spell_suggestions)
                for e in errs:
                    grammar.append({
                        "start": e["nStart"] + offset,
                        "end": e["nEnd"] + offset,
                        "rule_id": e.get("sRuleId", ""),
                        "line_id": e.get("sLineId", ""),
                        "type": e.get("sType", ""),
                        "message": e.get("sMessage", ""),
                        "suggestions": list(e.get("aSuggestions", [])),
                        "url": e.get("URL", ""),
                    })
                for s in serrs:
                    spelling.append({
                        "start": s["nStart"] + offset,
                        "end": s["nEnd"] + offset,
                        "word": s["sValue"],
                        "suggestions": list(s.get("aSuggestions", [])),
                    })
            offset += len(paragraph) + 1
        return {"grammar": grammar, "spelling": spelling}

    def suggest(self, word: str, variant: str) -> list[str]:
        speller = self.spellers.get(variant, self.spellers["toutes"])
        out: list[str] = []
        with self.lock:
            for group in speller.suggest(word):
                out.extend(group)
        return out

    def analyze(self, word: str) -> dict:
        speller = self.spellers["toutes"]
        with self.lock:
            valid = speller.isValid(word)
            morph = speller.getMorph(word) if valid else []
            lemmas = speller.getLemma(word) if valid else []
            readable = []
            for m in morph:
                try:
                    readable.append(speller.readableMorph(m))
                except Exception:  # pragma: no cover - dépend du lexique
                    readable.append(m)
        return {"word": word, "valid": valid, "lemmas": sorted(set(lemmas)), "morphologies": readable}

    def synonyms(self, word: str) -> list[dict]:
        with self.lock:
            res = thesaurus.getSyns(word)
        return [{"category": cat, "words": words} for cat, words in res]

    def conjugate(self, verb: str, pronominal: bool, negative: bool, compound: bool,
                  interrogative: bool, feminine: bool) -> dict | None:
        with self.lock:
            if not conj.isVerb(verb):
                return None
            v = conj.Verb(verb)
            table = v.createConjTable(pronominal, negative, compound, interrogative, feminine)
            info = v.sInfo
        return {"verb": verb, "info": info, "table": table}


ENGINE: Engine | None = None


class Handler(BaseHTTPRequestHandler):
    server_version = "grammalecte-service"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: D401
        # Journalise uniquement la méthode, le chemin (sans paramètres) et le statut.
        pass

    def _send(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY:
            return None
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self) -> None:  # noqa: N802
        assert ENGINE is not None
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send(200, {"status": "ok", "version": ENGINE.version})
        elif path == "/info":
            self._send(200, {
                "engine": "grammalecte",
                "version": ENGINE.version,
                "load_seconds": round(ENGINE.load_seconds, 3),
                "variants": list(SPELL_VARIANTS),
            })
        elif path == "/options":
            self._send(200, ENGINE.options())
        else:
            self._send(404, {"error": "introuvable"})

    def do_POST(self) -> None:  # noqa: N802
        assert ENGINE is not None
        path = self.path.split("?", 1)[0]
        data = self._read_json()
        if data is None:
            self._send(HTTPStatus.BAD_REQUEST, {"error": "requête JSON invalide ou trop volumineuse"})
            return
        try:
            if path == "/check":
                text = data.get("text")
                if not isinstance(text, str):
                    raise ValueError("champ « text » manquant")
                res = ENGINE.check(
                    text,
                    data.get("options") if isinstance(data.get("options"), dict) else None,
                    str(data.get("variant", "toutes")),
                    bool(data.get("spell_suggestions", True)),
                )
                self._send(200, res)
            elif path == "/suggest":
                word = str(data.get("word", ""))[:100]
                self._send(200, {"suggestions": ENGINE.suggest(word, str(data.get("variant", "toutes")))})
            elif path == "/analyze":
                word = str(data.get("word", ""))[:100]
                self._send(200, ENGINE.analyze(word))
            elif path == "/synonyms":
                word = str(data.get("word", ""))[:100]
                self._send(200, {"word": word, "groups": ENGINE.synonyms(word)})
            elif path == "/conjugate":
                verb = str(data.get("verb", "")).strip().lower()[:60]
                res = ENGINE.conjugate(
                    verb,
                    bool(data.get("pronominal", False)),
                    bool(data.get("negative", False)),
                    bool(data.get("compound", False)),
                    bool(data.get("interrogative", False)),
                    bool(data.get("feminine", False)),
                )
                if res is None:
                    self._send(404, {"error": "verbe inconnu"})
                else:
                    self._send(200, res)
            else:
                self._send(404, {"error": "introuvable"})
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
        except Exception:  # pragma: no cover
            LOG.exception("erreur interne sur %s", path)
            self._send(500, {"error": "erreur interne"})


def main() -> None:
    global ENGINE
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    host = os.environ.get("GL_HOST", "0.0.0.0")
    port = int(os.environ.get("GL_PORT", "8080"))
    workers = max(1, int(os.environ.get("GL_WORKERS", "2")))

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(128)

    children: list[int] = []
    for _ in range(workers):
        pid = os.fork()
        if pid == 0:
            ENGINE = Engine()
            httpd = ThreadingHTTPServer((host, port), Handler, bind_and_activate=False)
            httpd.socket = sock
            httpd.daemon_threads = True
            LOG.info("processus %s prêt (chargement %.2f s)", os.getpid(), ENGINE.load_seconds)
            try:
                httpd.serve_forever()
            finally:
                os._exit(0)
        children.append(pid)

    def stop(signum, frame):  # noqa: ARG001
        for c in children:
            try:
                os.kill(c, signal.SIGTERM)
            except ProcessLookupError:
                pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOG.info("Grammalecte : %d processus sur %s:%d", workers, host, port)
    # Si un enfant meurt, on arrête tout : le conteneur sera redémarré.
    os.wait()
    stop(None, None)


if __name__ == "__main__":
    main()
