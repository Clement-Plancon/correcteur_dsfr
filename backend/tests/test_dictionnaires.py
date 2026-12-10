"""Dictionnaires fournis : structure, absence de doublons, pas de terme masquant un mot courant."""

import json
from pathlib import Path

import pytest

from correcteur.linguistique.lexique import lexique

REP = Path(__file__).resolve().parent.parent / "correcteur" / "data" / "dictionaries"
FICHIERS = sorted(REP.glob("*.json"))


@pytest.mark.parametrize("chemin", FICHIERS, ids=lambda p: p.stem)
def test_structure_et_doublons(chemin):
    d = json.loads(chemin.read_text(encoding="utf-8"))
    assert {"id", "label", "profiles", "source", "license", "entries"} <= set(d)
    termes = [e["term"] for e in d["entries"]]
    assert all(t == t.strip() and t for t in termes)
    assert len(termes) == len(set(termes)), [t for t in termes if termes.count(t) > 1]
    for e in d["entries"]:
        assert e["status"] in ("autorise", "deconseille")
        if e["status"] == "deconseille":
            assert e.get("replacement")


def test_aucun_terme_autorise_ne_masque_une_faute_courante():
    """Un terme autorisé ne doit pas être une graphie fautive d'un mot courant (accent ou majuscule
    près) : « Element » masquerait « Élément » mal écrit en début de phrase."""
    import unicodedata

    def sans_accents(s):
        return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")

    lx = lexique()
    suspects = []
    for f in FICHIERS:
        for e in json.loads(f.read_text(encoding="utf-8"))["entries"]:
            t = e["term"]
            if e["status"] != "autorise" or " " in t or lx.existe(t) or lx.existe(t.lower()):
                continue
            if t[:1].isupper() and t[1:].islower() and len(t) > 3:
                # Mot capitalisé : sa forme accentuée courante existe-t-elle ? (« Element » / « élément »)
                proches = [w for w in (t.lower(), "é" + t[1:].lower(), "e" + t[1:].lower()) if lx.existe(w)]
                if proches or lx.frequence(sans_accents(t)) > 2000:
                    suspects.append(t)
    assert not suspects, suspects
