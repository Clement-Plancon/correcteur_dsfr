"""Évaluation de modèles de langue locaux (llama.cpp) pour la correction du français.

Usage (depuis ``backend``, serveur llama.cpp démarré, signalements des moteurs enregistrés) ::

    ../evaluation/benchmark-docker.sh --split dev --configs optimisee --signalements /out/signalements-dev.json
    llama-server -m modele.gguf --port 8090 --jinja -c 4096 -t 4
    uv run python ../evaluation/llm_benchmark.py --signalements signalements-dev.json \\
        --modele Qwen3-4B-Q4_K_M --cache llm-cache.jsonl --output ../evaluation/results/llm-dev.json

Le modèle reçoit chaque élément du corpus et doit renvoyer le texte corrigé, sans reformulation.
La différence (par mots) entre le texte et sa réponse donne des signalements, évalués avec les
mêmes définitions que ``benchmark.py`` (voir docs/BENCHMARKS.md). Garde-fous appliqués avant
toute utilisation : réponse rejetée si elle réécrit le texte (similarité < 0,75) ; modification
écartée si elle touche un nombre, un nom propre probable, ou si elle ne change que la
typographie (apostrophes, guillemets, espaces), domaine des règles des moteurs. Invite, garde-fous
et calcul des modifications sont ceux de l'API (``backend/correcteur/relecture.py``).

Configurations comparées :
  moteurs      signalements des moteurs (configuration « optimisee » de benchmark.py)
  llm          signalements du modèle seul
  union        moteurs + signalements du modèle là où les moteurs ne signalent rien
  filtre       signalements des moteurs confirmés par le modèle (il modifie le même passage)
  reclassement moteurs, la proposition retenue par le modèle placée en tête

Le corpus ``test`` ne sert jamais à choisir le modèle, l'invite ou les garde-fous.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import httpx
from benchmark import _correct, _overlaps, evaluate
from corpus_format import load_split

from correcteur import relecture
from correcteur.relecture import MIN_SIMILARITY


def edits(text: str, output: str) -> list[dict]:
    """Modifications du modèle, au format des signalements de benchmark.py."""
    return [{"start": e["start"], "end": e["end"], "replacements": [e["replacement"]], "kind": "erreur",
             "category": "llm", "sources": [{"engine": "llm", "rule_id": "llm"}]}
            for e in relecture.edits(text, output)]


def ask(client: httpx.Client, url: str, text: str, mode: str = "grammaire") -> tuple[str, dict]:
    r = client.post(f"{url}/v1/chat/completions", json=relecture.request_body(text, mode), timeout=600)
    r.raise_for_status()
    d = r.json()
    return relecture.clean(d["choices"][0]["message"]["content"] or "", text), d.get("timings", {})


def style_scores(items, results: dict, only_style: bool) -> dict:
    """Annotations de style trouvées et corrigées ; modifications hors de toute annotation."""
    gold = found = fixed = outside = outside_correct = 0
    for it in items:
        sugg = [x for x in results[it.id] if not only_style or x.get("category") == "style"]
        for g in (g for g in it.errors if g.category == "style"):
            gold += 1
            hits = [x for x in sugg if _overlaps(x["start"], x["end"], g.start, g.end)]
            found += bool(hits)
            fixed += any(_correct(it.text, x["start"], x["end"], r, g.start, g.end, g.corrections)
                         for x in hits for r in x["replacements"][:1])
        for x in sugg:
            if not any(_overlaps(x["start"], x["end"], g.start, g.end) for g in it.errors):
                outside += 1
                outside_correct += not it.errors
    return {"annotations_style": gold, "trouvees": found, "corrigees_premiere_proposition": fixed,
            "modifications_hors_annotation": outside, "dont_phrases_correctes": outside_correct}


def combine(items, engines: dict, llm: dict) -> dict[str, dict]:
    union, filtre, rerank = {}, {}, {}
    for it in items:
        base = engines[it.id]
        mine = llm[it.id]
        errs = [s for s in base if s["kind"] == "erreur"]
        union[it.id] = base + [m for m in mine if not any(_overlaps(m["start"], m["end"], s["start"], s["end"])
                                                          for s in errs)]
        filtre[it.id] = [s for s in base if s["kind"] != "erreur"
                         or any(_overlaps(m["start"], m["end"], s["start"], s["end"]) for m in mine)]
        rr = []
        for s in base:
            s = dict(s)
            for m in mine:
                if not _overlaps(m["start"], m["end"], s["start"], s["end"]):
                    continue
                target = m["replacements"][0]
                for k, r in enumerate(s["replacements"]):
                    if k and _correct(it.text, s["start"], s["end"], r, m["start"], m["end"], [target]):
                        s["replacements"] = [r] + s["replacements"][:k] + s["replacements"][k + 1:]
                        break
                break
            rr.append(s)
        rerank[it.id] = rr
    return {"moteurs": engines, "llm": llm, "union": union, "filtre": filtre, "reclassement": rerank}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--signalements", type=Path, required=True, help="sortie --signalements de benchmark.py")
    ap.add_argument("--config-moteurs", default="optimisee")
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--modele", required=True, help="nom du modèle (consigné dans le rapport et le cache)")
    ap.add_argument("--cache", type=Path, help="réponses déjà obtenues (JSONL), complété au fil de l'eau")
    ap.add_argument("--echantillon", type=int, default=1, help="un élément sur N (sous-échantillon stable)")
    ap.add_argument("--mode", default="grammaire", choices=list(relecture.MODES))
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    version = relecture.MODES[args.mode][0]

    dump = json.loads(args.signalements.read_text(encoding="utf-8"))
    items = load_split(HERE / "corpus", dump["split"])[:: args.echantillon]
    if args.mode == "style":  # éléments annotés en style et phrases sans faute (fausses alertes)
        items = [it for it in items if not it.errors or any(g.category == "style" for g in it.errors)]
    engines = {it.id: dump["configs"][args.config_moteurs][it.id] for it in items}
    cache: dict[str, dict] = {}
    if args.cache and args.cache.exists():
        for line in args.cache.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            cache[d["cle"]] = d
    outputs, seconds, speeds = {}, [], []
    with httpx.Client(trust_env=False) as client:
        for n, it in enumerate(items, 1):
            key = hashlib.sha256(f"{args.modele}|{version}|{it.text}".encode()).hexdigest()
            if key not in cache:
                t0 = time.perf_counter()
                out, timings = ask(client, args.url, it.text, args.mode)
                cache[key] = {"cle": key, "sortie": out, "secondes": round(time.perf_counter() - t0, 2),
                              "jetons_par_seconde": timings.get("predicted_per_second")}
                if args.cache:
                    with args.cache.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(cache[key], ensure_ascii=False) + "\n")
            outputs[it.id] = cache[key]["sortie"]
            seconds.append(cache[key]["secondes"])
            if cache[key].get("jetons_par_seconde"):
                speeds.append(cache[key]["jetons_par_seconde"])
            if n % 50 == 0:
                print(f"{n}/{len(items)} éléments", flush=True)
    llm = {it.id: edits(it.text, outputs[it.id]) for it in items}
    rejected = sum(1 for it in items if outputs[it.id] != it.text
                   and difflib.SequenceMatcher(None, it.text, outputs[it.id], autojunk=False).ratio() < MIN_SIMILARITY)
    report = {"split": dump["split"], "date": time.strftime("%Y-%m-%d"), "modele": args.modele,
              "mode": args.mode, "invite": version, "echantillon": args.echantillon, "elements": len(items),
              "reponses_rejetees_reecriture": rejected,
              "secondes_par_element": {"mediane": round(statistics.median(seconds), 2),
                                       "p95": round(sorted(seconds)[int(0.95 * (len(seconds) - 1))], 2)},
              "jetons_par_seconde": round(statistics.median(speeds), 1) if speeds else None,
              "configs": {}}
    if args.mode == "style":
        report["style"] = {"moteurs": style_scores(items, engines, True), "llm": style_scores(items, llm, False)}
        for k, v in report["style"].items():
            print(k, v)
        report["exemples"] = [{"id": it.id, "texte": it.text, "sortie": outputs[it.id]} for it in items
                              if outputs[it.id] != it.text][:40]
        if args.output:
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    for name, results in combine(items, engines, llm).items():
        m = evaluate(items, results)
        keep = ("tp", "fp", "fn", "precision", "recall", "f1", "f05", "fp_per_1000_words", "top1_accuracy",
                "correction_accuracy", "correct_items_with_fp")
        report["configs"][name] = {k: m[k] for k in keep}
        report["configs"][name]["par_origine"] = {}
        for origine, sel in (("reel", [i for i in items if "humain" in i.tags]),
                             ("synthetique", [i for i in items if "humain" not in i.tags])):
            if sel:
                mo = evaluate(sel, results)
                report["configs"][name]["par_origine"][origine] = {k: mo[k] for k in ("tp", "fp", "fn", "precision",
                                                                                      "recall", "f05")}
        if name == "llm":
            report["configs"][name]["exemples_faux_positifs"] = m["false_positives"][:15]
        print(f"{name:13s} P={m['precision']:.3f} R={m['recall']:.3f} F0.5={m['f05']:.3f} FP={m['fp']:3d} "
              f"FN={m['fn']:3d} top1={m['top1_accuracy']:.3f}")
    print(f"rejets (réécriture) : {rejected} ; s/élément médiane {report['secondes_par_element']['mediane']}")
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
