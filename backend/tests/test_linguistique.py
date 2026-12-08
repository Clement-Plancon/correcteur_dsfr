"""Moteur linguistique propre (ADR 0018) : lexique, tokenisation, étiquetage, règles, mots inconnus.

Chaque règle est testée sur au moins une phrase fautive (détection et proposition attendues) et
sur sa version correcte ou un contexte piège (aucun signalement : abstention).
"""

import pytest

from correcteur.linguistique import moteur
from correcteur.linguistique.etiqueteur import etiqueteur
from correcteur.linguistique.inconnus import derive_valide, faute_vraisemblable, suggestions_lexique
from correcteur.linguistique.lexique import analyser_tags, lexique
from correcteur.linguistique.tokenisation import jetons, phrases
from correcteur.models import Agreement, Kind, Source
from correcteur.orchestrator.categories import GRAMMALECTE_TYPES
from correcteur.orchestrator.merge import Candidate
from correcteur.orchestrator.policy import apply_policy


def sig(texte: str) -> list[tuple[str, list[str], str]]:
    return [(texte[s.debut:s.fin], s.propositions, s.regle) for s in moteur.signalements(texte)]


# --- Ressources -----------------------------------------------------------------------------
def test_lexique_formes_et_flexions():
    lx = lexique()
    assert lx.existe("maison") and not lx.existe("mainenant")
    assert lx.frequence("maison") > lx.frequence("maisonnette")
    assert lx.flechir("cheval", "NOM", nombre="p") == ["chevaux"]
    # Une étiquette multi-personnes donne une analyse par personne.
    assert {(a.personne, a.mode) for a in lx.analyser("peux")} == {("1s", "ipre"), ("2s", "ipre")}


def test_analyse_des_etiquettes_auxiliaire():
    (a,) = [x for x in analyser_tags("tomber", "v1_it___e_ ppas adj mas sg") if x.cat == "VER"]
    assert (a.mode, a.personne, a.aux, a.genre, a.nombre) == ("ppas", "", "e", "m", "s")


def test_tokenisation_elisions_traits_insecables():
    t = "Aujourd'hui, l'arbre donne-t-il quelqu'un peut-être ?"
    assert [j.texte for j in jetons(t)] == [
        "Aujourd'hui", ",", "l'", "arbre", "donne", "-t-il", "quelqu'un", "peut-être", "?"]
    js = jetons("Le chat.", decalage=10)
    assert (js[1].debut, js[1].fin) == (13, 17)
    assert len(phrases("Il pleut. Elle sort ! Fin")) == 3


def test_etiqueteur():
    assert etiqueteur().etiqueter(["Le", "chat", "mange", "la", "souris", "."]) == [
        "DET", "NOUN", "VERB", "DET", "NOUN", "PUNCT"]


# --- Règles : détections ----------------------------------------------------------------------
@pytest.mark.parametrize(("texte", "mot", "proposition", "regle"), [
    ("Les chat dorment.", "chat", "chats", "G1_DET_NOM"),
    ("Les enfant du village chantent.", "enfant", "enfants", "G1_DET_NOM"),
    ("Une maison blanches.", "blanches", "blanche", "G2_ADJ"),
    ("Nous mange une pomme.", "mange", "mangeons", "G3_SUJET_VERBE"),
    ("Tu peut venir.", "peut", "peux", "G3_SUJET_VERBE"),
    ("Il partirent tôt.", "Il partirent", "Ils partirent", "G3_SUJET_VERBE"),
    ("Il a mangez une pomme.", "mangez", "mangé", "G4_AUX_PARTICIPE"),
    ("Elle doit mangé.", "mangé", "manger", "G5_INFINITIF"),
    ("Ils son partis.", "son", "sont", "G6_HOMOPHONES"),
    ("Il à raison.", "à", "a", "G6_HOMOPHONES"),
    ("Il y a peut de monde.", "peut", "peu", "G6_HOMOPHONES"),
    ("Quand à moi, je reste.", "Quand", "Quant", "G6_HOMOPHONES"),
    ("Tout les enfants jouent.", "Tout", "Tous", "G6_HOMOPHONES"),
    ("Un grand nombre de personne attend.", "personne", "personnes", "G7_QUANTITE"),
    ("Pour manges, il faut cuisiner.", "manges", "manger", "G10_INFINITIF"),
    ("Il est rouge, voir écarlate.", "voir", "voire", "G12_HOMOPHONES"),
])
def test_regle_detecte(texte, mot, proposition, regle):
    trouves = sig(texte)
    assert any(m == mot and proposition in p and r == regle for m, p, r in trouves), trouves


# --- Règles : abstention (phrases correctes ou contextes pièges) -------------------------------
@pytest.mark.parametrize("texte", [
    "Les chats dorment.",
    "Une maison blanche.",
    "Nous mangeons une pomme.",
    "Le directeur nous parle.",  # « nous » complément
    "Il a mangé une pomme.",
    "Elle doit manger.",
    "Ils sont partis.",
    "Il a raison.",
    "Tu peux venir.",
    "Il y a peu de monde.",
    "Il peut de nouveau venir.",
    "Il n'y a personne.",
    "Quant à moi, je reste.",
    "Tous les enfants jouent.",
    "Un grand nombre de personnes attend.",
    "Le groupe d'édition publie.",  # nom collectif non quantitatif
    "Le chat et le chien dorment.",  # sujets coordonnés
    "Les enfants du village chantent.",
    "Pour manger, il faut cuisiner.",
    "Il est rouge, voire écarlate.",
    "Va voir ci-dessous.",
    "Le livre est lu par les élèves.",
])
def test_regle_s_abstient(texte):
    assert sig(texte) == []


def test_desactivation_et_positions():
    t = "Bonjour. Les chat dorment."
    (s,) = moteur.signalements(t)
    assert t[s.debut:s.fin] == "chat"
    assert moteur.signalements(t, regles_desactivees={"G1_DET_NOM"}) == []
    (c,) = moteur.scan(t)
    assert c.sources[0].engine == "propre" and c.replacements == ["chats"]


# --- Mots inconnus (politique P7) ----------------------------------------------------------
def test_inconnus_derivation_et_suggestions():
    assert derive_valide("anticonstitutionnel")
    assert not derive_valide("xqzt")
    assert suggestions_lexique("toujour") == ("toujours",)
    assert suggestions_lexique("mainenant") == ("maintenant",)
    assert faute_vraisemblable("mainenant", ["maintenant"])
    assert not faute_vraisemblable("mainenant", [])


def _cand(texte: str, mot: str, props: list[str]) -> Candidate:
    s = texte.index(mot)
    return Candidate(s, s + len(mot), mot, props, GRAMMALECTE_TYPES["spell"], "",
                     [Source(engine=e, rule_id="R") for e in ("languagetool", "grammalecte")], "R",
                     Agreement.UNANIME)


def test_p7_faute_probable_reste_erreur_mot_rare_devient_suggestion():
    t = "Il viendra mainenant avec son hyperconnectivité."
    moteurs = {"languagetool", "grammalecte"}
    (faute,) = apply_policy(t, [_cand(t, "mainenant", ["mainte nant"])], moteurs)
    assert faute.cls.kind == Kind.ERREUR and faute.replacements[0] == "maintenant"
    (rare,) = apply_policy(t, [_cand(t, "hyperconnectivité", ["hyper connectivité"])], moteurs)
    assert rare.cls.kind == Kind.SUGGESTION and rare.cls.subcategory == "Formation régulière (à vérifier)"
