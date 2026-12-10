"""Retrait ciblé du cache de construction (scripts/cache-construction.py) : sélection, sans Docker."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "cache-construction.py"


@pytest.fixture
def cc():
    spec = importlib.util.spec_from_file_location("cache_construction", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def entree(ident, description, parents=(), recuperable="true", taille="1MB"):
    return {"ID": ident, "Description": description, "parents": list(parents),
            "Reclaimable": recuperable, "Size": taille}


def test_instructions_du_projet_lues_dans_l_historique(cc):
    instructions = cc.instructions_du_projet()
    assert any("/opt/languagetool" in i for i in instructions)
    # Instructions génériques écartées : elles pourraient venir d'un autre projet.
    assert "COPY . ." not in instructions
    assert all(len(i) >= cc.LONGUEUR_SPECIFIQUE or any(m in i.lower() for m in cc.MARQUEURS)
               for i in instructions)


def test_selection_ne_retient_que_le_projet_et_ses_descendants(cc):
    instructions = {"apt-get update && apt-get install -y correcteur-paquets"}
    entrees = [
        entree("base", "pulled from mirror.gcr.io/library/debian:trixie-slim"),
        entree("projet", "mount / from exec /bin/sh -c apt-get update && apt-get install -y correcteur-paquets",
               parents=["base"]),
        entree("enfant", "[api 5/7] COPY . .", parents=["projet"]),
        entree("autre", "mount / from exec /bin/sh -c npm ci", parents=["base"]),
        entree("contexte", "local source for context"),
    ]
    ordre = [e["ID"] for e in cc.selection(entrees, instructions)]
    assert set(ordre) == {"projet", "enfant"}
    assert ordre.index("enfant") < ordre.index("projet")  # des feuilles vers les racines


def test_entree_portant_une_couche_conservee_n_est_pas_retiree(cc):
    instructions = {"apt-get update && apt-get install -y correcteur-paquets"}
    entrees = [
        entree("projet", "mount / from exec /bin/sh -c apt-get update && apt-get install -y correcteur-paquets"),
        entree("utilisee", "[api 5/7] COPY . .", parents=["projet"], recuperable="false"),
    ]
    assert cc.selection(entrees, instructions) == []
