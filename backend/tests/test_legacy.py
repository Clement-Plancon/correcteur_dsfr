"""Anciens formats Office : identification, conversion par le service dédié (simulé), parcours API."""

import time
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from correcteur.config import Settings
from correcteur.documents.base import DocumentError
from correcteur.documents.convert import convert
from correcteur.documents.detect import ole_kind, sniff
from correcteur.main import create_app

from .office_fixtures import make_docx

FIX = Path(__file__).parent / "fixtures"
CONV = "http://convertisseur.test"


def test_identification_ole():
    assert sniff(FIX / "exemple.doc", "x.bin") == "doc"
    assert sniff(FIX / "exemple.xls", "x.bin") == "xls"


def test_ole_endommage_ou_chiffre(tmp_path):
    bad = tmp_path / "x.doc"
    bad.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    with pytest.raises(DocumentError):
        ole_kind(bad)


@respx.mock
async def test_client_conversion(tmp_path):
    src, dest = FIX / "exemple.doc", tmp_path / "out.docx"
    respx.post(f"{CONV}/convert").mock(return_value=httpx.Response(200, content=b"PK..."))
    await convert(CONV, src, dest, "docx", 5)
    assert dest.read_bytes() == b"PK..."
    respx.post(f"{CONV}/convert").mock(return_value=httpx.Response(422, json={"error": "x"}))
    with pytest.raises(DocumentError, match="converti"):
        await convert(CONV, src, dest, "docx", 5)
    respx.post(f"{CONV}/convert").mock(side_effect=httpx.ConnectError("refus"))
    with pytest.raises(DocumentError, match="indisponible"):
        await convert(CONV, src, dest, "docx", 5)


def _client(tmp_path, enabled):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, converter_enabled=enabled,
                 converter_url=CONV, data_dir=tmp_path / "data", work_dir=tmp_path / "work")
    s.data_dir.mkdir()
    return TestClient(create_app(s))


def test_ancien_format_refuse_sans_convertisseur(tmp_path):
    with _client(tmp_path, False) as c:
        r = c.post("/api/v1/documents", files={"files": ("a.doc", (FIX / "exemple.doc").read_bytes())})
        assert r.json()[0]["status"] == "erreur" and "conversion" in r.json()[0]["error"]
        assert not any(f["id"] == "doc" for f in c.get("/api/v1/config").json()["formats"])


def test_parcours_doc_converti(tmp_path):
    docx = make_docx(tmp_path / "conv.docx").read_bytes()
    with respx.mock(assert_all_called=False) as mock, _client(tmp_path, True) as c:
        mock.route(host="testserver").pass_through()
        route = mock.post(f"{CONV}/convert").mock(return_value=httpx.Response(200, content=docx))
        assert any(f["id"] == "doc" for f in c.get("/api/v1/config").json()["formats"])
        up = c.post("/api/v1/documents", files={"files": ("Note de service.doc", (FIX / "exemple.doc").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        for _ in range(100):
            st = c.get(f"/api/v1/documents/{job['id']}", headers=h).json()
            if st["status"] in ("pret", "erreur"):
                break
            time.sleep(0.1)
        assert st["status"] == "pret", st.get("error")
        assert route.called and route.calls[0].request.url.params["vers"] == "docx"
        assert st["format"] == "docx" and st["source_format"] == "doc"
        assert st["warnings"][0]["code"] == "conversion"
        exp = c.post(f"/api/v1/documents/{job['id']}/export", headers=h, json={"kind": "document", "decisions": []})
        assert exp.json()["name"] == "Note de service (corrigé).docx"


def _ready(c, job, h):
    for _ in range(100):
        st = c.get(f"/api/v1/documents/{job['id']}", headers=h).json()
        if st["status"] in ("pret", "erreur"):
            return st
        time.sleep(0.1)
    return st


def test_apercu_rendu_par_libreoffice(tmp_path):
    """DOCX : rendu PDF demandé au convertisseur (simulé par un PDF réel), zones calculées dans le
    sous-processus, fichier servi avec une politique de sécurité « sandbox »."""
    pdf = (FIX / "exemple.pdf").read_bytes()
    with respx.mock(assert_all_called=False) as mock, _client(tmp_path, True) as c:
        mock.route(host="testserver").pass_through()
        route = mock.post(f"{CONV}/convert").mock(return_value=httpx.Response(200, content=pdf))
        up = c.post("/api/v1/documents", files={"files": ("a.docx", make_docx(tmp_path / "a.docx").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        st = _ready(c, job, h)
        assert st["status"] == "pret" and st["meta"]["apercu"] == "rendu"
        z = c.get(f"/api/v1/documents/{job['id']}/apercu/zones", headers=h)
        assert z.status_code == 200 and set(z.json()) >= {"zones", "found", "total", "pages"}
        assert route.calls[0].request.url.params["vers"] == "pdf"
        r = c.get(f"/api/v1/documents/{job['id']}/apercu.pdf", headers=h)
        assert r.status_code == 200 and r.content == pdf and r.headers["content-security-policy"] == "sandbox"
        c.get(f"/api/v1/documents/{job['id']}/apercu/zones", headers=h)
        assert len(route.calls) == 1  # rendu conservé
        # Aperçu du corrigé : exige l'export du fichier corrigé.
        assert c.get(f"/api/v1/documents/{job['id']}/apercu.pdf?version=corrige", headers=h).status_code == 422
        c.post(f"/api/v1/documents/{job['id']}/export", headers=h, json={"kind": "document", "decisions": []})
        assert c.get(f"/api/v1/documents/{job['id']}/apercu.pdf?version=corrige", headers=h).status_code == 200
        assert len(route.calls) == 2
        assert c.get(f"/api/v1/documents/{job['id']}/apercu.pdf?version=x", headers=h).status_code == 400
        assert c.get(f"/api/v1/documents/{job['id']}/apercu.pdf").status_code in (403, 404)


def test_apercu_indisponible_sans_convertisseur(tmp_path):
    with _client(tmp_path, False) as c:
        up = c.post("/api/v1/documents", files={"files": ("a.docx", make_docx(tmp_path / "a.docx").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        st = _ready(c, job, h)
        assert st["meta"]["apercu"] is None
        assert c.get(f"/api/v1/documents/{job['id']}/apercu/zones", headers=h).status_code == 422


def test_apercu_pdf_natif(tmp_path):
    with _client(tmp_path, False) as c:
        up = c.post("/api/v1/documents", files={"files": ("a.pdf", (FIX / "exemple.pdf").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        assert _ready(c, job, h)["meta"]["apercu"] == "pdf"
        z = c.get(f"/api/v1/documents/{job['id']}/apercu/zones", headers=h).json()
        assert z["found"] == z["total"] == 6
        assert c.get(f"/api/v1/documents/{job['id']}/apercu.pdf", headers=h).content == (FIX / "exemple.pdf").read_bytes()
