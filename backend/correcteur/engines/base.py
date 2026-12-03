"""Interface commune des moteurs linguistiques."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class EngineUnavailable(Exception):
    """Le moteur ne répond pas ou renvoie une erreur ; l'orchestrateur passe en mode dégradé."""


@dataclass
class RawMatch:
    """Résultat brut d'un moteur, positions déjà converties en points de code."""

    engine: str
    start: int
    end: int
    rule_id: str
    engine_category: str
    engine_type: str
    message: str
    replacements: list[str] = field(default_factory=list)
    short_message: str = ""


@dataclass
class EngineRequest:
    text: str
    spelling_variant: str = "toutes"
    picky: bool = False
    lt_disabled_rules: list[str] = field(default_factory=list)
    lt_enabled_rules: list[str] = field(default_factory=list)
    lt_disabled_categories: list[str] = field(default_factory=list)
    gl_options: dict[str, bool] = field(default_factory=dict)


class Engine(Protocol):
    name: str
    label: str

    async def check(self, req: EngineRequest) -> list[RawMatch]: ...

    async def health(self) -> dict: ...
