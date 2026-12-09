"""Paquet des sources correspondantes (scripts/export-sources.py) : sans réseau, téléchargements simulés."""

import hashlib
import importlib.util
import io
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export-sources.py"


@pytest.fixture
def es(monkeypatch):
    spec = importlib.util.spec_from_file_location("export_sources", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return mod


def _404(url):
    return urllib.error.HTTPError(url, 404, "Not Found", None, io.BytesIO())


def test_source_amont_quand_maven_ne_publie_pas_de_sources(es, tmp_path, monkeypatch):
    archive = b"archive de l'etiquette v6.6"

    def get(url, essais=6):
        if "github.com/languagetool-org" in url:
            return archive
        raise _404(url)

    monkeypatch.setattr(es, "_get", get)
    man = es.Manifeste(tmp_path)
    es._maven_source(man, "org.languagetool", "languagetool-standalone", "6.6", "LGPL-2.1-or-later")
    (e,) = man.entrees
    assert e["etat"] == "joint" and "archive amont" in e["note"]
    assert e["fichiers"][0]["sha256"] == hashlib.sha256(archive).hexdigest()
    assert man.manquants() == []


def test_artefact_vide_et_source_introuvable(es, tmp_path, monkeypatch):
    monkeypatch.setattr(es, "_get", lambda url, essais=6: (_ for _ in ()).throw(_404(url)))
    man = es.Manifeste(tmp_path)
    es._maven_source(man, "com.google.guava", "listenablefuture", "9999.0-empty-to-avoid-conflict-with-guava", "")
    es._maven_source(man, "org.languagetool", "french-pos-dict", "0.7", "")
    assert [e["etat"] for e in man.entrees] == ["sans objet", "manquant"]
    assert len(man.manquants()) == 1  # une source introuvable reste bloquante en mode strict


def test_limitation_de_debit_reessayee(es, monkeypatch):
    appels = []

    class Reponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout):
        appels.append(req.full_url)
        if len(appels) < 3:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "1"}, io.BytesIO())
        return Reponse(b"ok")

    monkeypatch.setattr(es.urllib.request, "urlopen", urlopen)
    assert es._get("https://repo1.maven.org/x") == b"ok" and len(appels) == 3
