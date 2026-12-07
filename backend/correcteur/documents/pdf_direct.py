"""Correction directe du texte d'un PDF, lorsqu'elle est techniquement fiable (voir ADR 0012).

Un PDF place des glyphes : il n'y a ni paragraphe ni texte « éditable ». Remplacer un mot
n'est fiable que si **toutes** les conditions suivantes sont réunies ; sinon la correction
reste une annotation (surlignage et commentaire), comme dans la copie annotée :

1. Le passage est affiché par **une seule** opération de texte (``Tj``, ``TJ``, ``'``, ``"``)
   du flux de contenu de la page (pas dans un objet de formulaire, pas en texte invisible,
   pas sous un ``/ActualText`` qui resterait l'ancien texte pour les lecteurs d'écran).
2. Cette opération correspond exactement aux caractères que pdfium en extrait (même nombre de
   glyphes, codes associés toujours au même caractère dans tout le document) : le code de
   chaque caractère est **appris du document lui-même**, quelle que soit la police.
3. Chaque caractère du texte de remplacement est déjà dessiné ailleurs avec la **même police**
   (même objet) : son glyphe existe dans la police incorporée (souvent un sous-ensemble).
4. La largeur change peu : le nouveau texte occupe exactement la place de l'ancien (léger
   resserrement horizontal jusqu'à 87 %, ou blanc résiduel de moins d'une demi-espace
   cadratin) ; la suite de la ligne ne bouge pas.

Après réécriture, le PDF produit est relu par pdfium : le texte de la page doit être celui
attendu et chaque autre caractère doit être resté à sa place (au centième de point). Une page
qui ne passe pas ce contrôle est rétablie à l'identique et ses corrections sont annotées.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass, field

SHOW_OPS = {"Tj", "TJ", "'", '"'}
MAX_SHRINK = 0.87  # resserrement horizontal maximal du texte de remplacement
MAX_GAP = 0.5  # blanc résiduel maximal, en fraction du corps de la police
SPACE_SHRINK = 0.35  # réduction maximale de chaque espace de la ligne (fraction de sa largeur)
SPACE_GROW = 1.0  # élargissement maximal de chaque espace de la ligne
POS_TOLERANCE = 0.01  # points


@dataclass
class Font:
    key: tuple[int, int]
    two_bytes: bool
    widths: dict[int, float]
    default_width: float
    scale: float  # largeur des glyphes -> unités de texte (1/1000, ou matrice d'une police Type 3)

    def width(self, code: bytes) -> float:
        c = int.from_bytes(code, "big")
        return self.widths.get(c, self.default_width) * self.scale


@dataclass
class Show:
    """Une opération d'affichage de texte et ses glyphes."""

    op: int  # indice dans la liste des opérations de la page
    font: Font | None
    size: float
    char_space: float
    word_space: float
    hscale: float  # Tz, en pourcentage
    editable: str  # "" si modifiable, sinon le motif
    glyphs: list[tuple[int, bytes]] = field(default_factory=list)  # (élément du tableau TJ, code)
    kerns: dict[int, float] = field(default_factory=dict)  # glyphe suivant -> somme des décalages TJ avant lui
    chars: list[int] = field(default_factory=list)  # indice pdfium de chaque glyphe


class Unsupported(Exception):
    """La correction directe n'est pas fiable ; le message en donne le motif (sans texte du document)."""


def _font(fdict) -> Font | None:
    import pikepdf

    try:
        key = fdict.objgen
        sub = fdict.get("/Subtype")
        if sub == "/Type0":
            enc = fdict.get("/Encoding")
            if not isinstance(enc, pikepdf.Name) or enc != "/Identity-H":
                return None  # autre CMap (y compris l'écriture verticale) : non pris en charge
            desc = fdict["/DescendantFonts"][0]
            widths: dict[int, float] = {}
            w = list(desc.get("/W", []))
            i = 0
            while i < len(w):
                first = int(w[i])
                if isinstance(w[i + 1], pikepdf.Array):
                    for k, v in enumerate(w[i + 1]):
                        widths[first + k] = float(v)
                    i += 2
                else:
                    last, v = int(w[i + 1]), float(w[i + 2])
                    if last - first > 65535:
                        return None
                    for c in range(first, last + 1):
                        widths[c] = v
                    i += 3
            return Font(key, True, widths, float(desc.get("/DW", 1000)), 0.001)
        if sub in ("/Type1", "/MMType1", "/TrueType", "/Type3"):
            if "/Widths" not in fdict:
                return None  # police standard non incorporée : largeurs inconnues ici
            first = int(fdict.get("/FirstChar", 0))
            widths = {first + k: float(v) for k, v in enumerate(fdict["/Widths"])}
            scale = 0.001
            if sub == "/Type3":
                m = [float(x) for x in fdict["/FontMatrix"]]
                if m[1] or m[2]:
                    return None
                scale = m[0]
            missing = float(fdict.get("/FontDescriptor", {}).get("/MissingWidth", 0)) if sub != "/Type3" else 0.0
            return Font(key, False, widths, missing, scale)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None
    return None


def _codes(font: Font, data: bytes) -> list[bytes]:
    if font.two_bytes:
        if len(data) % 2:
            raise ValueError
        return [data[i:i + 2] for i in range(0, len(data), 2)]
    return [data[i:i + 1] for i in range(len(data))]


def parse_page(page) -> tuple[list, list[Show]]:
    """Opérations du flux de contenu et opérations d'affichage, avec l'état du texte de chacune."""
    import pikepdf

    ops = list(pikepdf.parse_content_stream(page))
    res = page.obj.get("/Resources", {})
    fonts = res.get("/Font", {})
    cache: dict = {}
    # état du texte (sauvegardé par q/Q) : police, corps, Tc, Tw, Tz, Tr
    state = [None, 0.0, 0.0, 0.0, 100.0, 0]
    stack: list[list] = []
    marked: list[bool] = []  # contenu marqué : porte-t-il un /ActualText ?
    shows: list[Show] = []
    for k, (operands, op) in enumerate(ops):
        o = str(op)
        if o == "q":
            stack.append(list(state))
        elif o == "Q" and stack:
            state = stack.pop()
        elif o == "Tf":
            name = operands[0]
            fd = fonts.get(name) if isinstance(name, pikepdf.Name) else None
            if fd is None:
                state[0] = None
            else:
                if fd.objgen not in cache:
                    cache[fd.objgen] = _font(fd)
                state[0] = cache[fd.objgen] or False
            state[1] = float(operands[1])
        elif o == "Tc":
            state[2] = float(operands[0])
        elif o == "Tw":
            state[3] = float(operands[0])
        elif o == "Tz":
            state[4] = float(operands[0])
        elif o == "Tr":
            state[5] = int(operands[0])
        elif o == "BDC":
            props = operands[1] if len(operands) > 1 else None
            if isinstance(props, pikepdf.Name):
                props = res.get("/Properties", {}).get(props)
            marked.append(isinstance(props, pikepdf.Dictionary) and "/ActualText" in props)
        elif o == "BMC":
            marked.append(False)
        elif o == "EMC" and marked:
            marked.pop()
        elif o in SHOW_OPS:
            if o == '"':
                state[3], state[2] = float(operands[0]), float(operands[1])
            font = state[0] or None
            why = ""
            if font is None:
                why = "police non prise en charge"
            elif state[5] not in (0, 1, 2):
                why = "texte invisible ou de détourage"
            elif any(marked):
                why = "texte de remplacement balisé (ActualText)"
            elif state[1] <= 0:
                why = "corps de police non pris en charge"
            sh = Show(k, font, state[1], state[2], state[3], state[4], why)
            items = list(operands[0]) if o == "TJ" else [operands[-1]]
            kern = 0.0
            for e, it in enumerate(items):
                if isinstance(it, pikepdf.String):
                    if font is not None:
                        try:
                            codes = _codes(font, bytes(it))
                        except ValueError:
                            sh.editable = "chaîne mal formée"
                            codes = []
                        for c in codes:
                            if kern:
                                sh.kerns[len(sh.glyphs)] = kern
                                kern = 0.0
                            sh.glyphs.append((e, c))
                else:
                    try:
                        kern += float(it)
                    except (TypeError, ValueError):
                        sh.editable = "opérande inattendu"
            shows.append(sh)
    return ops, shows


def link_chars(pdf_page, shows: list[Show]) -> None:
    """Relie chaque glyphe à son caractère pdfium (une opération = un objet texte pdfium)."""
    from pypdfium2 import raw

    objs = []
    for i in range(raw.FPDFPage_CountObjects(pdf_page.raw)):
        ob = raw.FPDFPage_GetObject(pdf_page.raw, i)
        if raw.FPDFPageObj_GetType(ob) == raw.FPDF_PAGEOBJ_TEXT:
            objs.append(ctypes.cast(ob, ctypes.c_void_p).value)
    if len(objs) != len(shows):
        for sh in shows:
            sh.editable = sh.editable or "structure de page non reconnue"
        return
    tp = pdf_page.get_textpage()
    try:
        per: dict[int, list[int]] = {}
        for i in range(tp.count_chars()):
            if raw.FPDFText_IsGenerated(tp.raw, i):
                continue
            ob = ctypes.cast(raw.FPDFText_GetTextObject(tp.raw, i), ctypes.c_void_p).value
            per.setdefault(ob, []).append(i)
    finally:
        tp.close()
    for sh, ob in zip(shows, objs, strict=True):
        idx = per.get(ob, [])
        if len(idx) == len(sh.glyphs):
            sh.chars = idx
        elif not sh.editable:
            sh.editable = "glyphes et caractères non appariés"


@dataclass
class CodeMap:
    """Caractère de chaque code, par police, appris de tout le document."""

    to_char: dict[tuple, str] = field(default_factory=dict)
    conflicts: set[tuple] = field(default_factory=set)

    def learn(self, font: Font, code: bytes, ch: str) -> None:
        k = (font.key, code)
        old = self.to_char.setdefault(k, ch)
        if old != ch:
            self.conflicts.add(k)

    def inverse(self) -> dict[tuple, bytes]:
        inv: dict[tuple, bytes] = {}
        for (fk, code), ch in self.to_char.items():
            if (fk, code) not in self.conflicts:
                inv.setdefault((fk, ch), code)
        return inv


@dataclass
class Plan:
    show: int
    first: int  # premier glyphe remplacé
    last: int  # dernier glyphe remplacé (inclus)
    codes: list[bytes]
    text: str
    hscale: float | None  # Tz à appliquer au texte de remplacement, ou None
    shift: float  # décalage TJ (millièmes) après le texte de remplacement
    suggestion_id: str
    spread: dict[int, float] = field(default_factory=dict)  # glyphe espace -> décalage TJ ajouté après lui
    moved: float = 0.0  # déplacement horizontal maximal des autres glyphes de l'opération (en corps)
    delta: float = 0.0  # allongement du passage (unités de texte)


def _advance(sh: Show, code: bytes) -> float:
    font = sh.font
    assert font is not None
    w = font.width(code) * sh.size + sh.char_space
    if not font.two_bytes and code == b" ":
        w += sh.word_space
    return w


def _spread(sh: Show, spaces: list[int], delta: float) -> dict[int, float] | None:
    """Décalages TJ répartissant ``delta`` sur les espaces, si chacun reste dans les limites admises."""
    if not spaces:
        return None
    per = delta / len(spaces)
    for g in spaces:
        w = _advance(sh, sh.glyphs[g][1])
        if (per > 0 and per > SPACE_SHRINK * w) or (per < 0 and -per > SPACE_GROW * w):
            return None
    kern = round(per * 1000 / sh.size, 3)
    return {g: kern for g in spaces}


def joint(sh: Show, plans: list[Plan], tp) -> list[Plan] | None:
    """Plusieurs corrections dans une même opération : écart total réparti sur ses autres espaces."""
    from dataclasses import replace

    inside = {g for p in plans for g in range(p.first, p.last + 1)}
    start = min(p.first for p in plans)  # le début de la ligne, avant le premier passage, ne bouge pas
    spaces = [g for g in range(start, len(sh.glyphs)) if g not in inside and _unicode(tp, sh.chars[g]) == " "]
    total = sum(p.delta for p in plans)
    spread = _spread(sh, spaces, total)
    if spread is None:
        return None
    moved = sum(abs(p.delta) for p in plans) / sh.size * sh.hscale / 100
    return [replace(p, hscale=None, shift=0.0, spread=spread if k == 0 else {}, moved=moved)
            for k, p in enumerate(plans)]


def _unicode(tp, i: int) -> str:
    from pypdfium2 import raw

    cp = raw.FPDFText_GetUnicode(tp.raw, i)
    return chr(cp) if 0 < cp < 0x110000 and not 0xD800 <= cp < 0xE000 else "�"


def plan(shows: list[Show], where: dict[int, tuple[int, int]], chars: list[int], original: str,
         replacement: str, codemap: CodeMap, inverse: dict, tp, suggestion_id: str, spread: bool = True) -> Plan:
    """Prépare le remplacement des caractères pdfium ``chars`` (indices dans la page) par ``replacement``.

    ``original`` est le texte analysé correspondant ; lève ``Unsupported`` avec le motif."""
    from .pdf_adapter import LIGATURES

    if not chars:
        raise Unsupported("emplacement introuvable")
    places = [where.get(c) for c in chars]
    if any(p is None for p in places):
        raise Unsupported("texte non relié au contenu de la page")
    sidx = {p[0] for p in places}  # type: ignore[index]
    if len(sidx) != 1:
        raise Unsupported("passage réparti sur plusieurs opérations de texte")
    s = sidx.pop()
    sh = shows[s]
    if sh.editable:
        raise Unsupported(sh.editable)
    gl = [p[1] for p in places]  # type: ignore[index]
    if gl != list(range(gl[0], gl[0] + len(gl))):
        raise Unsupported("passage discontinu dans la page")
    shown = "".join(LIGATURES.get(_unicode(tp, c), _unicode(tp, c)) for c in chars)
    if shown != original:
        raise Unsupported("texte du passage différent du texte analysé")
    font = sh.font
    assert font is not None
    if any((font.key, code) in codemap.conflicts for _, code in sh.glyphs[gl[0]:gl[-1] + 1]):
        raise Unsupported("codage de la police ambigu")
    codes: list[bytes] = []
    for ch in replacement:
        code = inverse.get((font.key, ch))
        if code is None:
            raise Unsupported("caractère absent de la police incorporée")
        codes.append(code)

    def advance(code: bytes) -> float:
        return _advance(sh, code)

    old = sum(advance(c) for _, c in sh.glyphs[gl[0]:gl[-1] + 1])
    old -= sum(sh.kerns.get(g, 0.0) for g in range(gl[0] + 1, gl[-1] + 1)) / 1000 * sh.size
    new = sum(advance(c) for c in codes)
    if old <= 0:
        raise Unsupported("largeur du passage inconnue")
    delta = new - old
    if abs(delta) < 1e-6:
        return Plan(s, gl[0], gl[-1], codes, replacement, None, 0.0, suggestion_id, delta=0.0)
    # Mise en page soignée : l'écart est réparti sur les espaces de la même opération (après le passage,
    # sinon avant), comme une justification ; la fin de l'opération ne bouge pas.
    if spread:
        for side in (range(gl[-1] + 1, len(sh.glyphs)), range(gl[0])):
            spaces = [g for g in side if _unicode(tp, sh.chars[g]) == " "]
            if not spaces:
                continue
            sp = _spread(sh, spaces, delta)
            if sp is not None:
                return Plan(s, gl[0], gl[-1], codes, replacement, None, 0.0, suggestion_id,
                            spread=sp, moved=abs(delta) / sh.size * sh.hscale / 100, delta=delta)
            break
    hscale = None
    if new > old * (1 + 1e-6):
        if new * MAX_SHRINK > old:
            raise Unsupported("texte de remplacement trop long pour la place disponible")
        hscale = sh.hscale * old / new
        shift = 0.0
        return Plan(s, gl[0], gl[-1], codes, replacement, hscale, shift, suggestion_id, delta=delta)
    else:
        gap = old - new
        if gap > MAX_GAP * sh.size:
            raise Unsupported("texte de remplacement trop court : la ligne garderait un blanc visible")
        shift = -gap * 1000 / sh.size
    return Plan(s, gl[0], gl[-1], codes, replacement, hscale, shift, suggestion_id, delta=delta)


def rewrite(ops: list, shows: list[Show], plans: list[Plan]) -> list:
    """Nouvelle liste d'opérations : chaque opération concernée est découpée autour des remplacements."""
    import pikepdf

    by_show: dict[int, list[Plan]] = {}
    for p in plans:
        by_show.setdefault(p.show, []).append(p)
    replace: dict[int, list] = {}
    for s, lst in by_show.items():
        sh = shows[s]
        operands, op = ops[sh.op]
        o = str(op)
        lst.sort(key=lambda p: p.first)
        out: list = []
        if o == "'":
            out.append(([], pikepdf.Operator("T*")))
        elif o == '"':
            out += [([operands[0]], pikepdf.Operator("Tw")), ([operands[1]], pikepdf.Operator("Tc")),
                    ([], pikepdf.Operator("T*"))]
        # Suite d'éléments : glyphes (code) et décalages, dans l'ordre d'origine.
        items = list(operands[0]) if o == "TJ" else [operands[-1]]
        extra = {g: k for p in lst for g, k in p.spread.items()}
        seq: list[tuple[str, object]] = []
        g = 0
        for it in items:
            if isinstance(it, pikepdf.String):
                for code in _codes(sh.font, bytes(it)):  # type: ignore[arg-type]
                    seq.append(("g", (g, code)))
                    if g in extra:
                        seq.append(("k", extra[g]))
                    g += 1
            else:
                seq.append(("k", it))

        def flush(buf: list, out: list = out) -> None:
            arr: list = []
            for kind, v in buf:
                if kind == "g":
                    if arr and isinstance(arr[-1], bytes):
                        arr[-1] += v[1]  # type: ignore[index]
                    else:
                        arr.append(v[1])  # type: ignore[index]
                else:
                    arr.append(v)
            if any(isinstance(a, bytes) for a in arr):
                out.append(([pikepdf.Array([pikepdf.String(a) if isinstance(a, bytes) else a for a in arr])],
                            pikepdf.Operator("TJ")))
            elif arr:
                out.append(([pikepdf.Array(arr)], pikepdf.Operator("TJ")))

        buf: list = []
        pi = 0
        i = 0
        while i < len(seq):
            kind, v = seq[i]
            p = lst[pi] if pi < len(lst) else None
            if p is not None and kind == "g" and v[0] == p.first:  # type: ignore[index]
                flush(buf)
                buf = []
                rep = pikepdf.String(b"".join(p.codes))
                if p.hscale is not None:
                    out.append(([round(p.hscale, 4)], pikepdf.Operator("Tz")))
                    out.append(([pikepdf.Array([rep])], pikepdf.Operator("TJ")))
                    out.append(([sh.hscale], pikepdf.Operator("Tz")))
                else:
                    arr = [rep] if p.codes else []
                    if p.shift:
                        arr.append(round(p.shift, 3))
                    if arr:
                        out.append(([pikepdf.Array(arr)], pikepdf.Operator("TJ")))
                # sauter les glyphes remplacés et les décalages internes (comptés dans la largeur d'origine)
                while i < len(seq):
                    kind_i, v_i = seq[i]
                    i += 1
                    if kind_i == "g" and v_i[0] == p.last:  # type: ignore[index]
                        break
                pi += 1
                continue
            buf.append((kind, v))
            i += 1
        flush(buf)
        replace[sh.op] = out
    new_ops: list = []
    for k, item in enumerate(ops):
        if k in replace:
            new_ops += replace[k]
        else:
            new_ops.append(item)
    return new_ops


def page_snapshot(pdf_page) -> list[tuple[str, float, float, float]]:
    """Caractères non générés de la page : caractère, origine, corps (contrôle après réécriture)."""
    from pypdfium2 import raw

    tp = pdf_page.get_textpage()
    try:
        out = []
        x, y = ctypes.c_double(), ctypes.c_double()
        for i in range(tp.count_chars()):
            if raw.FPDFText_IsGenerated(tp.raw, i):
                continue
            raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(x), ctypes.byref(y))
            out.append((_unicode(tp, i), x.value, y.value, raw.FPDFText_GetFontSize(tp.raw, i)))
        return out
    finally:
        tp.close()


def check(before: list[tuple[str, float, float, float]], after: list[tuple[str, float, float, float]],
          replaced: list[tuple[int, int, str]], movable: dict[int, float]) -> bool:
    """Le texte après réécriture est celui attendu et les autres caractères n'ont pas bougé.

    ``replaced`` : (premier rang, dernier rang remplacé, texte de remplacement), rangs dans ``before`` ;
    ``movable`` : rang -> déplacement horizontal admis (en corps) pour les caractères d'une ligne dont
    les espaces ont été ajustés ; tous les autres doivent être restés exactement à leur place."""
    expected: list[tuple[int, tuple] | str] = []
    pos = 0
    for a, b, t in sorted(replaced):
        expected += list(enumerate(before))[pos:a]
        expected += list(t)
        pos = b + 1
    expected += list(enumerate(before))[pos:]
    if len(expected) != len(after):
        return False
    for e, (ch, x, y, _) in zip(expected, after, strict=True):
        if isinstance(e, str):
            if e != ch:
                return False
            continue
        rank, (c0, x0, y0, size) = e
        allowed = movable.get(rank, 0.0) * size + POS_TOLERANCE
        if c0 != ch or abs(x0 - x) > allowed or abs(y0 - y) > POS_TOLERANCE:
            return False
    return True


@dataclass
class Candidate:
    page: int
    chars: list[int]  # indices pdfium dans la page
    original: str
    replacement: str
    suggestion_id: str


def apply_direct(pdf, src, candidates: list[Candidate], scratch) -> dict[str, str]:
    """Remplace dans ``pdf`` (pikepdf, ouvert sur ``src``) le texte des corrections fiables.

    Renvoie, pour chaque suggestion, ``""`` si le texte a été remplacé, sinon le motif. Les pages
    qui ne passent pas le contrôle de relecture sont rétablies telles quelles."""
    import pikepdf
    import pypdfium2 as pdfium

    result: dict[str, str] = {c.suggestion_id: "" for c in candidates}
    pages = sorted({c.page for c in candidates})
    doc = pdfium.PdfDocument(str(src))
    parsed: dict[int, tuple[list, list[Show]]] = {}
    codemap = CodeMap()
    snapshots: dict[int, list] = {}
    try:
        # Codes appris de tout le document (un caractère absent d'une page peut figurer sur une autre).
        for p in range(len(pdf.pages)):
            page = pdf.pages[p]
            try:
                ops, shows = parse_page(page)
            except (pikepdf.PdfError, ValueError, TypeError):
                if p in pages:
                    parsed[p] = ([], [])
                continue
            pp = doc[p]
            try:
                link_chars(pp, shows)
                tp = pp.get_textpage()
                try:
                    for sh in shows:
                        if sh.font is None or not sh.chars:
                            continue
                        for (_, code), ci in zip(sh.glyphs, sh.chars, strict=True):
                            codemap.learn(sh.font, code, _unicode(tp, ci))
                finally:
                    tp.close()
                if p in pages:
                    parsed[p] = (ops, shows)
                    snapshots[p] = page_snapshot(pp)
            finally:
                pp.close()
        inverse = codemap.inverse()
        originals: dict[int, object] = {}
        expected: dict[int, tuple[list[tuple[int, int, str]], dict[int, float]]] = {}
        for p in pages:
            ops, shows = parsed.get(p, ([], []))
            todo = [c for c in candidates if c.page == p]
            if not shows:
                for c in todo:
                    result[c.suggestion_id] = "contenu de la page illisible"
                continue
            where = {ci: (s, g) for s, sh in enumerate(shows) for g, ci in enumerate(sh.chars)}
            pp = doc[p]
            tp = pp.get_textpage()
            from pypdfium2 import raw

            rank: dict[int, int] = {}
            for i in range(tp.count_chars()):
                if not raw.FPDFText_IsGenerated(tp.raw, i):
                    rank[i] = len(rank)
            plans: list[tuple[Candidate, Plan]] = []
            used: set[tuple[int, int]] = set()
            try:
                for c in todo:
                    try:
                        pl = plan(shows, where, c.chars, c.original, c.replacement, codemap, inverse, tp,
                                  c.suggestion_id)
                    except Unsupported as exc:
                        result[c.suggestion_id] = str(exc)
                        continue
                    glyphs = {(pl.show, g) for g in range(pl.first, pl.last + 1)}
                    if glyphs & used:
                        result[c.suggestion_id] = "passage déjà modifié par une autre correction"
                        continue
                    used |= glyphs
                    plans.append((c, pl))
                # Plusieurs corrections dans une même opération : écart total réparti sur ses espaces,
                # sinon chaque passage garde sa place exacte (sans répartition).
                per_show: dict[int, list[tuple[Candidate, Plan]]] = {}
                for c, pl in plans:
                    per_show.setdefault(pl.show, []).append((c, pl))
                final: list[tuple[Candidate, Plan]] = []
                for sidx, group in per_show.items():
                    if len(group) == 1:
                        final += group
                        continue
                    together = joint(shows[sidx], [pl for _, pl in group], tp)
                    if together is not None:
                        final += list(zip([c for c, _ in group], together, strict=True))
                        continue
                    for c, pl in group:
                        if pl.spread:
                            try:
                                pl = plan(shows, where, c.chars, c.original, c.replacement, codemap, inverse, tp,
                                          c.suggestion_id, spread=False)
                            except Unsupported as exc:
                                result[c.suggestion_id] = str(exc)
                                continue
                        final.append((c, pl))
            finally:
                tp.close()
                pp.close()
            if not final:
                continue
            spans = [(rank[min(c.chars)], rank[max(c.chars)], c.replacement) for c, _ in final]
            movable: dict[int, float] = {}
            for _, pl in final:
                if pl.moved:
                    for ci in shows[pl.show].chars:
                        movable[rank[ci]] = max(movable.get(rank[ci], 0.0), pl.moved)
            page = pdf.pages[p]
            originals[p] = page.obj.get("/Contents")
            new_ops = rewrite(ops, shows, [pl for _, pl in final])
            page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new_ops))
            expected[p] = (spans, movable)
        if not expected:
            return result
        # Relecture du résultat par pdfium : texte attendu, autres caractères immobiles.
        tmp = scratch / "pdf-direct-controle.pdf"
        pdf.save(tmp)
        check_doc = pdfium.PdfDocument(str(tmp))
        try:
            for p, (spans, movable) in expected.items():
                cp = check_doc[p]
                try:
                    ok = check(snapshots[p], page_snapshot(cp), spans, movable)
                finally:
                    cp.close()
                if not ok:
                    pdf.pages[p].obj["/Contents"] = originals[p]
                    for c in candidates:
                        if c.page == p and result[c.suggestion_id] == "":
                            result[c.suggestion_id] = "contrôle après réécriture non concluant"
        finally:
            check_doc.close()
            tmp.unlink(missing_ok=True)
        return result
    finally:
        doc.close()
