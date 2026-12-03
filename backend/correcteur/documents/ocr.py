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
import os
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

    @classmethod
    def from_env(cls) -> OcrConfig:
        """Réglages transmis au sous-processus isolé par variables d'environnement."""
        return cls(
            enabled=os.environ.get("OCR_ENABLED", "true").lower() in ("1", "true", "oui", "yes"),
            lang=os.environ.get("OCR_LANG", "fra"),
            max_pages=int(os.environ.get("OCR_MAX_PAGES", "50")),
            dpi=int(os.environ.get("OCR_DPI", "300")),
            timeout_s=int(os.environ.get("OCR_PAGE_TIMEOUT_S", "180")),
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
class OcrPage:
    words: list[Word] = field(default_factory=list)
    width: int = 0
    height: int = 0

    @property
    def confidence(self) -> float:
        n = sum(len(w.text) for w in self.words)
        return sum(w.conf * len(w.text) for w in self.words) / n if n else 0.0


def recognize(image, cfg: OcrConfig) -> OcrPage:
    """Reconnaît le texte d'une image Pillow (déjà contrôlée)."""
    exe = shutil.which("tesseract")
    if not exe:
        raise DocumentError("La reconnaissance de caractères n’est pas disponible sur cette instance.")
    img = image.convert("L")
    buf = io.BytesIO()
    img.save(buf, format="PNG", dpi=(cfg.dpi, cfg.dpi))
    env = {"PATH": "/usr/bin:/bin", "OMP_THREAD_LIMIT": "1", "LANG": "C.UTF-8"}
    if "TESSDATA_PREFIX" in os.environ:
        env["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
    try:
        out = subprocess.run(
            [exe, "stdin", "stdout", "-l", cfg.lang, "--psm", "3", "--dpi", str(cfg.dpi), "tsv"],
            input=buf.getvalue(), capture_output=True, timeout=cfg.timeout_s, env=env, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DocumentError("La reconnaissance de caractères a dépassé le délai autorisé.") from exc
    if out.returncode != 0:
        raise DocumentError("La reconnaissance de caractères a échoué sur une page.")
    page = OcrPage(width=img.width, height=img.height)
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


def to_lines(page: OcrPage, scale: float, height_pt: float, base: int, boxes: dict[int, tuple]):
    """Convertit les mots reconnus en lignes (repère PDF, en points) ; chaque caractère reçoit un indice
    ``base | OCR_FLAG | n`` et sa boîte est enregistrée dans ``boxes``."""
    from .pdf_adapter import Line

    groups: dict[tuple[int, int, int], list[Word]] = {}
    for w in page.words:
        groups.setdefault(w.key, []).append(w)
    lines = []
    n = 0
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
                boxes[idx] = (x0 + k * step, bottom, x0 + (k + 1) * step, top)
                chars.append((c, idx))
        heights = sorted(w.height for w in words)
        lines.append(Line(
            chars=chars,
            left=min(w.left for w in words) * scale,
            right=max(w.left + w.width for w in words) * scale,
            top=height_pt - min(w.top for w in words) * scale,
            bottom=height_pt - max(w.top + w.height for w in words) * scale,
            size=heights[len(heights) // 2] * scale,
            group=key[:2],
        ))
    return lines
