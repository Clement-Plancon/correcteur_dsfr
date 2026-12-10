"""Règles complémentaires du correcteur (orchestrator/regles.py)."""

import pytest

from correcteur.orchestrator.regles import scan


def found(text: str) -> list[tuple[str, str, list[str]]]:
    return [(c.rule_id.split(":")[1], c.original, c.replacements) for c in sorted(scan(text), key=lambda c: c.start)]


@pytest.mark.parametrize("text,rule,orig,repl", [
    ("Il aime les chou-fleurs.", "R1_COMPOSES", "chou-fleurs", "choux-fleurs"),
    ("Les compte-rendus sont prêts.", "R1_COMPOSES", "compte-rendus", "comptes rendus"),
    ("Il n'y a aucunes remarques.", "R2_AUCUN", "aucunes remarques", "aucune remarque"),
    ("Il faut pallier au manque.", "R3_PALLIER", "pallier au", "pallier le"),
    ("On a jamais vu ça.", "R4_NEGATION", "On a", "On n’a"),
    ("Il y a pas de quoi.", "R4_NEGATION", "Il y a", "Il n’y a"),
    ("Quelque que soit le temps, il viendra.", "R5_QUEL_QUE", "Quelque", "Quel"),
    ("Mr Dupont arrive.", "R6_MONSIEUR", "Mr", "M."),
    ("Donne-moi-le.", "R7_IMPERATIF", "moi-le", "le-moi"),
    ("Ils se sont parlés hier.", "R8_PRONOMINAUX", "parlés", "parlé"),
    ("Elle s'est permise de partir.", "R8_PRONOMINAUX", "permise", "permis"),
    ("Je me rappelle de cette histoire.", "R9_RAPPELER", "de cette", "cette"),
    ("Voici l'outil que vous aurez besoin.", "R10_RELATIF", "que", "dont"),
    ("Le document dont vous m'avez remis.", "R10_RELATIF", "dont", "que"),
    ("Elles sont tout surprises.", "R11_TOUT", "tout", "toutes"),
])
def test_detection(text, rule, orig, repl):
    assert (rule, orig) in [(r, o) for r, o, _ in found(text)]
    assert repl == next(rp for r, o, rp in found(text) if r == rule)[0]


@pytest.mark.parametrize("text", [
    "Je crois que j'ai peur.",
    "Ils sont tout bêtes.",
    "Elles sont tout étonnées.",
    "Ils se sont dits prêts.",
    "Ce lieu me rappelle des souvenirs.",
    "Je vous rappelle des règles simples.",
    "D'aucuns vous diront le contraire.",
    "Aucuns frais ne sont dus.",
    "Le livre dont j'ai lu la préface.",
    "Les libertés qu'ils se sont permises.",
    "Les choses qu'ils se sont demandées.",
    "Il y a plus de monde que prévu.",
    "On n'a jamais vu ça.",
    "Il faut pallier ce manque.",
    "Quel que soit le temps.",
    "Les grands-mères et les petits-fils.",
    "Donne-le-moi.",
])
def test_pas_de_faux_positif(text):
    assert found(text) == []
