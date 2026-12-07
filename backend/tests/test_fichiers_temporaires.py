"""Fichiers de travail : emplacement, droits et suppression dans tous les cas (suppression
demandée, annulation, échec, expiration, répertoire orphelin, redémarrage)."""

import asyncio
import os
import stat
import time

from fastapi.testclient import TestClient

from correcteur.config import Settings
from correcteur.main import create_app

from .office_fixtures import make_docx


def _client(tmp_path, **kw):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, data_dir=tmp_path / "data",
                 work_dir=tmp_path / "work", **kw)
    s.data_dir.mkdir(exist_ok=True)
    return TestClient(create_app(s))


def _upload(c, name, data):
    j = c.post("/api/v1/documents", files={"files": (name, data)}).json()[0]
    return j, {"X-Document-Token": j["token"]}


def _wait(c, j, h):
    for _ in range(200):
        st = c.get(f"/api/v1/documents/{j['id']}", headers=h).json()
        if st["status"] in ("pret", "erreur", "annule"):
            return st
        time.sleep(0.05)
    raise AssertionError("délai")


def _files(root):
    return [p for p in root.rglob("*")] if root.exists() else []


def test_droits_et_suppression_a_la_demande(tmp_path):
    docx = make_docx(tmp_path / "a.docx").read_bytes()
    with _client(tmp_path) as c:
        j, h = _upload(c, "a.docx", docx)
        assert _wait(c, j, h)["status"] == "pret"
        d = tmp_path / "work" / "jobs" / j["id"]
        assert d.is_dir() and stat.S_IMODE(d.stat().st_mode) == 0o700
        for f in _files(d):
            assert stat.S_IMODE(f.stat().st_mode) & 0o077 == 0, f"{f.name} lisible par d'autres comptes"
        assert c.delete(f"/api/v1/documents/{j['id']}", headers=h).status_code in (200, 204)
        assert not d.exists()
    assert not (tmp_path / "work" / "jobs").exists() or not _files(tmp_path / "work" / "jobs")


def test_echec_et_annulation_suppriment_les_fichiers(tmp_path):
    with _client(tmp_path) as c:
        # Refus dès le dépôt : aucun fichier conservé.
        r = c.post("/api/v1/documents", files={"files": ("faux.docx", b"PK\x03\x04" + b"\x00" * 200)}).json()[0]
        assert r["status"] == "erreur" and not _files(tmp_path / "work" / "jobs")
        # Échec pendant l'analyse (XML du corps invalide) : fichiers supprimés.
        bad = make_docx(tmp_path / "b.docx", "<w:p><w:r><w:t>non fermé</w:r></w:p>").read_bytes()
        j, h = _upload(c, "b.docx", bad)
        assert _wait(c, j, h)["status"] == "erreur"
        assert not (tmp_path / "work" / "jobs" / j["id"]).exists()
        # Annulation pendant le traitement (sous-processus ralenti) : fichiers supprimés immédiatement.
        manager = c.app.state.app.jobs

        async def lent(job, args, timeout=None):
            await asyncio.sleep(30)

        manager.run_sandbox = lent
        docx = make_docx(tmp_path / "a.docx").read_bytes()
        j, h = _upload(c, "a.docx", docx)
        d = tmp_path / "work" / "jobs" / j["id"]
        assert d.exists()
        c.post(f"/api/v1/documents/{j['id']}/cancel", headers=h)
        assert c.get(f"/api/v1/documents/{j['id']}", headers=h).json()["status"] == "annule"
        assert not d.exists()


def test_expiration_orphelins_et_redemarrage(tmp_path):
    docx = make_docx(tmp_path / "a.docx").read_bytes()
    with _client(tmp_path, job_retention_minutes=1) as c:
        j, h = _upload(c, "a.docx", docx)
        _wait(c, j, h)
        manager = c.app.state.app.jobs
        orphelin = tmp_path / "work" / "jobs" / "orphelin"
        orphelin.mkdir()
        (orphelin / "x").write_text("reste")
        asyncio.run(manager.sweep(now=time.time() + 120))
        assert not (tmp_path / "work" / "jobs" / j["id"]).exists() and not orphelin.exists()
        assert c.get(f"/api/v1/documents/{j['id']}", headers=h).status_code == 404
        # Fichiers abandonnés par un arrêt brutal : supprimés au démarrage suivant.
        (tmp_path / "work" / "jobs" / "abandon").mkdir()
    with _client(tmp_path):
        assert not (tmp_path / "work" / "jobs" / "abandon").exists()
    assert os.listdir(tmp_path / "work") in ([], ["jobs"])

