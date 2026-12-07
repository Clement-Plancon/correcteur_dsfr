"""Lexique facultatif (Wiktionnaire) : construction, consultation, absence."""

import gzip
import importlib.util
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from correcteur.config import Settings
from correcteur.main import create_app

ROOT = Path(__file__).resolve().parents[2]
ARTICLES = [
    {"word": "rapide", "lang_code": "fr", "pos": "adj", "pos_title": "Adjectif",
     "senses": [{"glosses": ["Qui se meut avec vitesse."]},
                {"glosses": ["Qui agit vite."], "raw_tags": ["Figuré"]}],
     "antonyms": [{"word": "lent"}, {"word": "rapide"}]},
    {"word": "rapides", "lang_code": "fr", "pos": "adj", "pos_title": "Adjectif",
     "senses": [{"glosses": ["Pluriel de rapide."], "form_of": [{"word": "rapide"}]}]},
    {"word": "rapid", "lang_code": "en", "pos": "adj", "senses": [{"glosses": ["Fast."]}]},
    {"word": "Paris", "lang_code": "fr", "pos": "name", "pos_title": "Nom propre",
     "senses": [{"glosses": ["Capitale de la France."]}]},
    {"word": "paris", "lang_code": "fr", "pos": "noun", "pos_title": "Nom commun",
     "senses": [{"glosses": ["Pluriel de pari."], "form_of": [{"word": "pari"}]}]},
]


def _build(tmp_path: Path) -> Path:
    src = tmp_path / "raw.jsonl.gz"
    with gzip.open(src, "wt", encoding="utf-8") as f:
        for a in ARTICLES:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
        f.write("{ligne invalide\n")
    spec = importlib.util.spec_from_file_location("construire_lexique", ROOT / "scripts" / "construire-lexique.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "lexique-fr.sqlite"
    sys.argv = ["construire-lexique.py", str(src), str(out)]
    mod.main()
    return out


def _client(tmp_path: Path, lexique: Path) -> TestClient:
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, data_dir=tmp_path / "data",
                 work_dir=tmp_path / "work", lexique_path=lexique)
    s.data_dir.mkdir(parents=True)
    return TestClient(create_app(s))


def test_definitions_et_antonymes(tmp_path):
    lex = _build(tmp_path)
    with _client(tmp_path, lex) as c:
        assert c.get("/api/v1/config").json()["features"]["lexique"] is True
        r = c.post("/api/v1/tools/definitions", json={"word": "Rapide"}).json()
        assert r["entrees"] == [{"mot": "rapide", "nature": "Adjectif", "sens": [
            {"definition": "Qui se meut avec vitesse.", "domaines": []},
            {"definition": "Qui agit vite.", "domaines": ["Figuré"]}]}]
        assert r["source"]["licence"] == "CC BY-SA 4.0"
        # Forme fléchie : renvoi au lemme.
        r = c.post("/api/v1/tools/definitions", json={"word": "rapides"}).json()
        assert r["lemmes"] == ["rapide"] and [e["mot"] for e in r["entrees"]] == ["rapides", "rapide"]
        a = c.post("/api/v1/tools/antonyms", json={"word": "rapide"}).json()
        assert a["groupes"] == [{"mot": "rapide", "nature": "Adjectif", "antonymes": ["lent"]}]
        # Graphie exacte d'abord ; mots d'autres langues exclus.
        r = c.post("/api/v1/tools/definitions", json={"word": "Paris"}).json()
        assert [e["mot"] for e in r["entrees"]][:2] == ["Paris", "paris"]
        assert c.post("/api/v1/tools/definitions", json={"word": "rapid"}).json()["entrees"] == []
        assert c.post("/api/v1/tools/definitions", json={"word": ""}).status_code == 400


def test_lexique_absent(tmp_path):
    with _client(tmp_path, tmp_path / "absent.sqlite") as c:
        assert c.get("/api/v1/config").json()["features"]["lexique"] is False
        r = c.post("/api/v1/tools/definitions", json={"word": "rapide"})
        assert r.status_code == 404 and "pas installés" in r.json()["detail"]
