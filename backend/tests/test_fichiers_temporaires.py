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
    assert sorted(os.listdir(tmp_path / "work")) in ([], ["envois"], ["envois", "jobs"], ["jobs"])
    assert not _files(tmp_path / "work" / "envois")



def test_envois_mis_en_attente_sur_le_volume_de_travail(tmp_path):
    """Les fichiers déposés transitent par WORK_DIR/envois (disque), pas par le tmpfs /tmp."""
    import tempfile

    avant = tempfile.gettempdir()
    envois = tmp_path / "work" / "envois"
    envois.mkdir(parents=True)
    (envois / "reste-d-un-arret-brutal").write_bytes(b"x")
    with _client(tmp_path) as c:
        assert tempfile.gettempdir() == str(envois)
        assert stat.S_IMODE(envois.stat().st_mode) == 0o700
        assert not (envois / "reste-d-un-arret-brutal").exists()
        gros = b"x" * (2 * 1024 * 1024)  # au-delà du seuil en mémoire de Starlette (1 Mo)
        r = c.post("/api/v1/documents", files={"files": ("a.txt", gros)})
        assert r.status_code == 201
        assert not [f for f in envois.iterdir() if f.is_file()]  # fichier d'attente supprimé
    assert tempfile.gettempdir() == avant


def test_reanalyse_par_la_file_et_export_unique(tmp_path):
    """Nouvelle analyse : passe par la file des traitements (en attente puis prêt) ; un échec
    interne ne laisse pas le document bloqué en « analyse »."""
    from concurrent.futures import ThreadPoolExecutor

    with _client(tmp_path) as c:
        j, h = _upload(c, "a.txt", b"Il sont parti.")
        assert _wait(c, j, h)["status"] == "pret"
        r = c.post(f"/api/v1/documents/{j['id']}/analyze", headers=h, json={"options": {"profile": "standard"}})
        assert r.status_code == 200 and r.json()["status"] in ("en_attente", "analyse", "pret")
        assert _wait(c, j, h)["status"] == "pret"
        # Exports simultanés du même document : sérialisés, chacun complet.
        corps = {"kind": "texte", "decisions": []}
        with ThreadPoolExecutor(4) as ex:
            codes = list(ex.map(lambda _: c.post(f"/api/v1/documents/{j['id']}/export", headers=h, json=corps).status_code,
                                range(4)))
        assert codes == [200] * 4
        state = c.app.state.app
        job = state.jobs.jobs[j["id"]]
        assert state.jobs.export_lock(job) is state.jobs.export_lock(job)

        async def panne(*a, **k):
            raise RuntimeError("panne simulée")

        state.orchestrator.check = panne
        c.post(f"/api/v1/documents/{j['id']}/analyze", headers=h, json={"options": {}})
        st = _wait(c, j, h)
        assert st["status"] == "erreur" and "panne" not in st.get("error", "")
