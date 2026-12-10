"""Modèles de données publics de l'API (schémas OpenAPI)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    ORTHOGRAPHE = "orthographe"
    GRAMMAIRE = "grammaire"
    CONJUGAISON = "conjugaison"
    TYPOGRAPHIE = "typographie"
    STYLE = "style"
    TERMINOLOGIE = "terminologie"
    AUTRE = "autre"


class Kind(StrEnum):
    """Distingue les fautes objectives des suggestions facultatives."""

    ERREUR = "erreur"
    SUGGESTION = "suggestion"


class Severity(StrEnum):
    ERREUR = "erreur"
    AVERTISSEMENT = "avertissement"
    INFORMATION = "information"


class Agreement(StrEnum):
    """Accord entre moteurs : information factuelle, pas une probabilité."""

    UNANIME = "unanime"          # tous les moteurs actifs couvrant la catégorie signalent la même correction
    UNIQUE = "unique"            # un seul moteur signale l'erreur
    DIVERGENT = "divergent"      # plusieurs moteurs signalent le même passage avec des corrections différentes


class Source(BaseModel):
    engine: str
    rule_id: str
    engine_category: str = ""
    message: str = ""
    replacements: list[str] = Field(default_factory=list)


class Conflict(BaseModel):
    id: str
    type: str = Field(description="« chevauchement » ou « divergence »")


class DocLocation(BaseModel):
    """Localisation d'une suggestion dans un document (absente pour le texte libre)."""

    segment_id: str
    label: str = ""
    page: int | None = None


class Suggestion(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    id: str
    ignore_key: str = Field(description="Clé stable permettant d'ignorer ce cas lors des analyses suivantes")
    category: Category
    subcategory: str
    kind: Kind
    severity: Severity
    original: str
    start: int = Field(description="Début (points de code Unicode)")
    end: int = Field(description="Fin exclue (points de code Unicode)")
    start_utf16: int
    end_utf16: int
    replacements: list[str]
    message: str
    explanation: str = ""
    rule_id: str
    sources: list[Source]
    agreement: Agreement
    unambiguous: bool = Field(description="Une seule correction proposée, sans conflit ni divergence")
    conflicts: list[Conflict] = Field(default_factory=list)
    location: DocLocation | None = None


class EngineStatus(BaseModel):
    name: str
    label: str
    status: str = Field(description="ok, desactive, indisponible ou erreur")
    duration_ms: int = 0
    version: str = ""
    detail: str = ""


class DictionaryEntryIn(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    status: str = Field(default="autorise", pattern="^(autorise|deconseille)$")
    replacement: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=500)


class CheckOptions(BaseModel):
    profile: str = "standard"
    spelling_variant: str | None = Field(default=None, pattern="^(toutes|classique|rectifiee)$")
    disabled_rules: list[str] = Field(default_factory=list, max_length=2000)
    disabled_categories: list[Category] = Field(default_factory=list)
    ignored_keys: list[str] = Field(default_factory=list, max_length=5000)
    ignored_words: list[str] = Field(default_factory=list, max_length=5000)
    personal_dictionary: list[DictionaryEntryIn] = Field(default_factory=list, max_length=20000)
    engines: list[str] | None = Field(default=None, description="Restreint les moteurs utilisés (évaluation)")
    merge_strategy: str = Field(default="optimisee", pattern="^(union|optimisee|brute)$")


class CheckRequest(BaseModel):
    text: str = Field(max_length=500_000)
    options: CheckOptions = Field(default_factory=CheckOptions)


class CheckStats(BaseModel):
    by_category: dict[str, int]
    errors: int
    suggestions: int


class CheckResponse(BaseModel):
    text_length: int
    degraded: bool
    engines: list[EngineStatus]
    suggestions: list[Suggestion]
    stats: CheckStats
    duration_ms: int
