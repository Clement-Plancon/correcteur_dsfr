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


def _jar(names):
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in names:
            z.writestr(n, b"x")
    return buf.getvalue()


@pytest.mark.parametrize(("noms", "etat"), [(["org/x/fr.dict", "org/x/fr.info"], "joint"),
                                            (["org/x/Code.class"], "manquant")])
def test_archive_de_donnees_jointe_telle_quelle(es, tmp_path, monkeypatch, noms, etat):
    jar = _jar(noms)

    def get(url, essais=6):
        if url.endswith("-0.7.jar"):
            return jar
        if url.endswith("-0.7.jar.sha1"):
            return hashlib.sha1(jar).hexdigest().encode()
        raise _404(url)

    monkeypatch.setattr(es, "_get", get)
    man = es.Manifeste(tmp_path)
    es._maven_source(man, "org.languagetool", "french-pos-dict", "0.7", "LGPL-2.1-or-later")
    (e,) = man.entrees
    assert e["etat"] == etat
    if etat == "joint":
        assert "sans code compilé" in e["note"] and e["fichiers"][0]["sha256"] == hashlib.sha256(jar).hexdigest()
    else:
        assert not (tmp_path / "maven" / "org.languagetool" / "french-pos-dict-0.7.jar").exists()


def test_reprise_sans_requete_et_fichier_verifie(es, tmp_path, monkeypatch):
    """Reprise : l'empreinte déjà obtenue vient du cache, le fichier présent est revérifié sur elle ;
    un fichier altéré est retéléchargé."""
    jar = b"PK sources"
    sha1 = hashlib.sha1(jar).hexdigest()
    appels = []

    def get(url, essais=6):
        appels.append(url)
        return sha1.encode() if url.endswith(".sha1") else jar

    monkeypatch.setattr(es, "_get", get)
    es._CACHE_FICHIER = tmp_path / ".metadonnees.json"
    es._maven_source(es.Manifeste(tmp_path), "org.exemple", "lib", "1.0", "MIT")
    assert len(appels) == 2
    es._ecrire_cache()
    es._CACHE.clear()
    es._CACHE.update(__import__("json").loads(es._CACHE_FICHIER.read_text()))
    appels.clear()
    man = es.Manifeste(tmp_path)
    es._maven_source(man, "org.exemple", "lib", "1.0", "MIT")
    assert appels == [] and man.entrees[0]["etat"] == "joint"
    (tmp_path / "maven" / "org.exemple" / "lib-1.0-sources.jar").write_bytes(b"altere")
    es._maven_source(es.Manifeste(tmp_path), "org.exemple", "lib", "1.0", "MIT")
    assert len(appels) == 1 and not appels[0].endswith(".sha1")  # fichier seul retéléchargé
    assert (tmp_path / "maven" / "org.exemple" / "lib-1.0-sources.jar").read_bytes() == jar
