"""Outils de manipulation de texte : positions Unicode, segmentation, découpage.

Convention du projet : toutes les positions internes sont exprimées en points de
code Unicode (indices de chaînes Python). Les positions UTF-16 (utilisées par
JavaScript et par LanguageTool, écrit en Java) sont calculées aux frontières.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass


class Utf16Mapper:
    """Conversion bidirectionnelle entre indices en points de code et en unités UTF-16."""

    __slots__ = ("_astral", "_text_len")

    def __init__(self, text: str) -> None:
        # Indices (en points de code) des caractères hors plan multilingue de base,
        # qui occupent deux unités UTF-16. La plupart des textes n'en ont aucun.
        self._astral = [i for i, ch in enumerate(text) if ord(ch) > 0xFFFF]
        self._text_len = len(text)

    def to_utf16(self, cp_index: int) -> int:
        if not self._astral:
            return cp_index
        return cp_index + bisect.bisect_left(self._astral, cp_index)

    def to_codepoint(self, u16_index: int) -> int:
        if not self._astral:
            return u16_index
        # Recherche du plus grand cp tel que to_utf16(cp) <= u16_index.
        lo, hi = 0, self._text_len
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.to_utf16(mid) <= u16_index:
                lo = mid
            else:
                hi = mid - 1
        return lo


_SENTENCE_END = re.compile(r"(?<=[.!?…])[»”\"')\]]*\s+(?=[«“\"(\[]?\s?[A-ZÀ-ÖØ-Þ0-9])")


@dataclass(frozen=True)
class Chunk:
    start: int
    text: str


def chunk_text(text: str, max_chars: int = 20000) -> list[Chunk]:
    """Découpe un texte en segments analysables sans casser le contexte grammatical.

    Les coupures se font uniquement entre paragraphes ; un paragraphe plus long que
    ``max_chars`` est coupé entre deux phrases. Les moteurs analysant la grammaire
    phrase par phrase (et Grammalecte paragraphe par paragraphe), aucune règle n'est
    perdue, à l'exception des règles de répétition qui portent sur un paragraphe
    entier lorsque celui-ci dépasse ``max_chars`` (cas documenté).
    """
    if len(text) <= max_chars:
        return [Chunk(0, text)]
    chunks: list[Chunk] = []
    cur_start = 0
    cur_len = 0
    pos = 0
    pieces: list[tuple[int, int]] = []  # (début, fin) de paragraphes ou phrases
    for m in re.finditer(r"[^\n]*\n|[^\n]+$", text):
        p_start, p_end = m.start(), m.end()
        if p_end - p_start <= max_chars:
            pieces.append((p_start, p_end))
            continue
        para = text[p_start:p_end]
        last = 0
        for sm in _SENTENCE_END.finditer(para):
            pieces.append((p_start + last, p_start + sm.end()))
            last = sm.end()
        if last < len(para):
            pieces.append((p_start + last, p_end))
    for p_start, p_end in pieces:
        size = p_end - p_start
        if cur_len and cur_len + size > max_chars:
            chunks.append(Chunk(cur_start, text[cur_start:pos]))
            cur_start = p_start
            cur_len = 0
        cur_len += size
        pos = p_end
    if cur_start < len(text):
        chunks.append(Chunk(cur_start, text[cur_start:]))
    return chunks


_WORD_RE = re.compile(r"[\w’'-]+", re.UNICODE)


def context_snippet(text: str, start: int, end: int, radius: int = 40) -> tuple[str, int, int]:
    """Renvoie un extrait de contexte et la position relative de l'erreur dans cet extrait."""
    a = max(0, start - radius)
    b = min(len(text), end + radius)
    return text[a:b], start - a, end - a


def minimal_edit(original: str, replacement: str) -> tuple[int, int, str]:
    """Réduit un remplacement à sa partie réellement modifiée.

    Renvoie (décalage_début, décalage_fin_depuis_la_fin, texte_inséré).
    Exemple : « Les enfant » → « Les enfants » donne (10, 0, "s").
    """
    p = 0
    max_p = min(len(original), len(replacement))
    while p < max_p and original[p] == replacement[p]:
        p += 1
    s = 0
    max_s = min(len(original) - p, len(replacement) - p)
    while s < max_s and original[-1 - s] == replacement[-1 - s]:
        s += 1
    return p, s, replacement[p:len(replacement) - s]
