"""Service de conversion des formats bureautiques historiques (LibreOffice sans interface).

Rôle unique : convertir un document reçu dans le corps de la requête, sans jamais conserver
ni journaliser son contenu :
- DOC, XLS, PPT ou RTF en DOCX, XLSX ou PPTX (analyse des formats historiques) ;
- tout document bureautique en PDF (aperçu fidèle de la mise en page dans l'interface).

  POST /convert?vers=docx|xlsx|pptx|pdf   corps : octets du document  → octets du document converti
  GET  /health

Chaque conversion s'exécute dans un répertoire et un profil LibreOffice temporaires, supprimés
ensuite, avec une durée maximale. Les conversions sont sérialisées (CONV_WORKERS, 1 par défaut)
pour borner la mémoire. Les macros ne sont jamais exécutées (sécurité des macros au plus haut,
aucune liaison externe mise à jour).

Licence : EUPL-1.2 (code du projet). LibreOffice : MPL-2.0.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LOG = logging.getLogger("convertisseur")
MAX_BODY = int(os.environ.get("CONV_MAX_BODY_MB", "60")) * 1024 * 1024
TIMEOUT_S = int(os.environ.get("CONV_TIMEOUT_S", "180"))
SLOTS = threading.BoundedSemaphore(max(1, int(os.environ.get("CONV_WORKERS", "1"))))
SOFFICE = os.environ.get("SOFFICE", "soffice")
TARGETS = {
    "docx": "docx:MS Word 2007 XML",
    "xlsx": "xlsx:Calc MS Excel 2007 XML",
    "pptx": "pptx:Impress MS PowerPoint 2007 XML",
    # Filtre d'export PDF choisi par LibreOffice selon le type du document (Writer, Calc, Impress).
    "pdf": "pdf",
}
# Profil minimal : macros désactivées, pas de mise à jour des liaisons, pas de récupération.
REGISTRY = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema"
           xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel"
 oor:op="fuse"><value>3</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution"
 oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="UseDocumentSystemFileLocking"
 oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Writer/Content/Update"><prop oor:name="Link" oor:op="fuse">
 <value>2</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Content/Update"><prop oor:name="Link" oor:op="fuse">
 <value>2</value></prop></item>
</oor:items>
"""


class ConversionError(Exception):
    pass


def convert(data: bytes, target: str) -> bytes:
    work = Path(tempfile.mkdtemp(prefix="conv-"))
    try:
        profile = work / "profil" / "user"
        profile.mkdir(parents=True)
        (profile / "registrymodifications.xcu").write_text(REGISTRY, encoding="utf-8")
        src = work / "document"
        src.write_bytes(data)
        out = work / "sortie"
        cmd = [SOFFICE, "--headless", "--invisible", "--norestore", "--nolockcheck", "--nodefault",
               "--nologo", f"-env:UserInstallation=file://{work / 'profil'}",
               "--convert-to", TARGETS[target], "--outdir", str(out), str(src)]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(work), "LANG": "C.UTF-8", "TMPDIR": str(work)}
        try:
            res = subprocess.run(cmd, env=env, cwd=work, stdin=subprocess.DEVNULL, capture_output=True,
                                 timeout=TIMEOUT_S, check=False, start_new_session=True)
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("Délai de conversion dépassé.") from exc
        produced = out / f"document.{target}"
        if res.returncode != 0 or not produced.is_file() or produced.stat().st_size == 0:
            raise ConversionError("Le document n’a pas pu être converti (fichier endommagé, protégé par "
                                  "mot de passe ou type inattendu).")
        return produced.read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "convertisseur"
    sys_version = ""

    def log_message(self, fmt: str, *args) -> None:  # journal maîtrisé dans _done
        pass

    def _done(self, status: int, start: float) -> None:
        LOG.info("%s %s %d %dms", self.command, urlsplit(self.path).path, status, (time.monotonic() - start) * 1000)

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, message: str) -> None:
        import json
        self._send(status, json.dumps({"error": message}, ensure_ascii=False).encode(), "application/json")

    def do_GET(self) -> None:  # noqa: N802
        start = time.monotonic()
        if urlsplit(self.path).path == "/health":
            self._send(200, b'{"status":"ok"}', "application/json")
            self._done(200, start)
        else:
            self._error(404, "Introuvable.")
            self._done(404, start)

    def do_POST(self) -> None:  # noqa: N802
        start = time.monotonic()
        url = urlsplit(self.path)
        target = parse_qs(url.query).get("vers", [""])[0]
        status = 200
        try:
            if url.path != "/convert" or target not in TARGETS:
                status = 404
                return self._error(404, "Conversion inconnue.")
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                status = 413
                return self._error(413, "Taille de document refusée.")
            data = self.rfile.read(length)
            if not SLOTS.acquire(timeout=TIMEOUT_S):
                status = 503
                return self._error(503, "Service de conversion occupé.")
            try:
                result = convert(data, target)
            finally:
                SLOTS.release()
            self._send(200, result, "application/octet-stream")
        except ConversionError as exc:
            status = 422
            self._error(422, str(exc))
        except Exception:  # noqa: BLE001
            status = 500
            LOG.exception("erreur interne")  # la pile ne contient pas le document
            self._error(500, "Erreur interne de conversion.")
        finally:
            self._done(status, start)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    host = os.environ.get("CONV_HOST", "0.0.0.0")
    port = int(os.environ.get("CONV_PORT", "8090"))
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    LOG.info("convertisseur prêt sur %s:%d", host, port)
    srv.serve_forever()


if __name__ == "__main__":
    main()
