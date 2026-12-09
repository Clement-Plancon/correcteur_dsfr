"""Banc d'évaluation reproductible de la qualité linguistique et des performances.

Usage (depuis la racine du dépôt, moteurs démarrés) ::

    cd backend && uv run python ../evaluation/benchmark.py --split dev
    cd backend && uv run python ../evaluation/benchmark.py --split test --output ../evaluation/results/test.json

Configurations comparées :
  lt          LanguageTool seul
  gl          Grammalecte seul
  union       les deux moteurs, résultats juxtaposés sans fusion
  fusion      les deux moteurs, fusion des doublons et conflits (orchestrateur)
  optimisee   fusion + politique de réduction des faux positifs (policy.py)

Définitions (voir docs/BENCHMARKS.md) :
- une erreur de référence est « détectée » si un signalement de nature « erreur »
  recouvre au moins un caractère de son passage (ou le touche pour une insertion) ;
- un signalement de nature « erreur » qui ne recouvre aucune erreur de référence
  est un faux positif ; les signalements de nature « suggestion » (style) sont
  comptés à part ;
- la correction est « exacte » si l'une des propositions, appliquée au texte,
  produit localement l'une des corrections de référence ; « première suggestion
  exacte » si c'est la première proposition.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import httpx
from corpus_format import Item, load_split

from correcteur.engines.base import EngineRequest, RawMatch
from correcteur.engines.grammalecte import GrammalecteEngine
from correcteur.engines.languagetool import LanguageToolEngine
from correcteur.models import CheckOptions
from correcteur.orchestrator.orchestrator import Orchestrator

CONFIGS = {
    "lt": {"engines": ["languagetool"], "merge_strategy": "union"},
    "gl": {"engines": ["grammalecte"], "merge_strategy": "union"},
    "union": {"engines": ["languagetool", "grammalecte"], "merge_strategy": "brute"},
    "fusion": {"engines": ["languagetool", "grammalecte"], "merge_strategy": "union"},
    "optimisee": {"engines": ["languagetool", "grammalecte"], "merge_strategy": "optimisee"},
    # Moteur propre (ADR 0018) : seul (avec les règles R1–R11), puis avec les deux moteurs.
    "propre": {"engines": ["propre"], "merge_strategy": "optimisee"},
    "complete": {"engines": ["languagetool", "grammalecte", "propre"], "merge_strategy": "optimisee"},
}
OBJECTIVE = {"orthographe", "grammaire", "conjugaison", "typographie"}


def _overlaps(ps: int, pe: int, gs: int, ge: int) -> bool:
    if gs == ge or ps == pe:
        return ps <= ge and gs <= pe
    return ps < ge and gs < pe


def _correct(text: str, ps: int, pe: int, repl: str, gs: int, ge: int, golds: list[str]) -> bool:
    a, b = min(ps, gs), max(pe, ge)
    pred = text[a:ps] + repl + text[pe:b]
    return any(pred == text[a:gs] + g + text[ge:b] for g in golds)


def intervalles(par_element: list[tuple[int, int, int]], tirages: int = 1000, graine: int = 20261209) -> dict:
    """Intervalles de confiance à 95 % de P, R et F0,5 par rééchantillonnage des éléments (bootstrap)."""
    import random

    rnd = random.Random(graine)
    n = len(par_element)
    vals: dict[str, list[float]] = {"precision": [], "recall": [], "f05": []}
    for _ in range(tirages if n else 0):
        tp = fp = fn = 0
        for _k in range(n):
            a, b, c = par_element[rnd.randrange(n)]
            tp += a
            fp += b
            fn += c
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        vals["precision"].append(p)
        vals["recall"].append(r)
        vals["f05"].append(1.25 * p * r / (0.25 * p + r) if p + r else 0.0)
    out = {}
    for k, v in vals.items():
        v.sort()
        out[k] = [round(v[int(0.025 * (len(v) - 1))], 4), round(v[int(0.975 * (len(v) - 1))], 4)] if v else []
    return out


class MoteurMemorise:
    """Moteur dont les réponses sont mémorisées par requête (option ``--cache-moteurs``) : la fusion,
    la politique et le moteur propre sont rejoués à l'identique, sans réinterroger le service."""

    def __init__(self, moteur, cache: dict) -> None:
        self.moteur, self.cache = moteur, cache
        self.name, self.label = moteur.name, moteur.label

    async def check(self, req: EngineRequest) -> list[RawMatch]:
        cle = self.name + "\x00" + json.dumps(dataclasses.asdict(req), ensure_ascii=False, sort_keys=True)
        if cle not in self.cache:
            self.cache[cle] = [dataclasses.asdict(m) for m in await self.moteur.check(req)]
        return [RawMatch(**m) for m in self.cache[cle]]

    async def health(self) -> dict:
        return await self.moteur.health()

    def __getattr__(self, nom: str):
        return getattr(self.moteur, nom)


def evaluate(items: list[Item], results: dict[str, list[dict]]) -> dict:
    tp = fn = fp = 0
    corr_any = corr_top = 0
    style_tp = style_gold = style_pred = 0
    fp_rules: dict[str, int] = {}
    tp_rules: dict[str, int] = {}
    fn_list = []
    fp_list = []
    per_cat = {c: {"gold": 0, "detected": 0, "top1": 0} for c in OBJECTIVE}
    # Fiabilité par niveau d'accord des moteurs (unanime, divergent, unique) : un signalement est
    # juste s'il couvre une erreur attendue (doublons compris).
    par_accord: dict[str, dict[str, int]] = {}
    words = 0
    correct_items_with_fp = 0
    par_element: list[tuple[int, int, int]] = []  # (vp, fp, fn) par élément, pour les intervalles
    for it in items:
        tp0, fp0, fn0 = tp, fp, fn
        sugg = results[it.id]
        words += len(it.text.split())
        errs = [s for s in sugg if s["kind"] == "erreur"]
        styles = [s for s in sugg if s["kind"] != "erreur"]
        golds_obj = [g for g in it.errors if g.category in OBJECTIVE]
        golds_sty = [g for g in it.errors if g.category == "style"]
        used = set()
        for g in golds_obj:
            per_cat[g.category]["gold"] += 1
            match = None
            for k, s in enumerate(errs):
                if k not in used and _overlaps(s["start"], s["end"], g.start, g.end):
                    match = k
                    break
            if match is None:
                # Un signalement de style peut aussi couvrir une erreur objective (catégorisation différente).
                fn += 1
                fn_list.append({"id": it.id, "original": g.original, "attendu": g.corrections[0],
                                "categorie": g.category})
                continue
            used.add(match)
            for src in errs[match]["sources"]:
                key = f"{src['engine']}:{src['rule_id']}"
                tp_rules[key] = tp_rules.get(key, 0) + 1
            tp += 1
            per_cat[g.category]["detected"] += 1
            s = errs[match]
            ok = [_correct(it.text, s["start"], s["end"], r, g.start, g.end, g.corrections) for r in s["replacements"]]
            if any(ok):
                corr_any += 1
            if ok and ok[0]:
                corr_top += 1
                per_cat[g.category]["top1"] += 1
        for s in errs:
            acc = par_accord.setdefault(s.get("agreement", "?"), {"justes": 0, "faux": 0})
            acc["justes" if any(_overlaps(s["start"], s["end"], g.start, g.end) for g in it.errors) else "faux"] += 1
        item_fp = 0
        for k, s in enumerate(errs):
            if k in used:
                continue
            if any(_overlaps(s["start"], s["end"], g.start, g.end) for g in it.errors):
                continue  # doublon d'une erreur déjà comptée, ou erreur de style signalée comme erreur
            fp += 1
            item_fp += 1
            fp_list.append({"id": it.id, "original": it.text[s["start"]:s["end"]], "propositions": s["replacements"][:3],
                            "regles": [f"{src['engine']}:{src['rule_id']}" for src in s["sources"]]})
            for src in s["sources"]:
                key = f"{src['engine']}:{src['rule_id']}"
                fp_rules[key] = fp_rules.get(key, 0) + 1
        if not it.errors and item_fp:
            correct_items_with_fp += 1
        par_element.append((tp - tp0, fp - fp0, fn - fn0))
        style_gold += len(golds_sty)
        style_pred += len(styles)
        for g in golds_sty:
            if any(_overlaps(s["start"], s["end"], g.start, g.end) for s in sugg):
                style_tp += 1
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    f05 = 1.25 * p * r / (0.25 * p + r) if p + r else 0.0
    n_correct = sum(1 for i in items if not i.errors)
    return {
        "items": len(items), "words": words,
        "gold_objective": tp + fn, "tp": tp, "fp": fp, "fn": fn,
        "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "f05": round(f05, 4),
        "fp_per_1000_words": round(1000 * fp / max(1, words), 2),
        "correct_items": n_correct, "correct_items_with_fp": correct_items_with_fp,
        "miss_rate": round(fn / max(1, tp + fn), 4),
        "correction_accuracy": round(corr_any / max(1, tp), 4),
        "top1_accuracy": round(corr_top / max(1, tp), 4),
        "ic95": intervalles(par_element),
        "per_category": per_cat,
        "precision_par_accord": {k: {**v, "precision": round(v["justes"] / max(1, v["justes"] + v["faux"]), 4)}
                                 for k, v in sorted(par_accord.items())},
        "style": {"gold": style_gold, "detected": style_tp, "suggestions": style_pred},
        "fp_rules": dict(sorted(fp_rules.items(), key=lambda kv: -kv[1])),
        "rule_precision": {k: {"tp": tp_rules.get(k, 0), "fp": v} for k, v in fp_rules.items()},
        "false_negatives": fn_list,
        "false_positives": fp_list,
    }


async def run_config(orch: Orchestrator, items: list[Item], cfg: dict, profile: str) -> tuple[dict, list[float]]:
    opts = CheckOptions(profile=profile, engines=cfg["engines"], merge_strategy=cfg["merge_strategy"])
    results, latencies = {}, []
    for it in items:
        t0 = time.perf_counter()
        res = await orch.check(it.text, opts)
        latencies.append(time.perf_counter() - t0)
        if res.degraded:
            raise RuntimeError("Un moteur est indisponible : mesure interrompue.")
        results[it.id] = [s.model_dump() for s in res.suggestions]
    return results, latencies


async def perf(orch: Orchestrator, items: list[Item]) -> list[dict]:
    """Temps de réponse sur des textes de tailles croissantes (concaténation du corpus)."""
    base = "\n".join(i.corrected for i in items)
    out = []
    opts = CheckOptions(profile="standard")
    for size in (1_000, 10_000, 50_000, 200_000):
        text = (base * (size // max(1, len(base)) + 1))[:size]
        t0 = time.perf_counter()
        await orch.check(text, opts)
        out.append({"characters": size, "seconds": round(time.perf_counter() - t0, 3)})
    return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", help="dev, test, dev2, test2 ou plusieurs séparés par « + »")
    ap.add_argument("--profile", default="standard")
    ap.add_argument("--configs", default=",".join(CONFIGS))
    ap.add_argument("--perf", action="store_true", help="mesurer aussi les temps sur textes longs")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--details", action="store_true", help="afficher faux positifs et erreurs manquées")
    ap.add_argument("--signalements", type=Path,
                    help="enregistrer les signalements de chaque élément (réutilisés par llm_benchmark.py)")
    ap.add_argument("--sous-corpus", choices=["tout", "reel", "synthetique"], default="tout",
                    help="reel : erreurs humaines réelles (étiquette « humain ») ; synthetique : le reste")
    ap.add_argument("--sans-regles", action="store_true",
                    help="désactiver les règles complémentaires R1 à R11 (mesure de la politique seule)")
    ap.add_argument("--cache-moteurs", type=Path,
                    help="mémoriser les réponses brutes de LanguageTool et Grammalecte (fichier JSON) pour "
                         "rejouer la fusion et la politique sans réinterroger les moteurs ; les latences "
                         "mesurées avec un cache ne sont pas significatives")
    ap.add_argument("--desactiver", default="", help="règles de politique à désactiver (ex. P7) pour comparaison")
    args = ap.parse_args()
    if args.desactiver:
        from correcteur.orchestrator import policy
        for r in args.desactiver.split(","):
            policy.ENABLED[r] = False
        report_desactive = args.desactiver
    else:
        report_desactive = ""
    if args.sans_regles:
        from correcteur.orchestrator import regles
        regles.scan = lambda text: []

    items = [it for sp in args.split.split("+") for it in load_split(HERE / "corpus", sp)
             if args.sous_corpus == "tout" or (("humain" in it.tags) == (args.sous_corpus == "reel"))]
    lt_url = os.environ.get("LANGUAGETOOL_URL", "http://127.0.0.1:8081")
    gl_url = os.environ.get("GRAMMALECTE_URL", "http://127.0.0.1:8082")
    report = {"split": args.split, "sous_corpus": args.sous_corpus, "profile": args.profile, "date": time.strftime("%Y-%m-%d"),
              "machine": {"cpu": os.cpu_count(), "platform": platform.platform(), "python": platform.python_version()},
              "regles_complementaires": not args.sans_regles,
              "politique_desactivee": report_desactive, "configs": {}}
    dump: dict[str, dict] = {}
    cache: dict | None = None
    async with httpx.AsyncClient(trust_env=False) as client:
        lt = LanguageToolEngine(lt_url, client)
        gl = GrammalecteEngine(gl_url, client)
        if args.cache_moteurs:
            cache = json.loads(args.cache_moteurs.read_text(encoding="utf-8")) if args.cache_moteurs.exists() else {}
            lt, gl = MoteurMemorise(lt, cache), MoteurMemorise(gl, cache)
            report["cache_moteurs"] = True
        orch = Orchestrator([lt, gl])
        # Préchauffage (JIT Java, caches). La version de LanguageTool n'est connue qu'après une analyse.
        for it in items[:20]:
            await orch.check(it.text, CheckOptions())
        health = await orch.health()
        report["engines"] = {k: v.get("version") for k, v in health.items()}
        for name in args.configs.split(","):
            cfg = CONFIGS[name]
            results, lat = await run_config(orch, items, cfg, args.profile)
            metrics = evaluate(items, results)
            dump[name] = results
            metrics["latency_ms"] = {
                "median": round(1000 * statistics.median(lat), 1),
                "p95": round(1000 * sorted(lat)[int(0.95 * (len(lat) - 1))], 1),
            }
            # Détail par origine des données (erreurs humaines réelles / données synthétiques).
            metrics["par_origine"] = {}
            for origine, sel in (("reel", [i for i in items if "humain" in i.tags]),
                                 ("synthetique", [i for i in items if "humain" not in i.tags])):
                if sel:
                    m = evaluate(sel, results)
                    metrics["par_origine"][origine] = {k: m[k] for k in (
                        "items", "gold_objective", "tp", "fp", "fn", "precision", "recall", "f1",
                        "top1_accuracy", "fp_per_1000_words")}
            report["configs"][name] = metrics
            print(f"{name:10s} P={metrics['precision']:.3f} R={metrics['recall']:.3f} F1={metrics['f1']:.3f} "
                  f"F0.5={metrics['f05']:.3f} FP={metrics['fp']:3d} FN={metrics['fn']:3d} "
                  f"top1={metrics['top1_accuracy']:.3f} corr={metrics['correction_accuracy']:.3f} "
                  f"style={metrics['style']['detected']}/{metrics['style']['gold']} "
                  f"lat_med={metrics['latency_ms']['median']}ms IC95 P={metrics['ic95']['precision']} "
                  f"R={metrics['ic95']['recall']}")
            for origine, m in metrics["par_origine"].items():
                print(f"   {origine:12s} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} "
                      f"FP={m['fp']:3d} FN={m['fn']:3d} top1={m['top1_accuracy']:.3f} ({m['items']} éléments)")
            if args.details:
                print("   faux positifs par règle :", metrics["fp_rules"])
                print("   manqués :", [(f["id"], f["original"]) for f in metrics["false_negatives"]])
                for f in metrics["false_positives"]:
                    print("   FP", f["id"], repr(f["original"]), f["propositions"], ",".join(f["regles"]))
        if args.perf:
            report["performance"] = await perf(orch, items)
            print("performance :", report["performance"])
    if args.cache_moteurs and cache is not None:
        args.cache_moteurs.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    if args.signalements:
        args.signalements.write_text(json.dumps({"split": args.split, "profile": args.profile, "configs": dump},
                                                ensure_ascii=False), encoding="utf-8")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
