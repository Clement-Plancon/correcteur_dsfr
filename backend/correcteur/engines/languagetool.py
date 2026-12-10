"""Client du serveur HTTP LanguageTool (API v2)."""

from __future__ import annotations

import httpx

from ..textutil import Utf16Mapper
from .base import EngineRequest, EngineUnavailable, RawMatch


def _real_replacements(original: str, raw: list[dict]) -> list[str]:
    """Écarte les « propositions » indicatives de LanguageTool, comme « (été) » : ce ne sont pas
    des textes de remplacement et les appliquer introduirait une erreur."""
    out = []
    for x in raw:
        v = x.get("value", "")
        if len(v) > 2 and v.startswith("(") and v.endswith(")") and "(" not in original:
            continue
        out.append(v)
    return out[:10]


class LanguageToolEngine:
    name = "languagetool"
    label = "LanguageTool"

    def __init__(self, base_url: str, client: httpx.AsyncClient, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = client
        self.timeout = timeout
        self._version = ""

    async def check(self, req: EngineRequest) -> list[RawMatch]:
        data = {
            "text": req.text,
            "language": "fr",
            "level": "picky" if req.picky else "default",
        }
        if req.lt_disabled_rules:
            data["disabledRules"] = ",".join(req.lt_disabled_rules)
        if req.lt_enabled_rules:
            data["enabledRules"] = ",".join(req.lt_enabled_rules)
        if req.lt_disabled_categories:
            data["disabledCategories"] = ",".join(req.lt_disabled_categories)
        try:
            r = await self.client.post(f"{self.base_url}/v2/check", data=data, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise EngineUnavailable(type(exc).__name__) from exc
        if r.status_code != 200:
            raise EngineUnavailable(f"HTTP {r.status_code}")
        payload = r.json()
        sw = payload.get("software", {})
        self._version = sw.get("version", self._version)
        mapper = Utf16Mapper(req.text)
        out: list[RawMatch] = []
        for m in payload.get("matches", []):
            rule = m.get("rule", {})
            start = mapper.to_codepoint(m["offset"])
            end = mapper.to_codepoint(m["offset"] + m["length"])
            out.append(RawMatch(
                engine=self.name,
                start=start,
                end=end,
                rule_id=rule.get("id", ""),
                engine_category=rule.get("category", {}).get("id", ""),
                engine_type=rule.get("issueType", ""),
                message=m.get("message", ""),
                short_message=m.get("shortMessage", ""),
                replacements=_real_replacements(req.text[start:end], m.get("replacements", [])),
            ))
        return out

    async def health(self) -> dict:
        try:
            r = await self.client.get(f"{self.base_url}/v2/languages", timeout=5)
            ok = r.status_code == 200
        except httpx.HTTPError:
            ok = False
        return {"ok": ok, "version": self._version}
