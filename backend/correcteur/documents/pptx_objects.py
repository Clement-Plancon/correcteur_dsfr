"""PowerPoint : objets textuels au-delà des zones de texte (graphiques, SmartArt, masques) et
estimation des débordements après correction.

- **Graphiques** (``ppt/charts/chartN.xml``) : titres et textes enrichis (``c:rich``) corrigés
  comme des paragraphes ; noms de séries et catégories (``c:strCache``) corrigés à la fois dans
  le cache affiché et dans la cellule correspondante du classeur incorporé (sinon PowerPoint
  rétablirait l'ancien texte à la prochaine modification des données). Une étiquette dont la
  cellule est introuvable ou différente du cache n'est pas modifiable.
- **SmartArt** : le texte est lu dans le modèle de données (``ppt/diagrams/dataN.xml``) ; une
  correction est reportée dans le dessin mis en cache (``drawingN.xml``, affiché par les autres
  logiciels), sur le paragraphe de même texte de la forme associée. Si le dessin ne contient pas
  ce texte, la correction n'est pas appliquée.
- **Masques et dispositions** : zones de texte fixes (hors espaces réservés, dont le texte n'est
  qu'une invite jamais affichée) des modèles utilisés par la présentation.
- **Débordement** : estimation du nombre de lignes avant et après correction, à partir de la
  largeur de la zone, de ses marges, du corps et de la police du texte. La police de chaque
  paragraphe (explicite, héritée du modèle ou du thème de la présentation) est mesurée avec une
  police **métriquement compatible** installée dans l'image (Liberation pour Arial, Helvetica,
  Times New Roman et Courier New ; Carlito pour Calibri ; Caladea pour Cambria), en gras si le
  texte l'est ; une police inconnue est mesurée avec Liberation Sans, et la police intégrée à
  Pillow sert en dernier recours (aucune ressource externe). Une alerte n'est émise que si la
  correction ajoute des lignes et que le texte dépasse alors la hauteur de la zone sans
  ajustement automatique.
"""

from __future__ import annotations

import posixpath
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from .package import Package

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"
C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
DGM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
DSP = "http://schemas.microsoft.com/office/drawing/2008/diagram"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
EMU_PER_PT = 12700


def q(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


def rels_by_id(pkg: Package, part: str) -> dict[str, tuple[str, str, bool]]:
    """Relations d'une partie : identifiant -> (type, cible absolue, externe)."""
    d, base = posixpath.split(part)
    rel = posixpath.join(d, "_rels", base + ".rels")
    out: dict[str, tuple[str, str, bool]] = {}
    if not pkg.has(rel):
        return out
    for el in pkg.xml(rel).getroot():
        tgt = el.get("Target", "")
        external = el.get("TargetMode") == "External"
        full = tgt if external else posixpath.normpath(tgt.lstrip("/") if tgt.startswith("/")
                                                      else posixpath.join(d, tgt))
        out[el.get("Id", "")] = (el.get("Type", ""), full, external)
    return out


# --------------------------------------------------------------------------- graphiques


@dataclass
class ChartLabel:
    """Étiquette textuelle d'un graphique (nom de série ou catégorie), éventuellement répétée."""

    nodes: list[etree._Element]  # éléments c:v portant le texte (mêmes cellule et texte)
    kind: str  # « nom de série » | « catégorie »
    sheet: str | None = None
    cell: str | None = None
    literal: bool = False
    editable: bool = True
    reason: str = ""

    @property
    def text(self) -> str:
        return self.nodes[0].text or ""


_REF = re.compile(r"^'?(?P<sheet>(?:[^'!]|'')+)'?!\$?(?P<c1>[A-Z]{1,3})\$?(?P<r1>\d+)"
                  r"(?::\$?(?P<c2>[A-Z]{1,3})\$?(?P<r2>\d+))?$")


def _col_num(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n


def _col_name(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def cell_of(formula: str, idx: int) -> tuple[str, str] | None:
    """Feuille et cellule du point ``idx`` d'une plage simple (une ligne ou une colonne)."""
    m = _REF.match(formula.strip())
    if not m:
        return None
    sheet = m["sheet"].replace("''", "'")
    c1, r1 = _col_num(m["c1"]), int(m["r1"])
    c2, r2 = (_col_num(m["c2"]), int(m["r2"])) if m["c2"] else (c1, r1)
    if c1 == c2:
        row = r1 + idx
        return (sheet, f"{_col_name(c1)}{row}") if row <= r2 else None
    if r1 == r2:
        col = c1 + idx
        return (sheet, f"{_col_name(col)}{r1}") if col <= c2 else None
    return None


def chart_labels(root: etree._Element) -> list[ChartLabel]:
    """Noms de séries et catégories textuelles d'un graphique, regroupés par cellule."""
    out: list[ChartLabel] = []
    by_cell: dict[tuple[str, str], ChartLabel] = {}
    for holder in root.iter(q(C, "tx"), q(C, "cat")):
        kind = "nom de série" if holder.tag == q(C, "tx") else "catégorie"
        if holder.tag == q(C, "tx") and holder.getparent() is not None and holder.getparent().tag != q(C, "ser"):
            continue  # titre (texte enrichi, traité comme paragraphe)
        ref = holder.find(q(C, "strRef"))
        lit = holder.find(q(C, "strLit"))
        if ref is not None:
            f = ref.findtext(q(C, "f")) or ""
            cache = ref.find(q(C, "strCache"))
            for pt in (cache.iter(q(C, "pt")) if cache is not None else []):
                v = pt.find(q(C, "v"))
                if v is None or not (v.text or "").strip():
                    continue
                loc = cell_of(f, int(pt.get("idx", "0")))
                if loc is None:
                    out.append(ChartLabel([v], kind, editable=False, reason="plage de cellules non reconnue"))
                    continue
                lab = by_cell.get(loc)
                if lab is None:
                    lab = by_cell[loc] = ChartLabel([v], kind, loc[0], loc[1])
                    out.append(lab)
                elif (v.text or "") == lab.text:
                    lab.nodes.append(v)
                else:
                    lab.editable, lab.reason = False, "valeurs en cache incohérentes"
        elif lit is not None:
            for pt in lit.iter(q(C, "pt")):
                v = pt.find(q(C, "v"))
                if v is not None and (v.text or "").strip():
                    out.append(ChartLabel([v], kind, literal=True))
    return out


def chart_workbook(pkg: Package, chart: str) -> tuple[str | None, str]:
    """Classeur incorporé d'un graphique (partie du paquet) ou motif de son absence."""
    root = pkg.xml(chart).getroot()
    ext = root.find(q(C, "externalData"))
    if ext is None:
        return None, "données du graphique sans classeur"
    rel = rels_by_id(pkg, chart).get(ext.get(q(RNS, "id"), ""))
    if rel is None:
        return None, "classeur du graphique introuvable"
    if rel[2]:
        return None, "classeur du graphique externe (lien vers un autre fichier)"
    if not pkg.has(rel[1]) or not rel[1].lower().endswith(".xlsx"):
        return None, "classeur du graphique dans un format non pris en charge"
    return rel[1], ""


class Workbooks:
    """Classeurs incorporés corrigés au fil de l'export (une copie temporaire par classeur)."""

    def __init__(self, pkg: Package) -> None:
        self.pkg = pkg
        self.tmp = tempfile.TemporaryDirectory(prefix="classeurs-")
        self.files: dict[str, Path] = {}
        self.cells: dict[str, dict[tuple[str, str], dict]] = {}
        self.changed: set[str] = set()

    def segments(self, part: str) -> dict[tuple[str, str], dict]:
        """Cellules de texte du classeur : (feuille, cellule) -> segment."""
        if part not in self.cells:
            from dataclasses import asdict

            from .xlsx_adapter import XlsxAdapter

            if part not in self.files:  # copie de travail créée une fois, puis corrigée sur place
                path = Path(self.tmp.name) / f"{len(self.files)}.xlsx"
                path.write_bytes(self.pkg.read(part))
                self.files[part] = path
            path = self.files[part]
            out: dict[tuple[str, str], dict] = {}
            try:
                ex = XlsxAdapter().extract(path)
            except Exception:  # noqa: BLE001 - classeur incorporé illisible : étiquettes non modifiables
                ex = None
            for seg in ex.segments if ex else []:
                m = re.match(r"^Feuille « (.*) »", seg.group_label or "")
                if m:
                    out[(m.group(1), seg.meta["cell"])] = asdict(seg)
            self.cells[part] = out
        return self.cells[part]

    def apply(self, part: str, sheet: str, cell: str, edits: list) -> bool:
        """Applique ``edits`` à la cellule ; le classeur corrigé remplace la copie temporaire."""
        from .xlsx_adapter import XlsxAdapter

        seg = self.segments(part).get((sheet, cell))
        if seg is None:
            return False
        src = self.files[part]
        out = src.with_name(src.stem + "-c.xlsx")
        rep = XlsxAdapter().apply(src, {seg["id"]: edits}, out, {seg["id"]: seg})
        if len(rep.applied) != len(edits):
            return False
        out.replace(src)
        self.changed.add(part)
        # Le segment de la cellule change : relu à la prochaine demande.
        del self.cells[part]
        self.segments(part)
        return True

    def payloads(self) -> dict[str, bytes]:
        return {part: self.files[part].read_bytes() for part in self.changed}

    def close(self) -> None:
        self.tmp.cleanup()


# --------------------------------------------------------------------------- SmartArt


def diagram_parts(pkg: Package, slide: str, frame: etree._Element) -> tuple[str | None, str | None]:
    """Parties de données et de dessin d'un SmartArt placé sur une diapositive."""
    ids = frame.find(f".//{q(DGM, 'relIds')}")
    if ids is None:
        return None, None
    rels = rels_by_id(pkg, slide)
    dm = rels.get(ids.get(q(RNS, "dm"), ""))
    data = dm[1] if dm and not dm[2] and pkg.has(dm[1]) else None
    drawing = None
    if data:
        ext = pkg.xml(data).getroot().find(f".//{{{DSP}}}dataModelExt")
        rel = rels.get(ext.get("relId", "")) if ext is not None else None
        if rel and not rel[2] and pkg.has(rel[1]):
            drawing = rel[1]
    return data, drawing


def diagram_paragraphs(root: etree._Element) -> list[tuple[int, etree._Element]]:
    """Paragraphes des points de données (hors points de présentation et liaisons), avec leur rang
    parmi tous les paragraphes de la partie."""
    out = []
    for k, p in enumerate(root.iter(q(A, "p"))):
        pt = next((x for x in p.iterancestors(q(DGM, "pt"))), None)
        if pt is None or pt.get("type", "node") not in ("node", "asst"):
            continue
        out.append((k, p))
    return out


def drawing_paragraph(data_root: etree._Element, drawing_root: etree._Element, p: etree._Element,
                      text: str, used: set[int]) -> etree._Element | None:
    """Paragraphe du dessin mis en cache qui affiche ``p`` (même point, même texte) ; ``used`` : rangs des
    paragraphes du dessin déjà attribués."""
    pt = next((x for x in p.iterancestors(q(DGM, "pt"))), None)
    if pt is None:
        return None
    model = pt.get("modelId")
    ids = {model}
    for other in data_root.iter(q(DGM, "pt")):
        pr = other.find(q(DGM, "prSet"))
        if pr is not None and pr.get("presAssocID") == model:
            ids.add(other.get("modelId"))
    from .pptx_adapter import make_para

    rank = {dp: k for k, dp in enumerate(drawing_root.iter(q(A, "p")))}
    for sp in drawing_root.iter(q(DSP, "sp")):
        if sp.get("modelId") not in ids:
            continue
        for dp in sp.iter(q(A, "p")):
            if rank[dp] not in used and make_para(dp).text == text:
                used.add(rank[dp])
                return dp
    return None


# --------------------------------------------------------------------------- masques et dispositions


def templates(pkg: Package, slides: list[str]) -> list[str]:
    """Dispositions puis masques utilisés par les diapositives, dans l'ordre de première utilisation."""
    layouts: list[str] = []
    masters: list[str] = []
    for s in slides:
        for rid, (ty, tgt, ext) in rels_by_id(pkg, s).items():
            del rid
            if ty == REL + "slideLayout" and not ext and pkg.has(tgt) and tgt not in layouts:
                layouts.append(tgt)
    for lay in layouts:
        for ty, tgt, ext in rels_by_id(pkg, lay).values():
            if ty == REL + "slideMaster" and not ext and pkg.has(tgt) and tgt not in masters:
                masters.append(tgt)
    return layouts + masters


def fixed_text(p: etree._Element) -> bool:
    """Paragraphe d'une zone de texte fixe d'un modèle (pas un espace réservé)."""
    sp = next((x for x in p.iterancestors(q(PNS, "sp"))), None)
    return sp is not None and sp.find(f".//{q(PNS, 'ph')}") is None


def template_name(pkg: Package, part: str) -> str:
    root = pkg.xml(part).getroot()
    csld = root.find(q(PNS, "cSld"))
    name = csld.get("name", "") if csld is not None else ""
    kind = "Masque" if "slideMaster" in part else "Disposition"
    return f"{kind} « {name} »" if name else kind


# --------------------------------------------------------------------------- débordement


@dataclass
class Box:
    width: float  # points, marges déduites
    height: float
    autofit: str  # "" | "norm" | "shape"
    wrap: bool = True
    sizes: list[float] = field(default_factory=list)


def _xfrm(el: etree._Element | None) -> tuple[float, float] | None:
    if el is None:
        return None
    ext = el.find(q(A, "ext"))
    if ext is None:
        return None
    return int(ext.get("cx", "0")) / EMU_PER_PT, int(ext.get("cy", "0")) / EMU_PER_PT


def _ph_key(sp: etree._Element) -> tuple[str, str] | None:
    ph = sp.find(f".//{q(PNS, 'ph')}")
    if ph is None:
        return None
    return ph.get("type", "body"), ph.get("idx", "")


def _inherited(pkg: Package, part: str, key: tuple[str, str]) -> list[etree._Element]:
    """Formes correspondantes de la disposition puis du masque (héritage des espaces réservés)."""
    chain: list[etree._Element] = []
    cur = part
    for rel_type in ("slideLayout", "slideMaster"):
        nxt = next((t for ty, t, ext in rels_by_id(pkg, cur).values() if ty == REL + rel_type and not ext), None)
        if not nxt or not pkg.has(nxt):
            break
        found = None
        for sp in pkg.xml(nxt).getroot().iter(q(PNS, "sp")):
            k = _ph_key(sp)
            if k is None:
                continue
            if (key[1] and k[1] == key[1]) or (k[0] == key[0] and (not key[1] or not k[1])):
                found = sp
                break
        if found is not None:
            chain.append(found)
        cur = nxt
    return chain


def shape_box(pkg: Package, part: str, sp: etree._Element) -> Box | None:
    """Dimensions utiles d'une forme (héritées de son modèle pour un espace réservé)."""
    key = _ph_key(sp)
    chain = [sp] + (_inherited(pkg, part, key) if key else [])
    size = None
    body = None
    for s in chain:
        if size is None:
            sppr = s.find(q(PNS, "spPr"))
            size = _xfrm(sppr.find(q(A, "xfrm")) if sppr is not None else None)
        if body is None:
            b = s.find(f"{q(PNS, 'txBody')}/{q(A, 'bodyPr')}")
            if b is not None and (len(b) or b.attrib):
                body = b
    if size is None or size[0] <= 0 or size[1] <= 0:
        return None
    # Groupe : dimensions mises à l'échelle du groupe.
    sx = sy = 1.0
    for g in sp.iterancestors(q(PNS, "grpSp")):
        x = g.find(f"{q(PNS, 'grpSpPr')}/{q(A, 'xfrm')}")
        if x is None:
            continue
        ext, chext = x.find(q(A, "ext")), x.find(q(A, "chExt"))
        if ext is not None and chext is not None and int(chext.get("cx", "0")) and int(chext.get("cy", "0")):
            sx *= int(ext.get("cx", "0")) / int(chext.get("cx"))
            sy *= int(ext.get("cy", "0")) / int(chext.get("cy"))
    ins = {"lIns": 91440, "rIns": 91440, "tIns": 45720, "bIns": 45720}
    autofit, wrap = "", True
    if body is not None:
        for k in ins:
            if body.get(k) is not None:
                ins[k] = int(body.get(k))
        wrap = body.get("wrap", "square") != "none"
        if body.find(q(A, "normAutofit")) is not None:
            autofit = "norm"
        elif body.find(q(A, "spAutoFit")) is not None:
            autofit = "shape"
    w = size[0] * sx - (ins["lIns"] + ins["rIns"]) / EMU_PER_PT
    h = size[1] * sy - (ins["tIns"] + ins["bIns"]) / EMU_PER_PT
    return Box(w, h, autofit, wrap) if w > 0 and h > 0 else None


def _default_size(pkg: Package, part: str, sp: etree._Element, lvl: int) -> float:
    """Corps par défaut d'un paragraphe : style de la forme, du modèle, puis du masque (18 pt)."""
    tag = q(A, f"lvl{lvl + 1}pPr")
    key = _ph_key(sp)
    chain = [sp] + (_inherited(pkg, part, key) if key else [])
    for s in chain:
        lst = s.find(f"{q(PNS, 'txBody')}/{q(A, 'lstStyle')}")
        d = lst.find(f"{tag}/{q(A, 'defRPr')}") if lst is not None else None
        if d is not None and d.get("sz"):
            return int(d.get("sz")) / 100
    master = None
    cur = part
    for rel_type in ("slideLayout", "slideMaster"):
        nxt = next((t for ty, t, ext in rels_by_id(pkg, cur).values() if ty == REL + rel_type and not ext), None)
        if not nxt or not pkg.has(nxt):
            break
        cur = nxt
        if rel_type == "slideMaster":
            master = nxt
    if "slideMaster" in part:
        master = part
    if master:
        styles = pkg.xml(master).getroot().find(q(PNS, "txStyles"))
        name = "otherStyle" if key is None else ("titleStyle" if key[0] in ("title", "ctrTitle") else "bodyStyle")
        st = styles.find(q(PNS, name)) if styles is not None else None
        d = st.find(f"{tag}/{q(A, 'defRPr')}") if st is not None else None
        if d is not None and d.get("sz"):
            return int(d.get("sz")) / 100
    return 18.0


_FONTS: dict[tuple[int, str, bool], object] = {}
FONT_DIRS = ("/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2",
             "/usr/share/fonts/truetype/crosextra")
# Polices courantes → police libre aux mêmes métriques (chasse identique caractère par caractère).
METRIC_FONTS = {
    "arial": "LiberationSans", "helvetica": "LiberationSans", "liberation sans": "LiberationSans",
    "arimo": "LiberationSans", "times new roman": "LiberationSerif", "times": "LiberationSerif",
    "liberation serif": "LiberationSerif", "tinos": "LiberationSerif", "courier new": "LiberationMono",
    "courier": "LiberationMono", "liberation mono": "LiberationMono", "cousine": "LiberationMono",
    "calibri": "Carlito", "carlito": "Carlito", "cambria": "Caladea", "caladea": "Caladea",
}


def metric_font(face: str | None) -> str:
    """Famille de mesure (fichier) pour une police nommée dans le document."""
    return METRIC_FONTS.get((face or "").strip().lower(), "LiberationSans")


def _font_file(family: str, bold: bool) -> str | None:
    import os

    name = f"{family}-{'Bold' if bold else 'Regular'}.ttf"
    for d in FONT_DIRS:
        path = os.path.join(d, name)
        if os.path.isfile(path):
            return path
    return None


def _font(size: float, face: str | None = None, bold: bool = False):
    from PIL import ImageFont

    family = metric_font(face) if face is not None else ""
    k = (max(1, round(size)), family, bold)
    if k not in _FONTS:
        path = _font_file(family, bold) if family else None
        _FONTS[k] = ImageFont.truetype(path, size=k[0]) if path else ImageFont.load_default(size=k[0])
    return _FONTS[k]


def _width(text: str, size: float, face: str | None = None, bold: bool = False) -> float:
    return float(_font(size, face, bold).getlength(text))


def text_height(paras: list[tuple], box: Box) -> float:
    """Hauteur estimée (points) d'une suite de paragraphes (texte, corps[, police, gras]) dans ``box``."""
    total = 0.0
    for text, size, *rest in paras:
        face = rest[0] if rest else None
        bold = bool(rest[1]) if len(rest) > 1 else False
        lines = 0
        for chunk in text.split("\n"):
            if not box.wrap:
                lines += 1
                continue
            words = chunk.split(" ")
            cur = 0.0
            n = 1
            space = _width(" ", size, face, bold)
            for w in words:
                ww = _width(w, size, face, bold)
                if cur and cur + space + ww > box.width:
                    n += 1
                    cur = ww
                    while cur > box.width:  # mot plus long que la ligne
                        n += 1
                        cur -= box.width
                else:
                    cur += (space if cur else 0) + ww
            lines += n
        total += lines * size * 1.2
    return total


def _theme_fonts(pkg: Package, part: str) -> dict[str, str]:
    """Polices du thème (« +mj-lt » : titres, « +mn-lt » : corps) de la présentation."""
    cur = part
    master = part if "slideMaster" in part else None
    for rel_type in ("slideLayout", "slideMaster"):
        if master:
            break
        nxt = next((t for ty, t, ext in rels_by_id(pkg, cur).values() if ty == REL + rel_type and not ext), None)
        if not nxt or not pkg.has(nxt):
            break
        cur = nxt
        if rel_type == "slideMaster":
            master = nxt
    theme = next((t for ty, t, ext in rels_by_id(pkg, master).values() if ty == REL + "theme" and not ext),
                 None) if master else None
    out: dict[str, str] = {}
    if theme and pkg.has(theme):
        fs = pkg.xml(theme).getroot().find(f".//{q(A, 'fontScheme')}")
        for key, tag in (("+mj-lt", "majorFont"), ("+mn-lt", "minorFont")):
            lat = fs.find(f"{q(A, tag)}/{q(A, 'latin')}") if fs is not None else None
            if lat is not None and lat.get("typeface"):
                out[key] = lat.get("typeface")
    return out


def _default_font(pkg: Package, part: str, sp: etree._Element, lvl: int) -> tuple[str | None, bool]:
    """Police et graisse par défaut d'un paragraphe : style de la forme, du modèle, puis du masque."""
    tag = q(A, f"lvl{lvl + 1}pPr")
    key = _ph_key(sp)
    chain = [sp] + (_inherited(pkg, part, key) if key else [])
    face, bold = None, None
    for s in chain:
        lst = s.find(f"{q(PNS, 'txBody')}/{q(A, 'lstStyle')}")
        d = lst.find(f"{tag}/{q(A, 'defRPr')}") if lst is not None else None
        if d is None:
            continue
        lat = d.find(q(A, "latin"))
        if face is None and lat is not None and lat.get("typeface"):
            face = lat.get("typeface")
        if bold is None and d.get("b") is not None:
            bold = d.get("b") in ("1", "true")
    if face is None or bold is None:
        master = None
        cur = part
        for rel_type in ("slideLayout", "slideMaster"):
            nxt = next((t for ty, t, ext in rels_by_id(pkg, cur).values() if ty == REL + rel_type and not ext),
                       None)
            if not nxt or not pkg.has(nxt):
                break
            cur = nxt
            if rel_type == "slideMaster":
                master = nxt
        if "slideMaster" in part:
            master = part
        styles = pkg.xml(master).getroot().find(q(PNS, "txStyles")) if master else None
        name = "otherStyle" if key is None else ("titleStyle" if key[0] in ("title", "ctrTitle") else "bodyStyle")
        st = styles.find(q(PNS, name)) if styles is not None else None
        d = st.find(f"{tag}/{q(A, 'defRPr')}") if st is not None else None
        if d is not None:
            lat = d.find(q(A, "latin"))
            if face is None and lat is not None and lat.get("typeface"):
                face = lat.get("typeface")
            if bold is None and d.get("b") is not None:
                bold = d.get("b") in ("1", "true")
    if face is None:
        face = "+mj-lt" if key is not None and key[0] in ("title", "ctrTitle") else "+mn-lt"
    return face, bool(bold)


def shape_paragraphs(pkg: Package, part: str, sp: etree._Element) -> list[tuple[str, float, str | None, bool]]:
    """Texte, corps, police et graisse (estimés) de chaque paragraphe d'une forme."""
    from .pptx_adapter import make_para

    theme = _theme_fonts(pkg, part)
    out = []
    for p in sp.iter(q(A, "p")):
        ppr = p.find(q(A, "pPr"))
        lvl = int(ppr.get("lvl", "0")) if ppr is not None else 0
        rprs = list(p.iter(q(A, "rPr"), q(A, "endParaRPr")))
        sizes = [int(r.get("sz")) / 100 for r in rprs if r.get("sz")]
        size = max(sizes) if sizes else _default_size(pkg, part, sp, min(lvl, 8))
        face, bold = _default_font(pkg, part, sp, min(lvl, 8))
        run_rprs = [r for r in p.iter(q(A, "rPr"))]
        faces = [r.find(q(A, "latin")).get("typeface") for r in run_rprs
                 if r.find(q(A, "latin")) is not None and r.find(q(A, "latin")).get("typeface")]
        if faces:
            face = faces[0]
        bolds = [r.get("b") in ("1", "true") for r in run_rprs if r.get("b") is not None]
        if bolds:
            bold = any(bolds)
        if face and face.startswith("+"):
            face = theme.get(face[:3] + "-lt", theme.get(face))
        out.append((make_para(p).text, size, face or "", bold))
    return out
