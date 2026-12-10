"""Lecture du corpus d'évaluation annoté.

Format (un élément par ligne, fichiers ``corpus/*.txt``) ::

    identifiant | domaine | étiquettes | texte annoté

Annotation en ligne d'une erreur ::

    [forme fautive=>correction 1||correction 2:catégorie]

- ``catégorie`` : orthographe, grammaire, conjugaison, typographie, style ;
- une forme fautive vide signale une insertion attendue : ``mot[=>,:typographie] suite`` ;
- « ~ » représente une espace insécable (ex. : ``10~km``), « \\u202f » une espace fine insécable ;
- les lignes vides et celles commençant par ``#`` sont ignorées ;
- conventions typographiques : le texte est écrit avec apostrophes courbes ; les espaces
  insécables devant « ; : ! ? » et dans les guillemets sont ajoutées automatiquement, sauf
  si l'élément porte l'étiquette ``typo-brute`` (le texte est alors utilisé tel quel).

Le texte « corrigé de référence » est obtenu en appliquant la première correction
de chaque annotation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_ANN = re.compile(r"\[([^\[\]]*?)=>([^\[\]]*?):(orthographe|grammaire|conjugaison|typographie|style)\]")
NBSP, NNBSP = " ", " "


@dataclass
class GoldError:
    start: int
    end: int
    original: str
    corrections: list[str]
    category: str


@dataclass
class Item:
    id: str
    domain: str
    tags: list[str]
    text: str
    errors: list[GoldError] = field(default_factory=list)
    split: str = ""

    @property
    def corrected(self) -> str:
        out, last = [], 0
        for e in self.errors:
            out.append(self.text[last:e.start])
            out.append(e.corrections[0])
            last = e.end
        out.append(self.text[last:])
        return "".join(out)


def _typo(s: str) -> str:
    s = s.replace("~", NBSP).replace("'", "’")
    s = re.sub(r" ([;!?])", NNBSP + r"\1", s)
    s = re.sub(r" :", NBSP + ":", s)
    s = re.sub(r"« ", "«" + NBSP, s)
    s = re.sub(r" »", NBSP + "»", s)
    return s


def parse_line(line: str, split: str) -> Item:
    ident, domain, tags, body = (p.strip() for p in line.split("|", 3))
    body = body.replace("~", NBSP).replace("\\u00a0", NBSP).replace("\\u202f", NNBSP)
    tag_list = [t for t in tags.split(",") if t]
    raw_typo = "typo-brute" in tag_list
    text_parts: list[str] = []
    errors: list[GoldError] = []
    pos = 0
    last = 0
    for m in _ANN.finditer(body):
        before = body[last:m.start()]
        before = before if raw_typo else _typo(before)
        text_parts.append(before)
        pos += len(before)
        wrong = m.group(1) if raw_typo else _typo(m.group(1))
        corr = [c if raw_typo else _typo(c) for c in m.group(2).split("||")]
        errors.append(GoldError(pos, pos + len(wrong), wrong, corr, m.group(3)))
        text_parts.append(wrong)
        pos += len(wrong)
        last = m.end()
    tail = body[last:]
    text_parts.append(tail if raw_typo else _typo(tail))
    text = "".join(text_parts)
    if "[" in text and "=>" in text:
        raise ValueError(f"Annotation mal formée dans {ident}")
    return Item(ident, domain, tag_list, text, errors, split)


def load(path: Path, split: str) -> list[Item]:
    items = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            items.append(parse_line(line, split))
        except ValueError as exc:
            raise ValueError(f"{path.name}:{n}: {exc}") from exc
    ids = [i.id for i in items]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"Identifiants en double : {sorted(dup)}")
    return items


def load_split(root: Path, split: str) -> list[Item]:
    items = []
    for p in sorted((root / split).glob("*.txt")):
        items.extend(load(p, split))
    return items
