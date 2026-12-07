"""Reconnaissance de caractères locale (Tesseract), pour les images et les pages numérisées.

Tesseract (Apache-2.0) est appelé en sous-processus, depuis le sous-processus isolé de
traitement des documents (mêmes limites de ressources), sans aucun accès réseau. L'image
est d'abord décodée et contrôlée par Pillow (taille maximale, « bombes » de pixels),
puis transmise à Tesseract au format PNG sur l'entrée standard.

Les mots reconnus sont convertis en lignes (``Line``) dans un repère « points, origine
en bas à gauche » identique à celui des PDF, ce qui permet de réutiliser la même
reconstitution des paragraphes que pour le texte natif.
"""

from __future__ import annotations

import csv
import io
import math
import os
import re
import shutil
import subprocess
import warnings
from dataclasses import dataclass, field
from functools import cache

from .base import DocumentError

MAX_PIXELS = 60_000_000  # environ 7 700 × 7 700 pixels
MIN_CONFIDENCE = 15.0  # mots en dessous : bruit (taches, bords de page)
OCR_FLAG = 1 << 23
BULLET_LIKE = set("+*•·«»_-~°o■□►>")  # bit marquant, dans un indice de caractère, un caractère issu de l'OCR


@dataclass
class OcrConfig:
    enabled: bool = True
    lang: str = "fra"
    max_pages: int = 50
    dpi: int = 300
    timeout_s: int = 180
    prep: bool = True  # orientation, redressement, contraste
    hybrid: bool = True  # images des pages qui contiennent aussi du texte natif

    @classmethod
    def from_env(cls) -> OcrConfig:
        """Réglages transmis au sous-processus isolé par variables d'environnement."""
        return cls(
            enabled=os.environ.get("OCR_ENABLED", "true").lower() in ("1", "true", "oui", "yes"),
            lang=os.environ.get("OCR_LANG", "fra"),
            max_pages=int(os.environ.get("OCR_MAX_PAGES", "50")),
            dpi=int(os.environ.get("OCR_DPI", "300")),
            timeout_s=int(os.environ.get("OCR_PAGE_TIMEOUT_S", "180")),
            prep=os.environ.get("OCR_PRETRAITEMENT", "true").lower() in ("1", "true", "oui", "yes"),
            hybrid=os.environ.get("OCR_IMAGES", "true").lower() in ("1", "true", "oui", "yes"),
        )


@cache
def available(lang: str = "fra") -> bool:
    """Tesseract est installé et dispose des données de toutes les langues demandées."""
    exe = shutil.which("tesseract")
    if not exe:
        return False
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    langs = {ln.strip() for ln in out.stdout.splitlines()[1:]}
    return all(code in langs for code in lang.split("+"))


@cache
def has_osd() -> bool:
    """Données de détection d'orientation (osd) installées."""
    return available("osd")


@cache
def version() -> str:
    exe = shutil.which("tesseract")
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    first = (out.stdout or out.stderr).splitlines()[:1]
    return first[0].replace("tesseract", "").strip() if first else ""


@dataclass
class Word:
    text: str
    left: int
    top: int
    width: int
    height: int
    conf: float
    key: tuple[int, int, int]  # (bloc, paragraphe, ligne)


@dataclass
class Prep:
    """Prétraitement appliqué à l'image avant la reconnaissance, et moyen de revenir à l'original.

    ``ops`` : rotations successives (angle en degrés, sens anti-horaire, taille avant, taille après),
    telles qu'appliquées par ``Image.rotate(angle, expand=True)``."""

    rotation: int = 0  # quart(s) de tour corrigé(s), en degrés dans le sens horaire (0, 90, 180, 270)
    skew: float = 0.0  # inclinaison corrigée, en degrés
    contrast: str = ""  # "" | "etire" (contraste étiré) | "fond" (fond irrégulier aplani)
    ops: list[tuple[float, int, int, int, int]] = field(default_factory=list)

    def to_original(self, x: float, y: float) -> tuple[float, float]:
        """Point de l'image traitée → point de l'image d'origine (pixels)."""
        for angle, w0, h0, w1, h1 in reversed(self.ops):
            t = math.radians(angle)
            dx, dy = x - w1 / 2, y - h1 / 2
            x = dx * math.cos(t) - dy * math.sin(t) + w0 / 2
            y = dx * math.sin(t) + dy * math.cos(t) + h0 / 2
        return x, y

    def box(self, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        """Rectangle de l'image traitée → rectangle englobant dans l'image d'origine."""
        pts = [self.to_original(x, y) for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def describe(self) -> list[str]:
        out = []
        if self.rotation:
            out.append(f"pivotée de {self.rotation}°")
        if self.skew:
            out.append(f"redressée de {abs(self.skew):.1f}°".replace(".", ","))
        if self.contrast == "etire":
            out.append("contraste renforcé")
        elif self.contrast == "fond":
            out.append("fond irrégulier aplani")
        return out


@dataclass
class OcrPage:
    words: list[Word] = field(default_factory=list)
    width: int = 0  # image traitée
    height: int = 0
    prep: Prep = field(default_factory=Prep)

    @property
    def confidence(self) -> float:
        n = sum(len(w.text) for w in self.words)
        return sum(w.conf * len(w.text) for w in self.words) / n if n else 0.0


def _env() -> dict[str, str]:
    env = {"PATH": "/usr/bin:/bin", "OMP_THREAD_LIMIT": "1", "LANG": "C.UTF-8"}
    if "TESSDATA_PREFIX" in os.environ:
        env["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
    return env


def _png(img, dpi: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", dpi=(dpi, dpi))
    return buf.getvalue()


def _percentile(hist: list[int], q: float) -> int:
    total = sum(hist)
    acc = 0
    for v, n in enumerate(hist):
        acc += n
        if acc >= q * total:
            return v
    return 255


def enhance(img) -> tuple[object, str]:
    """Contraste : fond irrégulier (ombre, jaunissement) aplani, puis contraste étiré si l'image est terne."""
    from PIL import Image, ImageFilter, ImageMath, ImageOps

    kind = ""
    small = img.reduce(max(1, min(img.size) // 120))
    bg = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MaxFilter(5))  # efface le texte
    h = bg.histogram()
    if _percentile(h, 0.95) - _percentile(h, 0.05) > 40:
        full = bg.resize(img.size, Image.Resampling.BILINEAR)
        # Luminosité rapportée au fond local : une ombre ou un jaunissement n'écrase plus le contraste.
        img = ImageMath.lambda_eval(lambda a: a["convert"](a["i"] * 255.0 / (a["b"] + 1.0), "F"),
                                    i=img, b=full).convert("L")  # valeurs bornées à 0–255
        kind = "fond"
    h = img.histogram()
    lo, hi = _percentile(h, 0.01), _percentile(h, 0.99)
    if hi - lo < 160 or kind:
        img = ImageOps.autocontrast(img, cutoff=1)
        kind = kind or "etire"
    return img, kind


def orientation(img, cfg: OcrConfig) -> int:
    """Quart de tour à appliquer dans le sens horaire (détection d'orientation de Tesseract), 0 si incertain."""
    exe = shutil.which("tesseract")
    if not exe or not has_osd():
        return 0
    try:
        out = subprocess.run([exe, "stdin", "stdout", "--psm", "0", "--dpi", str(cfg.dpi)],
                             input=_png(img, cfg.dpi), capture_output=True, timeout=cfg.timeout_s, env=_env(),
                             check=False)
    except subprocess.TimeoutExpired:
        return 0
    text = out.stdout.decode("utf-8", "replace")
    rot = re.search(r"Rotate:\s*(\d+)", text)
    conf = re.search(r"Orientation confidence:\s*([\d.]+)", text)
    if out.returncode != 0 or not rot or not conf or float(conf.group(1)) < 2.0:
        return 0  # trop peu de texte ou détection incertaine
    return int(rot.group(1)) % 360


def _profile_score(ink, angle: float) -> float:
    from PIL import Image

    prof = list(ink.rotate(angle, resample=Image.Resampling.BILINEAR).resize((1, ink.height),
                                                                             Image.Resampling.BOX).tobytes())
    return float(sum((prof[i] - prof[i - 1]) ** 2 for i in range(1, len(prof))))


def skew_angle(img, limit: float = 8.0) -> float:
    """Inclinaison des lignes (degrés, sens anti-horaire à appliquer), par profil de projection :
    l'angle qui rend les lignes les plus nettes (variations maximales d'une rangée à l'autre)."""
    from PIL import ImageOps

    small = img.copy()
    small.thumbnail((900, 900))
    ink = ImageOps.invert(small).point(lambda v: 255 if v > 96 else 0)  # encre en blanc, fond noir
    if not ink.getbbox():
        return 0.0
    base = _profile_score(ink, 0.0)
    best, best_score = 0.0, base
    step = 0.5
    for i in range(int(-limit / step), int(limit / step) + 1):
        sc = _profile_score(ink, i * step)
        if sc > best_score:
            best, best_score = i * step, sc
    center = best
    for i in range(-4, 5):
        a = center + i * 0.1
        sc = _profile_score(ink, a)
        if sc > best_score:
            best, best_score = a, sc
    if abs(best) < 0.3 or best_score < base * 1.05:
        return 0.0
    return round(best, 1)


def prepare(image, cfg: OcrConfig):
    """Image en niveaux de gris prête pour la reconnaissance, et prétraitement appliqué."""
    from PIL import Image

    img = image.convert("L")
    prep = Prep()
    if not cfg.prep:
        return img, prep
    img, prep.contrast = enhance(img)
    rot = orientation(img, cfg)
    if rot:
        w0, h0 = img.size
        img = img.rotate(-rot, expand=True, fillcolor=255)
        prep.rotation = rot
        prep.ops.append((-rot, w0, h0, img.width, img.height))
    angle = skew_angle(img)
    if angle:
        w0, h0 = img.size
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
        prep.skew = angle
        prep.ops.append((angle, w0, h0, img.width, img.height))
    return img, prep


def recognize(image, cfg: OcrConfig) -> OcrPage:
    """Reconnaît le texte d'une image Pillow (déjà contrôlée), après prétraitement si activé."""
    exe = shutil.which("tesseract")
    if not exe:
        raise DocumentError("La reconnaissance de caractères n’est pas disponible sur cette instance.")
    img, prep = prepare(image, cfg)
    try:
        out = subprocess.run(
            [exe, "stdin", "stdout", "-l", cfg.lang, "--psm", "3", "--dpi", str(cfg.dpi), "tsv"],
            input=_png(img, cfg.dpi), capture_output=True, timeout=cfg.timeout_s, env=_env(), check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DocumentError("La reconnaissance de caractères a dépassé le délai autorisé.") from exc
    if out.returncode != 0:
        raise DocumentError("La reconnaissance de caractères a échoué sur une page.")
    page = OcrPage(width=img.width, height=img.height, prep=prep)
    rows = csv.DictReader(io.StringIO(out.stdout.decode("utf-8", "replace")), delimiter="\t",
                          quoting=csv.QUOTE_NONE)
    for row in rows:
        if row.get("level") != "5":
            continue
        text = (row.get("text") or "").strip()
        try:
            conf = float(row["conf"])
        except (KeyError, ValueError):
            continue
        if not text or conf < MIN_CONFIDENCE:
            continue
        page.words.append(Word(
            text=text, left=int(row["left"]), top=int(row["top"]), width=int(row["width"]),
            height=int(row["height"]), conf=conf,
            key=(int(row["block_num"]), int(row["par_num"]), int(row["line_num"])),
        ))
    return page


def open_image(path, max_frames: int):
    """Ouvre une image avec contrôle de taille ; renvoie la liste des pages (TIFF multipage)."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(path)
        frames = []
        for i in range(getattr(img, "n_frames", 1)):
            if i >= max_frames:
                break
            img.seek(i)
            if img.width * img.height > MAX_PIXELS:
                raise DocumentError("Image trop grande pour la reconnaissance de caractères.")
            frames.append(ImageOps.exif_transpose(img.copy()))
        return frames, getattr(img, "n_frames", 1)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise DocumentError("Image trop grande pour la reconnaissance de caractères.") from exc
    except DocumentError:
        raise
    except (OSError, ValueError, SyntaxError) as exc:
        raise DocumentError("Image endommagée ou illisible.") from exc


def prep_note(preps: list[tuple[str, Prep]]) -> str:
    """Phrase décrivant le prétraitement appliqué (``preps`` : (libellé de page, prétraitement))."""
    parts = [f"{label} {', '.join(d)}" if label else ", ".join(d)
             for label, pr in preps if (d := pr.describe())]
    if not parts:
        return ""
    return "Image préparée avant la lecture : " + " ; ".join(parts) + "."


def to_lines(page: OcrPage, scale: float, height_pt: float, base: int, boxes: dict[int, tuple],
             origin: tuple[float, float] = (0.0, 0.0), start: int = 0, region: int | None = None):
    """Convertit les mots reconnus en lignes (repère PDF, en points) ; chaque caractère reçoit un indice
    ``base | OCR_FLAG | n`` et sa boîte, ramenée dans l'image d'origine (avant rotation et redressement),
    est enregistrée dans ``boxes``. Les lignes elles-mêmes restent dans le repère de l'image traitée
    (hauteur ``page.height * scale`` si elle a été pivotée ou redressée).

    ``origin`` : coin inférieur gauche (points) de la zone lue lorsqu'il s'agit d'une partie de page ;
    ``start`` : premier numéro de caractère (plusieurs zones dans une page) ; ``region`` distingue les
    paragraphes de zones différentes."""
    ox, oy = origin
    orig_height = height_pt
    if page.prep.ops:
        height_pt = page.height * scale
    from .pdf_adapter import Line

    groups: dict[tuple[int, int, int], list[Word]] = {}
    for w in page.words:
        groups.setdefault(w.key, []).append(w)
    lines = []
    n = start
    for key in sorted(groups, key=lambda k: k):
        words = sorted(groups[key], key=lambda w: w.left)
        # Puce lue comme un symbole quelconque (« + », « * », « _ »…) : normalisée en « • ».
        bullet = None
        while len(words) > 1 and len(words[0].text) <= 2 and all(c in BULLET_LIKE for c in words[0].text):
            bullet = bullet or words[0]
            words = words[1:]
        if bullet is not None:
            words = [Word("•", bullet.left, bullet.top, bullet.width, bullet.height, bullet.conf, key), *words]
        chars: list[tuple[str, int]] = []
        for j, w in enumerate(words):
            if j:
                chars.append((" ", -1))
            x0 = w.left * scale
            x1 = (w.left + w.width) * scale
            top = height_pt - w.top * scale
            bottom = height_pt - (w.top + w.height) * scale
            step = (x1 - x0) / max(1, len(w.text))
            for k, c in enumerate(w.text):
                idx = base | OCR_FLAG | n
                n += 1
                if page.prep.ops:
                    px0 = w.left + (w.width / max(1, len(w.text))) * k
                    px1 = px0 + w.width / max(1, len(w.text))
                    a, b, c2, d = page.prep.box(px0, w.top, px1, w.top + w.height)
                    boxes[idx] = (ox + a * scale, oy + orig_height - d * scale, ox + c2 * scale,
                                  oy + orig_height - b * scale)
                else:
                    boxes[idx] = (ox + x0 + k * step, oy + bottom, ox + x0 + (k + 1) * step, oy + top)
                chars.append((c, idx))
        heights = sorted(w.height for w in words)
        lines.append(Line(
            chars=chars,
            left=ox + min(w.left for w in words) * scale,
            right=ox + max(w.left + w.width for w in words) * scale,
            top=oy + height_pt - min(w.top for w in words) * scale,
            bottom=oy + height_pt - max(w.top + w.height for w in words) * scale,
            size=heights[len(heights) // 2] * scale,
            group=key[:2] if region is None else (region, *key[:2]),
        ))
    return lines
