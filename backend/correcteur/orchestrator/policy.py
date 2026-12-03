"""Politique de réduction des faux positifs de la stratégie « optimisée ».

Chaque règle de cette politique doit être justifiée par une mesure sur le
corpus de développement (evaluation/corpus/dev) et reportée dans
docs/BENCHMARKS.md. Le corpus de test n'est jamais utilisé pour l'ajuster.
"""

from __future__ import annotations

from ..models import Agreement
from .merge import Candidate

# Règles écartées lorsqu'elles sont seules à signaler un passage (identifiants
# « moteur:règle »). Rempli d'après les mesures ; voir docs/BENCHMARKS.md.
SOLO_DROP: set[str] = set()


def apply_policy(text: str, cands: list[Candidate], active_engines: set[str]) -> list[Candidate]:
    out = []
    for c in cands:
        if c.agreement == Agreement.UNIQUE and c.rule_id in SOLO_DROP:
            continue
        out.append(c)
    return out
