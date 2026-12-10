"""Tableaux Markdown de docs/BENCHMARKS.md, produits à partir des fichiers de résultats
(aucun chiffre recopié à la main) :  python3 evaluation/tableaux.py evaluation/results/test.json"""

import json
import sys

NOMS = {"lt": "LanguageTool seul", "gl": "Grammalecte seul", "union": "Juxtaposition (sans fusion)",
        "fusion": "Fusion orchestrée", "optimisee": "Configuration retenue (politique et règles)",
        "propre": "Moteur propre seul", "complete": "Configuration complète (avec moteur propre)"}


def f(x, n=3):
    return f"{x:.{n}f}".replace(".", ",")


def main(path):
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    c0 = next(iter(d["configs"].values()))
    print(f"Corpus `{d['split']}` : {c0['items']} éléments, {c0['words']} mots, {c0['gold_objective']} erreurs "
          f"objectives, {c0['correct_items']} éléments sans erreur ; mesure du {d['date']}.\n")
    print("| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots "
          "| Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |")
    print("|---" * 12 + "|")
    for k, c in d["configs"].items():
        print(f"| {NOMS.get(k, k)} | {f(c['precision'])} | {f(c['recall'])} | {f(c['f1'])} | **{f(c['f05'])}** "
              f"| {c['fp']} | {c['fn']} | {f(c['fp_per_1000_words'], 2)} | {c['correct_items_with_fp']} "
              f"| {f(c['top1_accuracy'])} | {f(c['correction_accuracy'])} | {f(c['latency_ms']['median'], 1)} ms |")
    if "par_origine" in c0:
        print("\nPar origine des textes (erreurs humaines réelles, textes synthétiques) :\n")
        print("| Configuration | Origine | Éléments | Précision | Rappel | F1 | Faux positifs | Manqués |")
        print("|---" * 8 + "|")
        for k, c in d["configs"].items():
            for orig, m in c["par_origine"].items():
                print(f"| {NOMS.get(k, k)} | {orig} | {m['items']} | {f(m['precision'])} | {f(m['recall'])} "
                      f"| {f(m['f1'])} | {m['fp']} | {m['fn']} |")
    print("\nRépartition par catégorie :\n")
    print("| Catégorie | Erreurs | " + " | ".join(f"Détectées ({NOMS[k]})" for k in d["configs"]) + " |")
    print("|---|---|" + "---|" * len(d["configs"]))
    for cat in sorted(c0["per_category"]):
        g = c0["per_category"][cat]["gold"]
        print(f"| {cat} | {g} | " + " | ".join(
            f"{c['per_category'][cat]['detected']} ({f(c['per_category'][cat]['detected'] / g, 2)})"
            for c in d["configs"].values()) + " |")
    o = d["configs"].get("optimisee")
    if o:
        s = o["style"]
        print(f"\nStyle (facultatif), configuration retenue : {s['detected']} des {s['gold']} problèmes annotés "
              f"couverts, {s['suggestions']} suggestions au total.")
    if d.get("performance"):
        print("\n| Caractères | Durée |\n|---|---|")
        for p in d["performance"]:
            print(f"| {p['characters']} | {f(p['seconds'])} s |")


if __name__ == "__main__":
    main(sys.argv[1])
