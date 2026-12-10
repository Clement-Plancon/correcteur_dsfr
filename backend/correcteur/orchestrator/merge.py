"""Fusion des résultats de plusieurs moteurs.

Principe : deux signalements sont considérés comme le même problème lorsque
- ils portent sur le même passage et la même catégorie, ou
- leurs corrections, une fois réduites à la modification minimale (voir
  ``textutil.minimal_edit``), produisent exactement le même texte.

Exemple : LanguageTool propose « Les enfant » → « Les enfants » (positions 0-10)
et Grammalecte « enfant » → « enfants » (4-10). La modification minimale est,
dans les deux cas, l'insertion de « s » en position 10 : un seul signalement est
conservé, sur le passage le plus court, avec les deux provenances.

Les signalements qui se chevauchent sans être identiques sont conservés et
marqués comme conflictuels : appliquer l'un invalide l'autre.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from ..models import Agreement, Category, Kind, Severity, Source
from ..textutil import minimal_edit
from .categories import Classification

_SEV_RANK = {Severity.ERREUR: 0, Severity.AVERTISSEMENT: 1, Severity.INFORMATION: 2}


@dataclass
class Candidate:
    start: int
    end: int
    original: str
    replacements: list[str]
    cls: Classification
    message: str
    sources: list[Source]
    rule_id: str
    agreement: Agreement = Agreement.UNIQUE
    conflicts: list[tuple[int, str]] = field(default_factory=list)  # (index, type)

    @property
    def engines(self) -> set[str]:
        return {s.engine for s in self.sources}


_EQUIVALENTS = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "\u00a0": " ", "\u202f": " ", "\u2009": " "})


def _normaliser(s: str) -> str:
    """Apostrophes et espaces ramenées à une forme unique, pour comparer des corrections qui ne
    diffèrent que par la typographie (« s’ » / « s' », espace insécable fine ou normale)."""
    return s.translate(_EQUIVALENTS)


def canonical_edits(text: str, c: Candidate) -> set[tuple[int, int, str]]:
    """Ensemble des modifications minimales absolues proposées par un signalement.

    La comparaison ignore les variantes d'apostrophe et d'espace (deux moteurs qui proposent
    « s’est » et « s'est » signalent le même problème), sauf quand la correction est purement
    typographique : elle est alors comparée telle quelle."""
    out = set()
    orig_n = _normaliser(c.original)
    for r in c.replacements:
        r_n = _normaliser(r)
        if r_n != orig_n and len(r_n) == len(r) and len(orig_n) == len(c.original):
            p, s, ins = minimal_edit(orig_n, r_n)
        else:
            p, s, ins = minimal_edit(c.original, r)
        out.add((c.start + p, c.end - s, ins))
    return out


def _reexpress(text: str, primary: Candidate, other: Candidate, repl: str) -> str | None:
    """Exprime un remplacement de ``other`` sur le passage de ``primary`` si c'est possible."""
    if primary.start == other.start and primary.end == other.end:
        return repl
    if other.start <= primary.start and primary.end <= other.end:
        prefix = text[other.start:primary.start]
        suffix = text[primary.end:other.end]
        if repl.startswith(prefix) and repl.endswith(suffix) and len(repl) >= len(prefix) + len(suffix):
            return repl[len(prefix):len(repl) - len(suffix) if suffix else len(repl)]
        return None
    if primary.start <= other.start and other.end <= primary.end:
        return text[primary.start:other.start] + repl + text[other.end:primary.end]
    return None


def _overlap(a: Candidate, b: Candidate) -> bool:
    if a.start == a.end or b.start == b.end:  # insertion pure
        return a.start <= b.end and b.start <= a.end and (a.start, a.end) == (b.start, b.end)
    return a.start < b.end and b.start < a.end


# Moteur privilégié pour le message et l'ordre des suggestions, par catégorie.
# Valeur par défaut ; ajustée d'après les mesures de docs/BENCHMARKS.md.
PREFERRED_ENGINE: dict[Category, tuple[str, ...]] = {
    Category.ORTHOGRAPHE: ("grammalecte", "languagetool"),
    Category.GRAMMAIRE: ("grammalecte", "languagetool", "propre", "regles"),
    Category.CONJUGAISON: ("grammalecte", "languagetool", "propre", "regles"),
    Category.TYPOGRAPHIE: ("grammalecte", "languagetool", "regles"),
    Category.STYLE: ("languagetool", "grammalecte"),
    Category.TERMINOLOGIE: ("dictionnaires",),
    Category.AUTRE: ("languagetool", "grammalecte"),
}


def _engine_rank(c: Candidate) -> int:
    pref = PREFERRED_ENGINE.get(c.cls.category, ())
    best = len(pref) + 1
    for s in c.sources:
        if s.engine in pref:
            best = min(best, pref.index(s.engine))
    return best


def merge_candidates(text: str, cands: list[Candidate]) -> list[Candidate]:
    """Regroupe les doublons et signale les conflits. Renvoie une liste triée."""
    n = len(cands)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: (cands[i].start, cands[i].end))
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    edits = [canonical_edits(text, c) for c in cands]
    # Balayage : on ne compare que les signalements dont les passages se recouvrent.
    for oi, i in enumerate(order):
        a = cands[i]
        for j in order[oi + 1:]:
            b = cands[j]
            if b.start > a.end:
                break
            if not _overlap(a, b) and not (a.start == b.start and a.end == b.end):
                continue
            same_span = a.start == b.start and a.end == b.end
            same_problem = (same_span and a.cls.category == b.cls.category) or bool(edits[i] & edits[j])
            if same_problem:
                parent[find(j)] = find(i)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    merged: list[Candidate] = []
    for members in groups.values():
        if len(members) == 1:
            merged.append(cands[members[0]])
            continue
        ms = [cands[i] for i in members]
        primary = min(ms, key=lambda c: (c.end - c.start, _engine_rank(c), _SEV_RANK[c.cls.severity]))
        # Si une proposition ne peut pas s'exprimer sur le passage le plus court, on retient
        # l'union des passages : aucune proposition d'un moteur n'est perdue.
        # (seule la première proposition de chaque moteur est prise en compte pour ce choix)
        if any(c.replacements and _reexpress(text, primary, c, c.replacements[0]) is None for c in ms):
            u0, u1 = min(c.start for c in ms), max(c.end for c in ms)
            primary = Candidate(start=u0, end=u1, original=text[u0:u1], replacements=[], cls=primary.cls,
                                message=primary.message, sources=primary.sources, rule_id=primary.rule_id)
        votes: dict[str, int] = {}
        first_seen: list[str] = []
        for c in sorted(ms, key=lambda c: (_engine_rank(c), c.end - c.start)):
            seen_here = set()
            for r in c.replacements:
                rr = _reexpress(text, primary, c, r)
                if rr is None or rr == primary.original or rr in seen_here:
                    continue
                seen_here.add(rr)
                if rr not in votes:
                    first_seen.append(rr)
                    votes[rr] = 0
                votes[rr] += 1
        replacements = sorted(first_seen, key=lambda r: (-votes[r], first_seen.index(r)))
        sources: list[Source] = []
        for c in ms:
            for s in c.sources:
                if (s.engine, s.rule_id) not in {(x.engine, x.rule_id) for x in sources}:
                    sources.append(s)
        engines = {s.engine for s in sources}
        if len(engines) > 1:
            common = set.intersection(*[canonical_edits(text, c) for c in ms if c.replacements] or [set()])
            agreement = Agreement.UNANIME if common else Agreement.DIVERGENT
            if not any(c.replacements for c in ms):
                agreement = Agreement.UNANIME
        else:
            agreement = Agreement.UNIQUE
        # Sévérité et nature : la plus forte du groupe (un moteur qualifie d'erreur ce qu'un autre suggère).
        best_cls = min((c.cls for c in ms), key=lambda k: (_SEV_RANK[k.severity], k.kind != Kind.ERREUR))
        cls = Classification(primary.cls.category, primary.cls.subcategory, best_cls.kind, best_cls.severity)
        msg_src = min(ms, key=_engine_rank)
        merged.append(Candidate(
            start=primary.start, end=primary.end, original=primary.original,
            replacements=replacements[:10], cls=cls, message=msg_src.message,
            sources=sources, rule_id=msg_src.rule_id, agreement=agreement,
        ))

    merged.sort(key=lambda c: (c.start, c.end, _SEV_RANK[c.cls.severity]))
    # Conflits : chevauchements restants.
    for i, a in enumerate(merged):
        for j in range(i + 1, len(merged)):
            b = merged[j]
            if b.start >= a.end and not (a.start == a.end == b.start):
                break
            if _overlap(a, b):
                a.conflicts.append((j, "chevauchement"))
                b.conflicts.append((i, "chevauchement"))
    return merged


def stable_id(c: Candidate) -> str:
    key = f"{c.start}:{c.end}:{c.original}:{c.rule_id}:{'|'.join(c.replacements[:1])}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def ignore_key(text: str, c: Candidate) -> str:
    left = " ".join(text[max(0, c.start - 30):c.start].split())
    right = " ".join(text[c.end:c.end + 30].split())
    key = f"{c.cls.category}:{c.rule_id}:{c.original}:{left[-20:]}:{right[:20]}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
