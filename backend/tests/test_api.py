"""API : correction de texte (moteurs simulés), confidentialité (journaux, base, erreurs),
administration, dictionnaires d'instance et personnels, en-têtes de sécurité."""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from correcteur.config import Settings
from correcteur.main import create_app
from correcteur.orchestrator.orchestrator import Orchestrator

from .conftest import FakeEngine, rm

SECRET = "Projet-Confidentiel-Zebulon"  # secret-factice (test)
TOKEN = "jeton-de-test-0123456789"  # secret-factice (test)


def _lt(text):
    out = []
    if "enfant jouent" in text:
        out.append(rm("languagetool", text, "enfant", ["enfants"], rule="ACCORD_NOMBRE", cat="GRAMMAR",
                      typ="grammar"))
    if "erreurr" in text:
        out.append(rm("languagetool", text, "erreurr", ["erreur"], rule="MORFOLOGIK_RULE_FR",
                      cat="TYPOS", typ="misspelling"))
    return out


def _gl(text):
    if "erreurr" in text:
        return [rm("grammalecte", text, "erreurr", ["erreur"], rule="spelling", cat="spell", typ="misspelling")]
    return []


@pytest.fixture
def client(tmp_path):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, admin_token=TOKEN,
                 data_dir=tmp_path / "data", work_dir=tmp_path / "work", max_text_chars=2000)
    s.data_dir.mkdir()
    with TestClient(create_app(s)) as c:
        c.app.state.app.orchestrator = Orchestrator([FakeEngine("languagetool", _lt), FakeEngine("grammalecte", _gl)])
        c.data_dir = s.data_dir
        yield c


ADMIN = {"Authorization": f"Bearer {TOKEN}"}


def test_correction_fusion_et_positions_utf16(client):
    text = "😀 Les enfant jouent. Une erreurr."
    r = client.post("/api/v1/check", json={"text": text})
    assert r.status_code == 200
    data = r.json()
    by = {s["original"]: s for s in data["suggestions"]}
    assert set(by) == {"enfant", "erreurr"}
    s = by["enfant"]
    assert text[s["start"]:s["end"]] == "enfant"
    assert (s["start_utf16"], s["end_utf16"]) == (s["start"] + 1, s["end"] + 1)  # 😀 = 2 unités UTF-16
    assert len(by["erreurr"]["sources"]) == 2  # signalé par les deux moteurs, fusionné
    assert data["degraded"] is False and data["text_length"] == len(text)


def test_mode_degrade(client):
    client.app.state.app.orchestrator = Orchestrator([FakeEngine("languagetool", _lt),
                                                      FakeEngine("grammalecte", fail=True)])
    data = client.post("/api/v1/check", json={"text": "Une erreurr."}).json()
    assert data["degraded"] is True
    assert [s["original"] for s in data["suggestions"]] == ["erreurr"]


def test_limites_et_validation_sans_echo(client):
    assert client.post("/api/v1/check", json={"text": "a" * 2001}).status_code == 413
    r = client.post("/api/v1/check", json={"text": SECRET, "options": {"spelling_variant": SECRET}})
    assert r.status_code == 422 and SECRET not in r.text


def test_aucun_texte_dans_les_journaux_ni_la_base(client, caplog):
    caplog.set_level(logging.DEBUG)
    client.post("/api/v1/check", json={"text": f"{SECRET} : les enfant jouent."})
    client.post("/api/v1/documents", files={"files": (f"{SECRET}.txt", f"{SECRET} erreurr".encode())})
    assert all(SECRET not in rec.getMessage() for rec in caplog.records)
    for f in Path(client.data_dir).rglob("*"):
        if f.is_file():
            assert SECRET.encode() not in f.read_bytes(), f


def test_en_tetes_de_securite(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"].startswith("default-src 'none'")
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/docs").status_code == 404  # pas d'interface servie depuis un CDN


def test_administration_protegee(client):
    assert client.get("/api/v1/admin/status").status_code == 401
    assert client.get("/api/v1/admin/status", headers={"Authorization": "Bearer faux"}).status_code == 401
    st = client.get("/api/v1/admin/status", headers=ADMIN).json()
    assert set(st["engines"]) == {"languagetool", "grammalecte"}
    assert client.put("/api/v1/admin/engines/grammalecte", json={"enabled": False}, headers=ADMIN).status_code == 200
    r = client.put("/api/v1/admin/engines/languagetool", json={"enabled": False}, headers=ADMIN)
    assert r.status_code == 400  # au moins un moteur actif
    data = client.post("/api/v1/check", json={"text": "Une erreurr."}).json()
    assert [e["name"] for e in data["engines"] if e.get("used", True)] == ["languagetool"] or \
        all(src["engine"] == "languagetool" for s in data["suggestions"] for src in s["sources"])


def test_administration_desactivee_sans_jeton(tmp_path):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, admin_token="",
                 data_dir=tmp_path / "d", work_dir=tmp_path / "w")
    s.data_dir.mkdir()
    with TestClient(create_app(s)) as c:
        assert c.get("/api/v1/admin/status", headers=ADMIN).status_code == 403
        assert c.get("/api/v1/config").json()["features"]["admin"] is False


def test_dictionnaires_d_instance(client):
    body = {"id": "ministere", "label": "Vocabulaire du ministère", "profiles": ["standard"]}
    assert client.post("/api/v1/admin/dictionaries", json=body).status_code == 401
    assert client.post("/api/v1/admin/dictionaries", json=body, headers=ADMIN).status_code == 201
    entries = [{"term": "erreurr", "status": "autorise"},
               {"term": "courriel", "status": "deconseille", "replacement": "message électronique"}]
    assert client.post("/api/v1/admin/dictionaries/ministere/entries", json=entries,
                       headers=ADMIN).json() == {"added": 2}
    data = client.post("/api/v1/check", json={"text": "Une erreurr dans un courriel."}).json()
    originals = [s["original"] for s in data["suggestions"]]
    assert "erreurr" not in originals  # terme autorisé
    term = next(s for s in data["suggestions"] if s["original"] == "courriel")
    assert term["replacements"] == ["message électronique"]
    csv_export = client.get("/api/v1/dictionaries/ministere/export?fmt=csv").text
    assert "courriel,deconseille,message électronique" in csv_export
    # Import invalide : message générique, sans le contenu du fichier.
    r = client.post("/api/v1/admin/dictionaries/ministere/import", headers=ADMIN,
                    files={"file": ("x.json", f'[{{"term": "{SECRET}", "status": "{SECRET}"}}]'.encode())})
    assert r.status_code == 400 and SECRET not in r.text


def test_dictionnaire_personnel(client):
    data = client.post("/api/v1/check", json={
        "text": "Une erreurr.", "options": {"personal_dictionary": [{"term": "erreurr"}]}}).json()
    assert data["suggestions"] == []
    parsed = client.post("/api/v1/dictionaries/parse",
                         files={"file": ("perso.txt", b"# commentaire\nZebulon\nerreurr\n")}).json()
    assert [e["term"] for e in parsed] == ["Zebulon", "erreurr"]


def test_document_chiffre_refuse_par_l_api(client, tmp_path):
    from msoffcrypto.format.ooxml import OOXMLFile

    from .office_fixtures import make_docx

    src = make_docx(tmp_path / "a.docx")
    enc = tmp_path / "chiffre.docx"
    with src.open("rb") as f, enc.open("wb") as out:
        OOXMLFile(f).encrypt("x", out)
    r = client.post("/api/v1/documents", files={"files": ("chiffre.docx", enc.read_bytes())}).json()[0]
    assert r["status"] == "erreur" and "mot de passe" in r["error"]
