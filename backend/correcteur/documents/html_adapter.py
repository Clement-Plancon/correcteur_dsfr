"""Adaptateur HTML : correction du texte visible sans reconstruire la page.

Le fichier n'est jamais re-sérialisé : les balises, attributs, commentaires et la mise en page du
code source restent identiques octet pour octet. Chaque caractère du texte analysé est relié à son
étendue exacte dans le source (entités ``&eacute;``, espaces multiples et retours à la ligne
normalisés comme à l'affichage), et seules ces étendues sont réécrites.

Paragraphes : contenu des éléments de type bloc (p, h1–h6, li, td, th, dt, dd, caption,
figcaption, blockquote, title…) ; les éléments en ligne (a, em, strong, span…) ne coupent pas le
paragraphe. Jamais analysés : script, style, code, pre, kbd, samp, var, textarea, template, svg,
math, texte supprimé (del), attributs (alt, title).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_
from .detect import read_text_file

INLINE = {"a", "abbr", "b", "bdi", "bdo", "cite", "data", "dfn", "em", "font", "i", "ins", "mark", "q", "s",
          "small", "span", "strong", "sub", "sup", "time", "u", "wbr", "label", "img", "input"}
SKIP = {"script", "style", "code", "pre", "kbd", "samp", "var", "textarea", "template", "svg", "math", "del",
        "noscript", "select", "object", "iframe"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_ENTITY = re.compile(r"&(#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);?")
_WS = " \t\r\n\f"
MAX_RAW = 20 * 1024 * 1024


@dataclass
class Char:
    """Un caractère du texte analysé et son étendue [start, end) dans le source."""
    c: str
    start: int
    end: int
    ctx: tuple  # pile des éléments en ligne (comparaison de mise en forme)
    protected: bool = False  # saut de ligne <br> : jamais modifié


@dataclass
class Block:
    tag: str
    label: str
    chars: list[Char] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(ch.c for ch in self.chars)


class _Scanner(HTMLParser):
    """Relève l'étendue de chaque élément non textuel (balises, commentaires, déclarations)."""

    def __init__(self, src: str) -> None:
        super().__init__(convert_charrefs=False)
        self.src = src
        self.lines = [0]
        for m in re.finditer("\n", src):
            self.lines.append(m.end())
        self.tokens: list[tuple[int, int, str, str]] = []  # (début, fin, type, nom)

    def _pos(self) -> int:
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def _end_of(self, start: int, closing: str) -> int:
        i = self.src.find(closing, start)
        return len(self.src) if i < 0 else i + len(closing)

    def handle_starttag(self, tag, attrs):
        s = self._pos()
        self.tokens.append((s, s + len(self.get_starttag_text() or ""), "start", tag))

    def handle_startendtag(self, tag, attrs):
        s = self._pos()
        self.tokens.append((s, s + len(self.get_starttag_text() or ""), "void", tag))

    def handle_endtag(self, tag):
        s = self._pos()
        self.tokens.append((s, self._end_of(s, ">"), "end", tag))

    def handle_comment(self, data):
        s = self._pos()
        self.tokens.append((s, self._end_of(s, "-->"), "other", "#comment"))

    def handle_decl(self, decl):
        s = self._pos()
        self.tokens.append((s, self._end_of(s, ">"), "other", "#decl"))

    def handle_pi(self, data):
        s = self._pos()
        self.tokens.append((s, self._end_of(s, ">"), "other", "#pi"))

    def unknown_decl(self, data):
        s = self._pos()
        self.tokens.append((s, self._end_of(s, "]]>" if data.startswith("CDATA") else ">"), "other", "#decl"))


def _label(tag: str, counters: dict[str, int], table_ctx: dict) -> str:
    if tag == "title":
        return "Titre de la page"
    if re.fullmatch(r"h[1-6]", tag):
        return f"Titre de niveau {tag[1]}"
    if tag in ("td", "th"):
        return f"Tableau {table_ctx.get('n', 1)}, ligne {table_ctx.get('row', 1)}, cellule {table_ctx.get('col', 1)}"
    if tag == "li":
        counters["li"] = counters.get("li", 0) + 1
        return f"Élément de liste {counters['li']}"
    return ""  # numéroté lorsqu'il est retenu (voir close_block)


def parse(src: str) -> tuple[list[Block], dict]:
    sc = _Scanner(src)
    try:
        sc.feed(src)
        sc.close()
    except Exception as exc:
        raise DocumentError("Page HTML illisible.") from exc
    blocks: list[Block] = []
    stats = {"images_alt": 0, "skipped": set()}
    stack: list[str] = []  # éléments en ligne ouverts dans le bloc courant
    skip_depth: list[str] = []
    counters: dict[str, int] = {}
    table = {"n": 0, "row": 0, "col": 0}
    current: Block | None = None

    def close_block():
        nonlocal current
        if current is not None:
            # Espaces de début et de fin non significatifs.
            while current.chars and current.chars[0].c == " ":
                current.chars.pop(0)
            while current.chars and current.chars[-1].c == " ":
                current.chars.pop()
            if current.text.strip():
                if not current.label:
                    counters["p"] = counters.get("p", 0) + 1
                    current.label = f"Paragraphe {counters['p']}"
                blocks.append(current)
        current = None

    def text(a: int, b: int):
        nonlocal current
        if skip_depth or a >= b:
            return
        raw = src[a:b]
        if current is None:
            if not raw.strip(_WS):
                return
            current = Block("div", _label("div", counters, table))
        ctx = tuple(stack)
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch in _WS:
                j = i
                while j < len(raw) and raw[j] in _WS:
                    j += 1
                if not current.chars or current.chars[-1].c != " ":
                    current.chars.append(Char(" ", a + i, a + j, ctx))
                i = j
                continue
            if ch == "&":
                m = _ENTITY.match(raw, i)
                if m:
                    dec = html.unescape(m.group(0))
                    if dec != m.group(0):
                        # Une entité peut produire plusieurs caractères : le premier porte l'étendue.
                        for k, c in enumerate(dec):
                            current.chars.append(Char(c, a + i, a + m.end() if k == 0 else a + i, ctx,
                                                      protected=k > 0))
                        i = m.end()
                        continue
            current.chars.append(Char(ch, a + i, a + i + 1, ctx))
            i += 1

    pos = 0
    for s, e, kind, tag in sc.tokens:
        text(pos, s)
        pos = max(pos, e)
        if kind == "other":
            continue
        if tag in SKIP:
            if kind == "start" and tag not in VOID:
                skip_depth.append(tag)
                stats["skipped"].add(tag)
            elif kind == "end" and skip_depth and skip_depth[-1] == tag:
                skip_depth.pop()
            elif kind == "end" and tag in skip_depth:
                while skip_depth and skip_depth.pop() != tag:
                    pass
            continue
        if skip_depth:
            continue
        if tag == "img":
            stats["images_alt"] += 1
        if tag == "br":
            if current is not None:
                current.chars.append(Char("\n", s, s, tuple(stack), protected=True))
            continue
        if tag in INLINE:
            if kind == "start" and tag not in VOID:
                stack.append(tag)
            elif kind == "end" and tag in stack:
                while stack and stack.pop() != tag:
                    pass
            continue
        # Élément de type bloc : fin du paragraphe en cours.
        close_block()
        stack.clear()
        if tag == "table" and kind == "start":
            table.update(n=table["n"] + 1, row=0, col=0)
        elif tag == "tr" and kind == "start":
            table.update(row=table["row"] + 1, col=0)
        elif tag in ("td", "th") and kind == "start":
            table["col"] += 1
        if kind == "start" and tag not in VOID:
            current = Block(tag, _label(tag, counters, table))
    text(pos, len(src))
    close_block()
    return blocks, stats


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class HtmlAdapter(Adapter):
    format_id = "html"
    label = "Page HTML"
    extensions = (".html", ".htm", ".xhtml")
    mime = "text/html; charset=utf-8"
    reinjection = True
    limitations = (
        "Le code (script, style, code, pre) et les attributs (textes alternatifs, infobulles) ne sont pas analysés.",
        "Le code source n’est pas reformaté : seuls les caractères corrigés sont réécrits.",
        "Le texte produit dynamiquement par des scripts n’est pas analysé.",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _read(self, path: Path) -> tuple[str, str]:
        if path.stat().st_size > MAX_RAW:
            raise DocumentError("Page HTML trop volumineuse.")
        return read_text_file(path)

    def extract(self, path: Path) -> Extraction:
        src, enc = self._read(path)
        blocks, stats = parse(src)
        segs = []
        for i, b in enumerate(blocks):
            prot = []
            for k, ch in enumerate(b.chars):
                if ch.protected:
                    if prot and prot[-1][1] == k:
                        prot[-1][1] = k + 1
                    else:
                        prot.append([k, k + 1])
            kind = "titre" if b.tag == "title" or re.fullmatch(r"h[1-6]", b.tag) else "paragraphe"
            segs.append(Segment(id=f"b{i}", text=b.text, label=b.label, group="page", group_label="Page",
                                kind=kind, meta={"index": i, "protected": prot}))
        not_analyzed = []
        if stats["skipped"] & {"code", "pre", "kbd", "samp", "var"}:
            not_analyzed.append("blocs de code")
        if stats["skipped"] & {"script", "noscript", "template"}:
            not_analyzed.append("scripts et texte produit dynamiquement")
        if stats["images_alt"]:
            not_analyzed.append("textes alternatifs des images et autres attributs")
        if "del" in stats["skipped"]:
            not_analyzed.append("texte supprimé (del)")
        return Extraction(segments=segs, not_analyzed=not_analyzed, meta={"encoding": enc})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        src, enc = self._read(path)
        blocks, _ = parse(src)
        rep = ApplyReport(output_mime=self.mime)
        raw_edits: list[tuple[int, int, str]] = []
        fmt_warn = 0
        for sid, lst in edits.items():
            idx = segments.get(sid, {}).get("meta", {}).get("index")
            if idx is None or idx >= len(blocks) or blocks[idx].text != segments[sid]["text"]:
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou modifié"}
                                for e in lst]
                continue
            chars = blocks[idx].chars
            last = len(chars) + 1
            for e in sorted(lst, key=lambda e: (e.start, e.end), reverse=True):
                if e.end > last or not (0 <= e.start <= e.end <= len(chars)):
                    rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": "chevauchement"})
                    continue
                span = chars[e.start:e.end]
                if any(c.protected for c in span):
                    rep.skipped.append({"suggestion_id": e.suggestion_id,
                                        "reason": "le passage contient un saut de ligne ou une entité composée"})
                    continue
                repl = _escape(e.replacement)
                if not span:  # insertion
                    at = chars[e.start - 1].end if e.start > 0 else chars[0].start
                    raw_edits.append((at, at, repl))
                else:
                    # Le passage peut traverser des balises en ligne : remplacement dans le premier
                    # morceau de texte, suppression du reste dans les morceaux suivants.
                    groups: list[list[Char]] = []
                    for c in span:
                        if groups and groups[-1][-1].end == c.start:
                            groups[-1].append(c)
                        else:
                            groups.append([c])
                    raw_edits.append((groups[0][0].start, groups[0][-1].end, repl))
                    for g in groups[1:]:
                        raw_edits.append((g[0].start, g[-1].end, ""))
                    if len({c.ctx for c in span}) > 1:
                        fmt_warn += 1
                last = e.start
                rep.applied.append(e.suggestion_id)
        out_text = src
        prev = len(src) + 1
        for a, b, r in sorted(raw_edits, key=lambda t: (t[0], t[1]), reverse=True):
            if b > prev:  # garde-fou : jamais de chevauchement dans le source
                raise DocumentError("Corrections incompatibles dans le source HTML.")
            out_text = out_text[:a] + r + out_text[b:]
            prev = a
        if fmt_warn:
            rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                         "la mise en forme varie : le texte corrigé prend la mise en forme du début "
                                         "du passage.", "avertissement"))
        # Caractère non représentable dans l'encodage d'origine : référence numérique HTML.
        out.write_bytes(out_text.encode(enc, "xmlcharrefreplace"))
        rep.output_name = path.name
        return rep

    def verify(self, out: Path) -> None:
        src, _ = self._read(out)
        parse(src)
