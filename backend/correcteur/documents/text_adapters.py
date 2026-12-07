"""Adaptateurs des formats texte : TXT, Markdown, CSV.

La réinjection est exacte : seules les plages corrigées sont modifiées, le reste
du fichier (encodage, fins de ligne, espaces) est conservé octet pour octet.
"""

from __future__ import annotations

import re
from pathlib import Path

from .base import (
    Adapter,
    ApplyReport,
    DocumentError,
    Edit,
    Extraction,
    Segment,
    apply_edits_to_string,
    plan_edits,
)
from .detect import encode_text, read_text_file

_PARA = re.compile(r"(?:[^\S\n]*\S[^\n]*(?:\n|$))+")


def _encode(text: str, enc: str) -> bytes:
    return encode_text(text, enc)


# Contenu de cellule qui n'est pas du texte rédigé : nombres, dates, adresses, sigles et codes en
# majuscules, identifiants contenant des chiffres, booléens.
NOT_TEXT = re.compile(
    r"^\s*(?:[-+]?[\d\s.,]+%?|\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?|"
    r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+|[A-Z0-9_-]{2,}|[\w-]*\d[\w-]*|(?i:true|false|null|vrai|faux))\s*$")


def is_textual_cell(cell: str) -> bool:
    """Vrai si une cellule contient du texte rédigé à analyser."""
    return bool(cell.strip()) and not NOT_TEXT.match(cell) and any(c.isalpha() for c in cell)


class _RangeAdapter(Adapter):
    """Adaptateur générique : segments = plages du texte brut."""

    reinjection = True

    def _ranges(self, text: str) -> list[tuple[int, int, dict]]:
        raise NotImplementedError

    def _label(self, i: int, meta: dict) -> tuple[str, str, str]:
        return f"Paragraphe {i}", "document", "Document"

    def extract(self, path: Path) -> Extraction:
        text, enc = read_text_file(path)
        segs = []
        for i, (a, b, meta) in enumerate(self._ranges(text), start=1):
            seg_text = text[a:b]
            if not seg_text.strip():
                continue
            label, group, group_label = self._label(i, meta)
            segs.append(Segment(id=f"s{i}", text=seg_text, label=label, group=group, group_label=group_label,
                                kind=meta.get("kind", "paragraphe"), meta={"start": a, "end": b, **meta}))
        return Extraction(segments=segs, meta={"encoding": enc, "characters": len(text)})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        text, enc = read_text_file(path)
        abs_edits: list[Edit] = []
        rep = ApplyReport()
        for sid, lst in edits.items():
            seg = segments.get(sid)
            if seg is None:
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "segment inconnu"} for e in lst]
                continue
            base = seg["meta"]["start"]
            if text[base:seg["meta"]["end"]] != seg["text"]:
                raise DocumentError("Le fichier source a changé depuis l’analyse.")
            kept, bad = plan_edits(lst, len(seg["text"]))  # bornes vérifiées dans le segment
            rep.skipped += bad
            for e in kept:
                try:
                    repl = self._escape(e.replacement, seg)
                except DocumentError as exc:
                    rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": str(exc)})
                    continue
                abs_edits.append(Edit(base + e.start, base + e.end, repl, e.suggestion_id))
        new, applied, skipped = apply_edits_to_string(text, abs_edits)
        rep.applied, rep.skipped = applied, rep.skipped + skipped
        try:
            out.write_bytes(_encode(new, enc))
        except UnicodeEncodeError as exc:
            raise DocumentError(f"Une correction contient un caractère non représentable en {enc}.") from exc
        rep.output_mime = self.mime
        return rep

    def _escape(self, replacement: str, seg: dict) -> str:
        return replacement


class TxtAdapter(_RangeAdapter):
    format_id = "txt"
    label = "Texte brut (TXT)"
    extensions = (".txt",)
    mime = "text/plain"  # encodage d'origine conservé (UTF-8, UTF-16 ou cp1252)

    def detect(self, path: Path, head: bytes) -> bool:
        return True

    def _ranges(self, text: str):
        return [(m.start(), m.end() - (1 if m.group(0).endswith("\n") else 0), {}) for m in _PARA.finditer(text)]


class MarkdownAdapter(_RangeAdapter):
    format_id = "md"
    label = "Markdown"
    extensions = (".md", ".markdown")
    mime = "text/markdown"
    limitations = ("Les blocs de code, l’en-tête YAML et le HTML brut ne sont pas analysés.",
                   "Le code en ligne, les adresses des liens et des images sont protégés.")

    _FENCE = re.compile(r"^(```|~~~)")
    _PROTECT = re.compile(r"`[^`\n]+`|\]\([^)\s]+(?:\s+\"[^\"]*\")?\)|<[^>\n]+>|https?://\S+")

    def _ranges(self, text: str):
        out = []
        pos = 0
        in_fence = False
        fence = ""
        in_front = text.startswith("---\n")
        block_start = None
        lines = text.split("\n")
        for idx, line in enumerate(lines):
            start = pos
            pos += len(line) + 1
            if in_front:
                if idx > 0 and line.strip() in {"---", "..."}:
                    in_front = False
                continue
            m = self._FENCE.match(line.strip())
            if in_fence:
                if m and line.strip().startswith(fence):
                    in_fence = False
                continue
            if m:
                if block_start is not None:
                    out.append(self._block(text, block_start, start - 1))
                    block_start = None
                in_fence, fence = True, m.group(1)
                continue
            is_blank = not line.strip()
            is_code = line.startswith(("    ", "\t")) and block_start is None
            is_html = line.lstrip().startswith("<") and block_start is None
            is_rule = re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line) is not None
            heading = re.match(r"^\s{0,3}#{1,6}\s", line)
            if is_blank or is_code or is_html or is_rule or heading:
                if block_start is not None:
                    out.append(self._block(text, block_start, start - 1))
                    block_start = None
                if heading:
                    a = start + heading.end()
                    b = start + len(line.rstrip().rstrip("#").rstrip())
                    if b > a:
                        out.append((a, b, {"kind": "titre", "protected": self._protected(text, a, b)}))
                continue
            if block_start is None:
                # Marqueurs de liste et de citation exclus du segment.
                mm = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s?)+", line)
                block_start = start + (mm.end() if mm else 0)
            else:
                mm = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", line)
                if mm:  # nouvel élément de liste
                    out.append(self._block(text, block_start, start - 1))
                    block_start = start + mm.end()
        if block_start is not None:
            out.append(self._block(text, block_start, min(pos - 1, len(text))))
        return out

    def _block(self, text: str, a: int, b: int):
        while b > a and text[b - 1] in " \t\r\n":
            b -= 1
        return (a, b, {"protected": self._protected(text, a, b)})

    def _protected(self, text: str, a: int, b: int) -> list[list[int]]:
        return [[m.start(), m.end()] for m in self._PROTECT.finditer(text[a:b])]

    def _label(self, i: int, meta: dict):
        return ("Titre" if meta.get("kind") == "titre" else f"Paragraphe {i}"), "document", "Document"


class CsvAdapter(_RangeAdapter):
    """CSV : chaque cellule textuelle est un segment ; nombres, dates et identifiants sont ignorés."""

    format_id = "csv"
    label = "CSV"
    extensions = (".csv", ".tsv")
    mime = "text/csv"
    limitations = ("Les cellules numériques, les dates, les identifiants et les adresses ne sont pas analysés.",)

    def _delimiter(self, text: str) -> str:
        first = text.split("\n", 1)[0]
        return max([",", ";", "\t", "|"], key=first.count)

    def _ranges(self, text: str):
        delim = self._delimiter(text)
        out = []
        i, n = 0, len(text)
        row, col = 1, 1
        while i <= n:
            quoted = i < n and text[i] == '"'
            if quoted:
                j = i + 1
                while j < n:
                    if text[j] == '"':
                        if j + 1 < n and text[j + 1] == '"':
                            j += 2
                            continue
                        break
                    j += 1
                a, b = i + 1, j
                k = j + 1
            else:
                k = i
                while k < n and text[k] not in (delim, "\n", "\r"):
                    k += 1
                a, b = i, k
            cell = text[a:b]
            if is_textual_cell(cell.replace('""', '"')):
                out.append((a, b, {"row": row, "col": col, "quoted": quoted}))
            while k < n and text[k] not in (delim, "\n"):
                k += 1
            if k >= n:
                break
            if text[k] == "\n":
                row += 1
                col = 1
            else:
                col += 1
            i = k + 1
        return out

    def _label(self, i: int, meta: dict):
        return f"Ligne {meta['row']}, colonne {meta['col']}", f"ligne-{meta['row']}", f"Ligne {meta['row']}"

    def _escape(self, replacement: str, seg: dict) -> str:
        if seg["meta"].get("quoted"):
            return replacement.replace('"', '""')
        if any(c in replacement for c in '",;\n\t|'):
            raise DocumentError("Une correction introduit un séparateur dans une cellule non protégée par des "
                                "guillemets ; elle a été refusée.")
        return replacement
