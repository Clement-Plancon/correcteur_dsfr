import pytest

from correcteur.models import CheckOptions
from correcteur.orchestrator.orchestrator import Orchestrator, Term

from .conftest import FakeEngine, rm


@pytest.mark.asyncio
async def test_duplicates_merged_by_minimal_edit():
    text = "Les enfant mangent."
    lt = FakeEngine("languagetool", lambda t: [rm("languagetool", t, "Les enfant", ["Les enfants", "L'enfant"],
                                                    "D_N", "AGREEMENT", "grammar")])
    gl = FakeEngine("grammalecte", lambda t: [rm("grammalecte", t, "enfant", ["enfants"], "gn_x", "gn", "grammar")])
    res = await Orchestrator([lt, gl]).check(text, CheckOptions())
    assert len(res.suggestions) == 1
    s = res.suggestions[0]
    assert (s.start, s.end, s.original) == (4, 10, "enfant")
    assert s.replacements[0] == "enfants"
    assert s.agreement == "unanime"
    # Le moteur propre (ADR 0018) confirme aussi cet accord.
    assert {x.engine for x in s.sources} == {"languagetool", "grammalecte", "propre"}
    assert s.unambiguous


@pytest.mark.asyncio
async def test_divergent_same_span():
    text = "Il a manger."
    lt = FakeEngine("languagetool", lambda t: [rm("languagetool", t, "manger", ["mangé"], "R_VAVOIR_VINF",
                                                    "CAT_GRAMMAIRE", "grammar")])
    gl = FakeEngine("grammalecte", lambda t: [rm("grammalecte", t, "manger", ["mange"], "ppas", "ppas", "grammar")])
    res = await Orchestrator([lt, gl]).check(text, CheckOptions())
    assert len(res.suggestions) == 1
    s = res.suggestions[0]
    assert s.agreement == "divergent"
    assert not s.unambiguous
    assert set(s.replacements) == {"mangé", "mange"}


@pytest.mark.asyncio
async def test_overlap_conflict_kept():
    text = "Elle ces trompé."
    lt = FakeEngine("languagetool", lambda t: [rm("languagetool", t, "ces trompé", ["s’est trompée"], "X",
                                                    "CAT_GRAMMAIRE", "grammar")])
    gl = FakeEngine("grammalecte", lambda t: [rm("grammalecte", t, "trompé", ["trompée"], "gn", "gn", "grammar")])
    res = await Orchestrator([lt, gl]).check(text, CheckOptions())
    assert len(res.suggestions) == 2
    ids = {s.id for s in res.suggestions}
    for s in res.suggestions:
        assert s.conflicts and s.conflicts[0].id in ids - {s.id}
        assert not s.unambiguous


@pytest.mark.asyncio
async def test_degraded_mode():
    text = "Les enfant."
    lt = FakeEngine("languagetool", fail=True)
    gl = FakeEngine("grammalecte", lambda t: [rm("grammalecte", t, "enfant", ["enfants"], "gn", "gn", "grammar")])
    res = await Orchestrator([lt, gl]).check(text, CheckOptions())
    assert res.degraded
    assert {e.name: e.status for e in res.engines} == {"languagetool": "indisponible", "grammalecte": "ok",
                                                     "propre": "ok"}
    assert len(res.suggestions) == 1


@pytest.mark.asyncio
async def test_dictionary_only_silences_spelling_not_grammar():
    text = "Les DINUMs mange."
    gl = FakeEngine("grammalecte", lambda t: [
        rm("grammalecte", t, "DINUMs", ["DINUM"], "graphspell", "spell", "misspelling"),
        rm("grammalecte", t, "mange", ["mangent"], "conj", "conj", "grammar"),
    ])
    opts = CheckOptions(personal_dictionary=[{"term": "DINUMs"}])
    res = await Orchestrator([gl]).check(text, opts)
    assert [s.original for s in res.suggestions] == ["mange"]


@pytest.mark.asyncio
async def test_uppercase_dictionary_term_is_case_sensitive():
    text = "La dinum et la DINUM."
    gl = FakeEngine("grammalecte", lambda t: [
        rm("grammalecte", t, "dinum", [], "graphspell", "spell", "misspelling"),
    ])
    res = await Orchestrator([gl]).check(text, CheckOptions(), [Term("DINUM", "autorise", "", "", "admin")])
    assert len(res.suggestions) == 1


@pytest.mark.asyncio
async def test_discouraged_term_and_ignore_key():
    text = "Merci pour le feedback."
    orch = Orchestrator([FakeEngine("grammalecte")])
    terms = [Term("feedback", "deconseille", "retour", "", "termes")]
    res = await orch.check(text, CheckOptions(), terms)
    assert res.suggestions[0].category == "terminologie"
    assert res.suggestions[0].replacements == ["retour"]
    key = res.suggestions[0].ignore_key
    res2 = await orch.check("Encore. " + text, CheckOptions(ignored_keys=[key]), terms)
    # Le contexte gauche change : la clé reste valable si le contexte proche est identique.
    assert res2.suggestions == [] or res2.suggestions[0].ignore_key != key


@pytest.mark.asyncio
async def test_profile_orthographe_only_and_url_protection():
    text = "Voir https://exemple.fr/pagee et les enfant."
    gl = FakeEngine("grammalecte", lambda t: [
        rm("grammalecte", t, "pagee", ["page"], "graphspell", "spell", "misspelling"),
        rm("grammalecte", t, "enfant", ["enfants"], "gn", "gn", "grammar"),
    ])
    res = await Orchestrator([gl]).check(text, CheckOptions(profile="orthographe"))
    assert res.suggestions == []


@pytest.mark.asyncio
async def test_scientific_profile_ignores_technical_tokens():
    text = "Le pH du CO2 et l'ARNm2 sont mesurés."
    gl = FakeEngine("grammalecte", lambda t: [
        rm("grammalecte", t, "pH", [], "graphspell", "spell", "misspelling"),
        rm("grammalecte", t, "ARNm2", [], "graphspell", "spell", "misspelling"),
    ])
    res = await Orchestrator([gl]).check(text, CheckOptions(profile="scientifique"))
    assert res.suggestions == []
    res = await Orchestrator([gl]).check(text, CheckOptions(profile="standard"))
    assert len(res.suggestions) == 2


@pytest.mark.asyncio
async def test_utf16_offsets_with_emoji():
    text = "😀 Les enfant."
    gl = FakeEngine("grammalecte", lambda t: [rm("grammalecte", t, "enfant", ["enfants"], "gn", "gn", "grammar")])
    res = await Orchestrator([gl]).check(text, CheckOptions())
    s = res.suggestions[0]
    assert (s.start, s.start_utf16) == (6, 7)


def test_propositions_indicatives_languagetool_ecartees():
    from correcteur.engines.languagetool import _real_replacements
    raw = [{"value": "(été)"}, {"value": "a été"}]
    assert _real_replacements("été", raw) == ["a été"]
    assert _real_replacements("(x)", [{"value": "(y)"}]) == ["(y)"]
