"""Politique de réduction des faux positifs (stratégie « optimisée »)."""

from correcteur.models import Agreement, Category, Kind, Source
from correcteur.orchestrator.categories import GRAMMALECTE_TYPES, Classification, _cls
from correcteur.orchestrator.merge import Candidate
from correcteur.orchestrator.policy import apply_policy, near_certain_variant

BOTH = {"languagetool", "grammalecte"}


def cand(text: str, word: str, repl: list[str], engines=("languagetool", "grammalecte"),
         cls: Classification | None = None, rule: str = "R") -> Candidate:
    s = text.index(word)
    return Candidate(s, s + len(word), word, repl, cls or GRAMMALECTE_TYPES["spell"], "",
                     [Source(engine=e, rule_id=rule) for e in engines], rule,
                     Agreement.UNANIME if len(engines) > 1 else Agreement.UNIQUE)


def kind_of(text: str, c: Candidate) -> Kind:
    return apply_policy(text, [c], BOTH)[0].cls.kind


def test_variante_quasi_certaine():
    assert near_certain_variant("Ecosse", "Écosse")
    assert near_certain_variant("Austrarlie", "Australie")
    assert near_certain_variant("Bostwana", "Botswana")
    assert not near_certain_variant("Fernández", "Fernandez")  # accent seul
    assert not near_certain_variant("Student", "Studente")  # finale
    assert not near_certain_variant("Asgards", "Asgard")  # pluriel
    assert not near_certain_variant("Delphi", "Delhi")  # mot court


def test_nom_propre_inconnu_devient_suggestion_sauf_variante_certaine():
    t = "Il vit près de Moubarak et visite la Austrarlie."
    assert kind_of(t, cand(t, "Moubarak", ["Mombasa"])) == Kind.SUGGESTION
    assert kind_of(t, cand(t, "Austrarlie", ["Australie"])) == Kind.ERREUR


def test_debut_de_phrase_propositions_lointaines():
    t = "Powernext est une bourse. Néamoins elle existe."
    assert kind_of(t, cand(t, "Powernext", ["Paumèrent", "Pausèrent"])) == Kind.SUGGESTION
    assert kind_of(t, cand(t, "Néamoins", ["Néanmoins"])) == Kind.ERREUR


def test_mot_minuscule_signale_par_grammalecte_seul():
    t = "Le Museum of free Derry ouvre."
    assert kind_of(t, cand(t, "of", ["off"], engines=("grammalecte",))) == Kind.SUGGESTION
    t2 = "Il est parti sans payr."
    assert kind_of(t2, cand(t2, "payr", ["payer"])) == Kind.ERREUR


def test_recommandations_typographiques_facultatives():
    typo = _cls(Category.TYPOGRAPHIE, "Signes typographiques")
    t = "Au XIXe siècle, il part car il pleut."
    assert kind_of(t, cand(t, "XIXe", ["XIXᵉ"], cls=typo)) == Kind.SUGGESTION
    t2 = "Le 2ème jour."
    assert kind_of(t2, cand(t2, "2ème", ["2ᵉ"], cls=typo)) == Kind.ERREUR  # abréviation fautive
    t3 = "Il part car il pleut."
    assert kind_of(t3, cand(t3, " car", [", car"], engines=("languagetool",), cls=typo,
                            rule="PLACE_DE_LA_VIRGULE")) == Kind.SUGGESTION


def test_participe_invariable_des_pronominaux():
    accord = _cls(Category.CONJUGAISON, "Participes passés")
    t = "Elles se sont parlé hier."
    assert apply_policy(t, [cand(t, "parlé", ["parlées"], engines=("languagetool",), cls=accord)], BOTH) == []
    t2 = "Elles ont parlé hier."
    assert len(apply_policy(t2, [cand(t2, "parlé", ["parlées"], engines=("languagetool",), cls=accord)], BOTH)) == 1
