"""Comparaison de moteurs et modèles de reconnaissance de caractères (OCR) sur des pages de synthèse.

Les pages sont produites de façon déterministe à partir des phrases du corpus de développement
(texte source, fautes comprises), dans quatre polices et sept états de numérisation (propre,
numérisation bruitée et compressée, basse résolution, petite police, page inclinée, éclairage
irrégulier, page pivotée d'un quart de tour). Aucune page réelle n'est utilisée : les chiffres
indiquent une tendance et ne remplacent pas une mesure sur les documents de l'organisation.

Mesures, sur le texte de la page entière (espaces normalisés) :
- CER : distance d'édition en caractères / longueur de la référence ;
- CER normalisé : idem après unification des apostrophes, guillemets, ligatures et espaces
  insécables (certains modèles n'ont pas ces caractères dans leur alphabet) ;
- WER : distance d'édition en mots / nombre de mots de la référence ;
- durée moyenne par page (un cœur, ``OMP_THREAD_LIMIT=1`` pour Tesseract).

    cd backend && uv run python ../evaluation/ocr_benchmark.py \\
        [--tessdata-best DOSSIER] [--onnxtr-python PYTHON --onnxtr-models DOSSIER] \\
        [--sortie ../evaluation/results/ocr.json]

``--tessdata-best`` : dossier contenant ``fra.traineddata`` (modèle « best ») et ``osd.traineddata`` ;
``--onnxtr-python`` : interpréteur d'un environnement où ``onnxtr[cpu]`` est installé ;
``--onnxtr-models`` : dossier des modèles ONNX (sous-dossiers ``onnxtr-db-resnet50``,
``onnxtr-crnn-vgg16-bn``, ``onnxtr-parseq-multilingual-v1``, avec ``config.json`` et ``model.onnx``).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

from corpus_format import load_split  # noqa: E402

from correcteur.documents import ocr  # noqa: E402

DPI = 300
A4 = (2480, 3508)
MARGIN = 220
FONTS = {
    "DejaVu Serif": "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "Liberation Serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "Liberation Sans": "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "Carlito": "/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf",
}
STATES = ("propre", "numerisation", "basse-resolution", "petite-police", "inclinee", "eclairage", "pivotee")


# ----------------------------------------------------------------------------- mesures
def levenshtein(a, b) -> int:
    """Distance d'édition exacte (algorithme à vecteurs de bits de Myers et Hyyrö), sur chaînes ou listes."""
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) > len(b):
        a, b = b, a
    m = len(a)
    peq: dict = {}
    for i, c in enumerate(a):
        peq[c] = peq.get(c, 0) | (1 << i)
    mask, last = (1 << m) - 1, 1 << (m - 1)
    pv, mv, score = mask, 0, m
    for c in b:
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = ((((eq & pv) + pv) & mask) ^ pv) | eq
        ph = (mv | ~(xh | pv)) & mask
        mh = pv & xh
        if ph & last:
            score += 1
        if mh & last:
            score -= 1
        ph = ((ph << 1) | 1) & mask
        mh = (mh << 1) & mask
        pv = (mh | ~(xv | ph)) & mask
        mv = ph & xv
    return score


NORMALIZE = str.maketrans({"’": "'", "‘": "'", "«": '"', "»": '"', "“": '"', "”": '"', " ": " ",
                           " ": " ", "–": "-", "—": "-"})


def normalize(text: str) -> str:
    text = text.translate(NORMALIZE).replace("œ", "oe").replace("Œ", "OE").replace("…", "...")
    text = text.replace('" ', '"').replace(' "', '"')  # espaces autour des guillemets français
    return " ".join(text.split())


def scores(ref: str, hyp: str) -> dict:
    r, h = " ".join(ref.split()), " ".join(hyp.split())
    rn, hn = normalize(ref), normalize(hyp)
    return {"chars": len(r), "words": len(r.split()), "cer_err": levenshtein(r, h),
            "cern_err": levenshtein(rn, hn), "wer_err": levenshtein(r.split(), h.split())}


# ----------------------------------------------------------------------------- pages
def sentences() -> list[str]:
    items = load_split(ROOT / "evaluation" / "corpus", "dev")
    return [it.text for it in items if 30 <= len(it.text) <= 220]


def _wrap(text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def make_page(rng: random.Random, pool: list[str], font_path: str, state: str) -> tuple[Image.Image, str]:
    size_pt = 8 if state == "petite-police" else 11
    font = ImageFont.truetype(font_path, round(size_pt * DPI / 72))
    lead = round(font.size * 1.45)
    img = Image.new("L", A4, 255)
    d = ImageDraw.Draw(img)
    y, ref_lines = MARGIN, []
    while y < A4[1] - MARGIN - 4 * lead:
        para = " ".join(rng.sample(pool, 4))
        for line in _wrap(para, font, A4[0] - 2 * MARGIN):
            if y > A4[1] - MARGIN - lead:
                break
            d.text((MARGIN, y), line, font=font, fill=0)
            ref_lines.append(line)
            y += lead
        y += lead // 2
    img = degrade(img, state, rng)
    return img, "\n".join(ref_lines)


def degrade(img: Image.Image, state: str, rng: random.Random) -> Image.Image:
    if state == "numerisation":
        img = img.filter(ImageFilter.GaussianBlur(0.9))
        img = ImageChops.add(img.point(lambda v: 25 + v * 205 // 255), Image.effect_noise(img.size, 25),
                             scale=1.0, offset=-128)  # papier grisé et grain
        return _jpeg(img, 35)
    if state == "basse-resolution":
        small = img.resize((img.width // 2, img.height // 2), Image.Resampling.BILINEAR)
        return _jpeg(small, 60).resize(img.size, Image.Resampling.BILINEAR)
    if state == "inclinee":
        angle = rng.choice((-1, 1)) * rng.uniform(1.5, 3.5)
        return img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if state == "eclairage":
        grad = Image.linear_gradient("L").rotate(rng.choice((90, -90))).resize(img.size)
        img = ImageChops.multiply(img, grad.point(lambda v: 70 + v * 170 // 255))
        return img.point(lambda v: 40 + v * 180 // 255)
    if state == "pivotee":
        return img.rotate(rng.choice((90, 270)), expand=True, fillcolor=255)
    return img


def _jpeg(img: Image.Image, q: int) -> Image.Image:
    import io

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=q)
    return Image.open(io.BytesIO(buf.getvalue())).convert("L")


# ----------------------------------------------------------------------------- moteurs
def tesseract_text(img: Image.Image, prep: bool, tessdata: str | None) -> str:
    old = os.environ.get("TESSDATA_PREFIX")
    if tessdata:
        os.environ["TESSDATA_PREFIX"] = tessdata
    try:
        page = ocr.recognize(img, ocr.OcrConfig(prep=prep))
    finally:
        if tessdata:
            if old is None:
                os.environ.pop("TESSDATA_PREFIX", None)
            else:
                os.environ["TESSDATA_PREFIX"] = old
    lines: dict[tuple, list] = {}
    for w in page.words:
        lines.setdefault(w.key, []).append(w)
    return "\n".join(" ".join(w.text for w in sorted(ws, key=lambda w: w.left)) for _, ws in sorted(lines.items()))


ONNXTR_SCRIPT = r"""
import json, sys, time
from onnxtr.io import DocumentFile
from onnxtr.models import ocr_predictor, from_hub
from onnxtr.models import detection, recognition
models, reco, paths = sys.argv[1], sys.argv[2], sys.argv[3:]
def load(name, task):
    # Même chargement que onnxtr.models.from_hub, depuis des fichiers locaux (aucun téléchargement).
    cfg = json.load(open(f"{models}/{name}/config.json"))
    arch = cfg.pop("arch"); cfg.pop("task")
    path = f"{models}/{name}/model.onnx"
    if task == "detection":
        model = detection.__dict__[arch](path)
    else:
        model = recognition.__dict__[arch](path, input_shape=cfg["input_shape"], vocab=cfg["vocab"])
    model.cfg = {k: tuple(v) if isinstance(v, list) else v for k, v in cfg.items()}
    return model
det = load("onnxtr-db-resnet50", "detection")
rec = load(reco, "recognition")
pred = ocr_predictor(det_arch=det, reco_arch=rec, assume_straight_pages=False, detect_orientation=True,
                     straighten_pages=True)
out = []
for p in paths:
    t = time.time()
    doc = pred(DocumentFile.from_images([p]))
    lines = []
    for block in doc.pages[0].blocks:
        for line in block.lines:
            lines.append(" ".join(w.value for w in line.words))
    out.append({"text": "\n".join(lines), "s": time.time() - t})
print(json.dumps(out))
"""


def onnxtr_texts(python: str, models: str, reco: str, paths: list[Path]) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(ONNXTR_SCRIPT)
        script = f.name
    try:
        env = {**os.environ, "OMP_NUM_THREADS": "1", "ORT_NUM_THREADS": "1", "HF_HUB_OFFLINE": "1"}
        r = subprocess.run([python, script, models, reco, *map(str, paths)], capture_output=True, text=True,
                           check=True, env=env, timeout=7200)
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        os.unlink(script)


# ----------------------------------------------------------------------------- banc
def aggregate(rows: list[dict]) -> dict:
    c = sum(r["chars"] for r in rows)
    w = sum(r["words"] for r in rows)
    return {"pages": len(rows), "cer": round(sum(r["cer_err"] for r in rows) / c, 4),
            "cer_normalise": round(sum(r["cern_err"] for r in rows) / c, 4),
            "wer": round(sum(r["wer_err"] for r in rows) / w, 4),
            "secondes_par_page": round(sum(r["s"] for r in rows) / len(rows), 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tessdata-best")
    ap.add_argument("--onnxtr-python")
    ap.add_argument("--onnxtr-models")
    ap.add_argument("--sortie", default=str(ROOT / "evaluation" / "results" / "ocr.json"))
    ap.add_argument("--graine", type=int, default=20261207)
    a = ap.parse_args()
    if not ocr.available("fra"):
        sys.exit("Tesseract (fra) n'est pas installé.")
    rng = random.Random(a.graine)
    pool = sentences()
    pages = []
    with tempfile.TemporaryDirectory() as d:
        for fname, fpath in FONTS.items():
            for state in STATES:
                img, ref = make_page(rng, pool, fpath, state)
                path = Path(d) / f"{len(pages):03d}.png"
                img.save(path, dpi=(DPI, DPI))
                pages.append({"font": fname, "state": state, "ref": ref, "path": path})
        engines: dict[str, dict] = {}

        def run_tess(name: str, prep: bool, tessdata: str | None, model: dict) -> None:
            rows = []
            for pg in pages:
                img = Image.open(pg["path"])
                t = time.time()
                hyp = tesseract_text(img, prep, tessdata)
                rows.append({**scores(pg["ref"], hyp), "s": time.time() - t, "state": pg["state"]})
            engines[name] = {**model, "rows": rows}
            print(name, aggregate(rows), flush=True)

        fast = {"moteur": f"Tesseract {ocr.version()}", "modele": "fra (tessdata_fast, paquet Debian)",
                "taille_mo": 1.1, "licence": "Apache-2.0"}
        run_tess("tesseract-fast", True, None, {**fast, "pretraitement": True})
        run_tess("tesseract-fast-sans-pretraitement", False, None, {**fast, "pretraitement": False})
        if a.tessdata_best:
            size = (Path(a.tessdata_best) / "fra.traineddata").stat().st_size / 1e6
            run_tess("tesseract-best", True, a.tessdata_best,
                     {"moteur": f"Tesseract {ocr.version()}", "modele": "fra (tessdata_best)",
                      "taille_mo": round(size, 1), "licence": "Apache-2.0", "pretraitement": True})
        if a.onnxtr_python and a.onnxtr_models:
            for reco, label in (("onnxtr-crnn-vgg16-bn", "crnn_vgg16_bn (vocabulaire français)"),
                                ("onnxtr-parseq-multilingual-v1", "parseq multilingue")):
                out = onnxtr_texts(a.onnxtr_python, a.onnxtr_models, reco, [pg["path"] for pg in pages])
                rows = [{**scores(pg["ref"], o["text"]), "s": o["s"], "state": pg["state"]}
                        for pg, o in zip(pages, out, strict=True)]
                size = sum(f.stat().st_size for n in ("onnxtr-db-resnet50", reco)
                           for f in (Path(a.onnxtr_models) / n).glob("*.onnx")) / 1e6
                engines[f"onnxtr-{reco.removeprefix('onnxtr-')}"] = {
                    "moteur": "OnnxTR (docTR, ONNX Runtime)", "modele": f"db_resnet50 + {label}",
                    "taille_mo": round(size), "licence": "Apache-2.0", "pretraitement": "orientation intégrée",
                    "rows": rows}
                print(reco, aggregate(rows), flush=True)
    result = {
        "date": time.strftime("%Y-%m-%d"),
        "corpus": {"pages": len(pages), "polices": list(FONTS), "etats": list(STATES),
                   "source": "phrases du corpus de développement, pages A4 de synthèse à 300 ppp",
                   "graine": a.graine},
        "machine": {"processeur": platform_cpu(), "fils": 1},
        "moteurs": {},
    }
    for name, e in engines.items():
        rows = e.pop("rows")
        result["moteurs"][name] = {**e, "global": aggregate(rows),
                                   "par_etat": {s: aggregate([r for r in rows if r["state"] == s]) for s in STATES}}
    Path(a.sortie).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Résultats :", a.sortie)


def platform_cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    import platform

    return platform.processor() or "inconnu"


if __name__ == "__main__":
    if shutil.which("tesseract") is None:
        sys.exit("Tesseract n'est pas installé.")
    main()
