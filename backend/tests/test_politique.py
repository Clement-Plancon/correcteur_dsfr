"""Politique de réduction des faux positifs (stratégie « optimisée »)."""

from correcteur.models import Agreement, Category, Kind, Source
from correcteur.orchestrator.categories import GRAMMALECTE_TYPES, Classification, _cls
from correcteur.orchestrator.merge import Candidate
from correcteur.orchestrator.policy import apply_policy, contexte_nom_propre, near_certain_variant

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


def test_p8_indices_de_contexte_des_mots_inconnus():
    # Variante à une lettre (P1b) mais nom propre établi par le contexte.
    t = "Bernard de Menthon est né en 923 au château de Menthon."
    assert kind_of(t, cand(t, "Menthon", ["Menton"])) == Kind.SUGGESTION
    t = "Baker consacre son temps libre à sa collection."
    assert kind_of(t, cand(t, "Baker", ["Baser"])) == Kind.SUGGESTION  # sujet sans déterminant
    t = "Comission du budget : réunion lundi."
    assert not contexte_nom_propre(t, cand(t, "Comission", ["Commission"]))  # aucun indice
    t = "Le berger allemand est un chien modéle."
    assert not contexte_nom_propre(t, cand(t, "modéle", ["modèle"]))  # adjectif, pas une langue
    t = "La capitale (du latin caput, capitis, tête) est une ville."
    assert contexte_nom_propre(t, cand(t, "capitis", ["capités"]))
    t = "Les harmonies des Rolling Stones."
    assert contexte_nom_propre(t, cand(t, "Rolling", ["Rowling"]))
    t = "Baker consacre son temps libre à sa collection. Plus tard, Baker part."
    assert kind_of(t, cand(t, "Baker", ["Baser"])) == Kind.SUGGESTION  # répété : nom propre
    t = "Diceros bicornis vit en Afrique."
    assert kind_of(t, cand(t, "bicornis", ["bicornes"])) == Kind.SUGGESTION
    t = "Le caractère 五 se lit wǔ ou yong3."
    assert kind_of(t, cand(t, "yong3", ["Hong"])) == Kind.SUGGESTION
    # Nom commun capitalisé devant le mot : pas un indice (« Ville de Mulhpouse »).
    t = "Il répond à une commande de la Ville de Mulhpouse et réalise une série."
    assert kind_of(t, cand(t, "Mulhpouse", ["Mulhouse"])) == Kind.ERREUR
    t = "Il visite la République Tcheque cet été."
    assert not contexte_nom_propre(t, cand(t, "Tcheque", ["Tchèque"]))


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


def test_p9_cascade_d_une_erreur_confirmee_par_le_moteur_propre():
    gram = Classification(Category.GRAMMAIRE, "Accord du verbe", Kind.ERREUR, GRAMMALECTE_TYPES["spell"].severity)
    t = "Les inscriptions sera closes demain."
    ancre = cand(t, "sera", ["seront"], engines=("languagetool", "grammalecte", "propre"), cls=gram)
    cascade = cand(t, "closes", ["close"], cls=gram)
    assert [c.original for c in apply_policy(t, [ancre, cascade], BOTH)] == ["sera"]
    # Sans ancre du moteur propre, ou loin de l'ancre, le signalement reste.
    ancre_lt = cand(t, "sera", ["seront"], cls=gram)
    assert len(apply_policy(t, [ancre_lt, cand(t, "closes", ["close"], cls=gram)], BOTH)) == 2
    t2 = "Les inscriptions sera bientôt closes."
    a2 = cand(t2, "sera", ["seront"], engines=("languagetool", "propre"), cls=gram)
    assert len(apply_policy(t2, [a2, cand(t2, "closes", ["close"], cls=gram)], BOTH)) == 2


def test_fusion_ignore_les_variantes_d_apostrophe_et_d_espace():
    from correcteur.orchestrator.merge import merge_candidates
    t = "Il c’est blessé."
    a = cand(t, "c’", ["s’"], engines=("grammalecte",))
    b = cand(t, "c’est", ["s'est"], engines=("languagetool",))
    (m,) = merge_candidates(t, [a, b])
    assert m.agreement == Agreement.UNANIME and m.original == "c’"
    # Corrections purement typographiques distinctes : comparées telles quelles.
    t2 = "Il dit l'avis."
    c1 = cand(t2, "l'", ["l’"], engines=("grammalecte",))
    c2 = cand(t2, "l'avis", ["l'avis."], engines=("languagetool",))
    assert len(merge_candidates(t2, [c1, c2])) == 2
