#!/usr/bin/env python3
"""Débit d'un serveur LanguageTool seul sur les textes du corpus `dev` (comparaison d'images).

Lancer le conteneur avec les limites de déploiement, par exemple
`docker run --rm --cpus 2 --memory 2g -p 127.0.0.1:18011:8010 IMAGE`, puis :

    cd backend && uv run python ../evaluation/perf_languagetool.py --url http://127.0.0.1:18011/v2/check

4 requêtes simultanées, 50 textes de préchauffage, deux passes ; durée de la dernière passe,
quantiles des latences des deux passes. Mesurer les images l'une après l'autre.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_format import load_split


async def mesurer(url: str, simultanees: int) -> dict:
    items = load_split(Path(__file__).resolve().parent / "corpus", "dev")
    async with httpx.AsyncClient(timeout=120) as c:
        for _ in range(60):
            try:
                await c.post(url, data={"text": "Bonjour.", "language": "fr"})
                break
            except httpx.HTTPError:
                await asyncio.sleep(2)
        for it in items[:50]:
            await c.post(url, data={"text": it.text, "language": "fr"})
        lat: list[float] = []
        sem = asyncio.Semaphore(simultanees)

        async def une(texte: str) -> None:
            async with sem:
                t0 = time.perf_counter()
                r = await c.post(url, data={"text": texte, "language": "fr"})
                r.raise_for_status()
                lat.append(time.perf_counter() - t0)

        total = 0.0
        for _ in range(2):
            t0 = time.perf_counter()
            await asyncio.gather(*(une(it.text) for it in items))
            total = time.perf_counter() - t0
    q = statistics.quantiles(lat, n=100)
    return {"requetes": len(lat), "duree_derniere_passe_s": round(total, 1), "p50_s": round(q[49], 3),
            "p95_s": round(q[94], 3)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--simultanees", type=int, default=4)
    args = ap.parse_args()
    print(json.dumps(asyncio.run(mesurer(args.url, args.simultanees))))


if __name__ == "__main__":
    main()
