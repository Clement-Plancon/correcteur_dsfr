"""Client du service Grammalecte interne (services/grammalecte)."""

from __future__ import annotations

import httpx

from .base import EngineRequest, EngineUnavailable, RawMatch


class GrammalecteEngine:
    name = "grammalecte"
    label = "Grammalecte"

    def __init__(self, base_url: str, client: httpx.AsyncClient, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = client
        self.timeout = timeout
        self._version = ""

    async def _post(self, path: str, payload: dict) -> dict:
        try:
            r = await self.client.post(f"{self.base_url}{path}", json=payload, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise EngineUnavailable(type(exc).__name__) from exc
        if r.status_code == 404 and path == "/conjugate":
            return {}
        if r.status_code != 200:
            raise EngineUnavailable(f"HTTP {r.status_code}")
        return r.json()

    async def check(self, req: EngineRequest) -> list[RawMatch]:
        payload = await self._post("/check", {
            "text": req.text,
            "options": req.gl_options,
            "variant": req.spelling_variant,
            "spell_suggestions": True,
        })
        out: list[RawMatch] = []
        for e in payload.get("grammar", []):
            out.append(RawMatch(
                engine=self.name,
                start=e["start"],
                end=e["end"],
                rule_id=e.get("rule_id", ""),
                engine_category=e.get("type", ""),
                engine_type="grammar",
                message=e.get("message", ""),
                replacements=list(e.get("suggestions", []))[:10],
            ))
        for s in payload.get("spelling", []):
            out.append(RawMatch(
                engine=self.name,
                start=s["start"],
                end=s["end"],
                rule_id="graphspell",
                engine_category="spell",
                engine_type="misspelling",
                message=f"Mot inconnu du dictionnaire : « {s.get('word', '')} ».",
                replacements=list(s.get("suggestions", []))[:10],
            ))
        return out

    async def health(self) -> dict:
        try:
            r = await self.client.get(f"{self.base_url}/info", timeout=5)
            if r.status_code == 200:
                self._version = r.json().get("version", "")
                return {"ok": True, "version": self._version}
        except httpx.HTTPError:
            pass
        return {"ok": False, "version": self._version}

    # Outils linguistiques
    async def conjugate(self, verb: str, **flags: bool) -> dict:
        return await self._post("/conjugate", {"verb": verb, **flags})

    async def synonyms(self, word: str) -> dict:
        return await self._post("/synonyms", {"word": word})

    async def analyze(self, word: str) -> dict:
        return await self._post("/analyze", {"word": word})

    async def suggest(self, word: str, variant: str = "toutes") -> dict:
        return await self._post("/suggest", {"word": word, "variant": variant})
