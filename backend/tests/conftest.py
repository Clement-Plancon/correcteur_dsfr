import pytest

from correcteur.engines.base import EngineRequest, RawMatch


class FakeEngine:
    """Moteur de test : renvoie des résultats préprogrammés (utilisé uniquement dans les tests)."""

    def __init__(self, name, results=None, fail=False):
        self.name = name
        self.label = name
        self._results = results or (lambda text: [])
        self.fail = fail
        self._version = "test"

    async def check(self, req: EngineRequest):
        from correcteur.engines.base import EngineUnavailable
        if self.fail:
            raise EngineUnavailable("test")
        return self._results(req.text)

    async def health(self):
        return {"ok": not self.fail, "version": "test"}


def rm(engine, text, word, repl, rule="R", cat="", typ="", occurrence=0, start=None, end=None):
    if start is None:
        idx = -1
        for _ in range(occurrence + 1):
            idx = text.index(word, idx + 1)
        start, end = idx, idx + len(word)
    return RawMatch(engine=engine, start=start, end=end, rule_id=rule, engine_category=cat, engine_type=typ,
                    message=f"{engine} {rule}", replacements=repl)


@pytest.fixture
def fake_engine():
    return FakeEngine


# Tests lents (OCR, rendu ou ouverture par LibreOffice) : exclus de la validation rapide
# (scripts/validate.sh --quick, sauf s'ils concernent les fichiers modifiés), toujours exécutés
# par la validation complète.
_MODULES_LENTS = {"test_ocr", "test_ocr_pretraitement", "test_image_text", "test_rendu", "test_zones", "test_legacy"}


def pytest_configure(config):
    config.addinivalue_line("markers", "lent: test lent (OCR, LibreOffice), hors validation rapide")


def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.module.__name__.rsplit(".", 1)[-1] in _MODULES_LENTS or "libreoffice" in item.name:
            item.add_marker(pytest.mark.lent)
