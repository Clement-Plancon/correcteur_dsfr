"""Test de charge reproductible de la pile déployée (à travers nginx, comme un navigateur).

Scénario « rédaction » : N utilisateurs virtuels ; chacun envoie un paragraphe
(~600 caractères, phrases du corpus de développement, avec erreurs) à
/api/v1/check, puis attend un temps de réflexion aléatoire (2 à 6 s, l'interface
n'analyse qu'après une pause de saisie et seulement les paragraphes modifiés).
Paliers successifs de N utilisateurs, durée fixe par palier.

Scénario « documents » (facultatif) : D documents DOCX déposés en même temps ;
délai jusqu'à ce que tous soient analysés.

Chaque utilisateur virtuel a sa propre adresse (en-tête X-Forwarded-For) : lancer la
pile avec TRUSTED_PROXIES couvrant le réseau Docker (ex. 172.16.0.0/12) pour que la
limitation de débit s'applique par utilisateur, comme derrière un mandataire.

    cd backend && uv run python ../scripts/charge.py --paliers 5,10,20,40 --duree 60 \\
        --documents 10 --sortie ../evaluation/results/charge.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "backend"))
from corpus_format import load

# Fichiers figés du corpus de développement (indépendants des extensions ultérieures).
SOURCES = ["correct.txt", "grammaire.txt", "orthographe.txt", "conjugaison.txt"]


def paragraphs(target: int = 600) -> list[str]:
    """Paragraphes de ~600 caractères formés de phrases du corpus de développement."""
    rng = random.Random(42)
    texts = [it.text for f in SOURCES for it in load(ROOT / "evaluation" / "corpus" / "dev" / f, "dev")]
    rng.shuffle(texts)
    out, cur = [], ""
    for t in texts:
        cur = f"{cur} {t}".strip()
        if len(cur) >= target:
            out.append(cur)
            cur = ""
    return out


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, round(p / 100 * (len(s) - 1)))]


class Sampler:
    """Relevé périodique de l'utilisation CPU et mémoire des conteneurs (docker stats)."""

    def __init__(self, project: str):
        self.project, self.samples, self._stop = project, [], False

    async def run(self):
        while not self._stop:
            proc = await asyncio.create_subprocess_exec(
                "docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            out, _ = await proc.communicate()
            for line in out.decode().splitlines():
                name, cpu, mem = line.split("\t")
                if name.startswith(self.project):
                    self.samples.append((name.removeprefix(self.project + "-").rsplit("-", 1)[0],
                                         float(cpu.rstrip("%") or 0), _mib(mem.split("/")[0].strip())))
            await asyncio.sleep(1)

    def stop(self) -> dict:
        self._stop = True
        res: dict[str, dict] = {}
        for svc, cpu, mem in self.samples:
            r = res.setdefault(svc, {"cpu_max_pct": 0.0, "mem_max_mib": 0.0, "cpu": []})
            r["cpu_max_pct"] = max(r["cpu_max_pct"], cpu)
            r["mem_max_mib"] = max(r["mem_max_mib"], mem)
            r["cpu"].append(cpu)
        for r in res.values():
            r["cpu_moyen_pct"] = round(statistics.mean(r.pop("cpu")), 1)
            r["mem_max_mib"] = round(r["mem_max_mib"])
        return res


def _mib(s: str) -> float:
    units = {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "kB": 1 / 1024, "MB": 1, "GB": 1024, "B": 1 / 1024 / 1024}
    for u, f in units.items():
        if s.endswith(u):
            return float(s[: -len(u)]) * f
    return 0.0


async def palier(base: str, users: int, duree: float, paras: list[str], project: str) -> dict:
    lat: list[float] = []
    codes: dict[int, int] = {}
    deadline = time.monotonic() + duree
    sampler = Sampler(project)
    stask = asyncio.create_task(sampler.run())

    async def user(i: int):
        rng = random.Random(i)
        ip = f"10.{i // 250}.{i % 250}.{rng.randint(1, 250)}"
        async with httpx.AsyncClient(base_url=base, timeout=60, headers={"X-Forwarded-For": ip}) as c:
            await asyncio.sleep(rng.uniform(0, 3))  # arrivées étalées
            while time.monotonic() < deadline:
                t0 = time.monotonic()
                try:
                    r = await c.post("/api/v1/check", json={"text": rng.choice(paras)})
                    codes[r.status_code] = codes.get(r.status_code, 0) + 1
                    if r.status_code == 200:
                        lat.append(time.monotonic() - t0)
                except httpx.HTTPError:
                    codes[0] = codes.get(0, 0) + 1
                await asyncio.sleep(rng.uniform(2, 6))

    t0 = time.monotonic()
    await asyncio.gather(*(user(i) for i in range(users)))
    elapsed = time.monotonic() - t0
    res = sampler.stop()
    stask.cancel()
    total = sum(codes.values())
    return {
        "utilisateurs": users,
        "duree_s": round(elapsed, 1),
        "requetes": total,
        "debit_req_s": round(total / elapsed, 2),
        "statuts": {str(k): v for k, v in sorted(codes.items())},
        "taux_erreur": round(1 - codes.get(200, 0) / total, 4) if total else None,
        "latence_s": {"p50": round(pct(lat, 50), 3), "p95": round(pct(lat, 95), 3),
                      "p99": round(pct(lat, 99), 3), "max": round(max(lat, default=0), 3)},
        "conteneurs": res,
    }


async def documents(base: str, n: int, paras: list[str]) -> dict:
    from tests.office_fixtures import make_docx

    body = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{p}</w:t></w:r></w:p>"
                   for p in (paras * 3)[:30])  # ~18 000 caractères, environ 6 pages
    with tempfile.TemporaryDirectory() as tmp:
        data = make_docx(Path(tmp) / "charge.docx", body).read_bytes()
    async with httpx.AsyncClient(base_url=base, timeout=120) as c:
        t0 = time.monotonic()
        jobs = []
        for i in range(n):
            r = await c.post("/api/v1/documents", headers={"X-Forwarded-For": f"10.200.0.{i + 1}"},
                             files={"files": (f"charge-{i}.docx", data)})
            j = r.json()[0]
            jobs.append((j["id"], j["token"]))
        done: dict[str, float] = {}
        statuses: dict[str, str] = {}
        while len(done) < n and time.monotonic() - t0 < 1800:
            for jid, tok in jobs:
                if jid in done:
                    continue
                s = (await c.get(f"/api/v1/documents/{jid}", headers={"X-Document-Token": tok})).json()
                if s["status"] in {"pret", "erreur", "annule"}:
                    done[jid] = time.monotonic() - t0
                    statuses[jid] = s["status"]
            await asyncio.sleep(1)
        for jid, tok in jobs:
            await c.delete(f"/api/v1/documents/{jid}", headers={"X-Document-Token": tok})
    times = sorted(done.values())
    return {
        "documents": n, "caracteres_par_document": len("".join((paras * 3)[:30])),
        "statuts": {s: list(statuses.values()).count(s) for s in set(statuses.values())},
        "premier_pret_s": round(times[0], 1) if times else None,
        "dernier_pret_s": round(times[-1], 1) if times else None,
        "non_termines": n - len(done),
    }


def machine() -> dict:
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), platform.processor())
    mem = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
               if line.startswith("MemTotal"))
    return {"processeur": cpu, "coeurs": os.cpu_count(), "memoire_gio": round(mem / 1024 / 1024, 1),
            "noyau": platform.release()}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--paliers", default="5,10,20,40")
    ap.add_argument("--duree", type=float, default=60)
    ap.add_argument("--documents", type=int, default=0)
    ap.add_argument("--projet", default="correcteur", help="préfixe des conteneurs Compose")
    ap.add_argument("--sortie")
    a = ap.parse_args()
    paras = paragraphs()
    async with httpx.AsyncClient(base_url=a.base, timeout=30) as c:
        cfg = (await c.get("/api/v1/config")).json()
        await c.post("/api/v1/check", json={"text": paras[0]})  # préchauffage
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "machine": machine(),
        "moteurs": {k: v.get("enabled") for k, v in cfg["engines"].items()},
        "scenario": {"texte": "paragraphes de ~600 caractères (corpus de développement), réflexion 2–6 s",
                     "paragraphes_distincts": len(paras)},
        "paliers": [],
    }
    for n in [int(x) for x in a.paliers.split(",")]:
        r = await palier(a.base, n, a.duree, paras, a.projet)
        print(f"{n:>4} utilisateurs : {r['debit_req_s']} req/s, p50 {r['latence_s']['p50']} s, "
              f"p95 {r['latence_s']['p95']} s, erreurs {r['taux_erreur']}, statuts {r['statuts']}", flush=True)
        report["paliers"].append(r)
    if a.documents:
        d = await documents(a.base, a.documents, paras)
        print(f"documents : {d}", flush=True)
        report["documents"] = d
    if a.sortie:
        Path(a.sortie).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
