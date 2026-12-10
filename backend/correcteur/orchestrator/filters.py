"""Filtres de réduction des faux positifs indépendants des moteurs."""

from __future__ import annotations

import re

# URL, adresses électroniques, chemins : jamais signalés en orthographe.
_PROTECTED = re.compile(
    r"(?:https?://|www\.)[^\s<>«»\"]+"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|(?<!\w)(?:[A-Za-z]:)?(?:[/\\][\w.-]+){2,}"
)

# Notations techniques (profil scientifique).
_TECH_TOKEN = re.compile(
    r"^(?:"
    r"[A-Z0-9]{2,12}s?"                 # sigles et acronymes (ADN, CNRS, H2O, API)
    r"|[A-Za-z]*\d[\w.-]*"              # tout jeton contenant un chiffre (v2, COVID-19, 3D)
    r"|[a-z]+[A-Z][\w]*"                # casse mixte (pH, mRNA, iPhone, camelCase)
    r"|[\w]+_[\w]+"                     # identifiants
    r"|[α-ωΑ-Ω]+"                        # lettres grecques
    r"|(?:[kMGTmµn]?(?:m|g|s|Hz|Pa|J|W|V|A|K|mol|cd|L|l|eV|Wh|bit|o|B))(?:[²³]|\^?-?\d)?"  # unités
    r")$"
)
_CITATION = re.compile(r"\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\]|\bet\s+al\.|\bdoi:\S+|\b10\.\d{4,9}/\S+", re.IGNORECASE)


def protected_spans(text: str, technical: bool) -> list[tuple[int, int]]:
    spans = [(m.start(), m.end()) for m in _PROTECTED.finditer(text)]
    if technical:
        spans += [(m.start(), m.end()) for m in _CITATION.finditer(text)]
    return spans


def is_technical_token(token: str) -> bool:
    return bool(_TECH_TOKEN.match(token.strip()))


def inside(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(a <= start and end <= b for a, b in spans)
